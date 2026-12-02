# Health Intelligence Centre

This repository implements the three tasks in the HIC Software Engineer assignment:
a DHIS2 aggregate-data extractor, a Flask REST API backed by PostgreSQL, and a
React district reporting dashboard.

## Project layout

```text
task1/
  extract.py               DHIS2 discovery, paginated extraction, and persistence
  schema.sql               Relational PostgreSQL schema
  tests/                   Extractor period and pagination tests
task2/api/
  app.py                   Flask routes and input validation
  database.py              Shared SQLAlchemy database setup
  models.py                Indicator, organisation unit, data, and flag models
  tests/                   API endpoint tests
task3/frontend/             React + Vite district dashboard
Dockerfile                 Flask/extractor image
docker-compose.yml         PostgreSQL, Flask API, optional extractor, React UI
.env.example               Local environment variable template
```

## Requirements and local setup

Python 3.10+ and Node.js 20+ are needed for local development. PostgreSQL 16 is
the default database. Copy `.env.example` to `.env` and adjust database or DHIS2
settings if needed. The demo credentials in the template are those published
for the public DHIS2 demo; use environment variables rather than committing
private credentials.

Install backend dependencies and start PostgreSQL, Flask, and React:

```sh
python -m venv .venv
# Activate the virtual environment using your shell's activation command.
pip install -r requirements.txt
docker compose up -d db
python -m task2.api.app
```

In another terminal:

```sh
cd task3/frontend
npm install
npm run dev
```

The local API process reads `DATABASE_URL` from `.env`. The Compose database
publishes port 5432 so this local process can connect using the default URL.
When the API runs inside Docker Compose, its connection host must be the
Compose service name `db` (as configured for the `api` and `extractor` services);
`localhost` inside a container refers to that container, not PostgreSQL.
The Vite development server proxies `/api` requests to `http://localhost:5000`,
so the browser does not need a separate API origin or CORS configuration.
Open http://localhost:5173. The API is at http://localhost:5000. The Flask app
creates missing tables on startup; `task1/schema.sql` is also provided as the
standalone PostgreSQL schema.

## Task 1 — DHIS2 extraction

The extractor requests monthly analytics for the last twelve *completed*
calendar months and organisation units at DHIS2 level 3 (district). It paginates
both the organisation-unit metadata and analytics responses, retries transient
HTTP failures, logs skipped/non-numeric values, and exits non-zero with a useful
error if DHIS2 or the database cannot be reached. Empty analytics results are
logged as a warning and do not prevent a successful run.

Run it from the repository root after PostgreSQL is available:

```sh
python -m task1.extract
```

By default, the extractor searches the demo for `ANC visits total`, `Maternal
death rate`, and `Measles Coverage` indicators. At least three matches are
needed. These default terms were verified against the public demo metadata. If
the instance uses different indicator names, set `DHIS2_INDICATOR_IDS` to a
comma-separated list of valid indicator IDs, or customize
`DHIS2_INDICATOR_TERMS`. Other supported settings are `DHIS2_BASE_URL`,
`DHIS2_USERNAME`, `DHIS2_PASSWORD`, `DHIS2_PAGE_SIZE`, `DHIS2_TIMEOUT`, and
`DATABASE_URL`; see `.env.example`.

The extractor upserts values by indicator, district, and month, so it can be
rerun safely. Missing DHIS2 values are not written as zero; they remain absent
and lower reporting completeness. `program_area` is inferred from the matched
indicator's name and defaults to `Other`.

## Task 2 — REST API

The API returns JSON and uses 400 for malformed inputs, 404 for unknown
indicators/districts, and 201 for a successfully created flag. `level` defaults
to `district`. The national value is the sum of district records for the
requested period (appropriate for the count-based indicators used here).
Completeness is the percentage of extracted indicators reported by each
district; the expected count is the indicator catalog currently in the database.

Examples:

```sh
curl http://localhost:5000/indicators
curl "http://localhost:5000/data?indicator=Malaria%20cases&period=202501&level=district"
curl "http://localhost:5000/data?indicator=Malaria%20cases&period=202501&level=national"
curl "http://localhost:5000/completeness?period=202501"
curl -X POST http://localhost:5000/flag \
  -H "Content-Type: application/json" \
  -d '{"district":"Freetown","indicator":"ANC visits total","period":"202501","reason":"Unexpected increase"}'
```

Routes:

| Method and path | Purpose |
|---|---|
| `GET /health` | Container/liveness check |
| `GET /indicators` | Indicator name, code, and programme area |
| `GET /data?indicator=<name-or-code>&period=YYYYMM&level=district\|national` | District values or national sum |
| `GET /completeness?period=YYYYMM` | Reported/expected counts and completeness for every district |
| `POST /flag` | Persist a data-quality flag for a known district and indicator |

Run the API and extraction tests:

```sh
pytest task1/tests task2/api/tests
```

## Task 3 — React dashboard

Option A (React) is implemented because a visual district table makes it easier
for a health decision-maker to compare values with completeness at a glance.
The dashboard selects an indicator, shows district values for the most recently
completed month, and marks completeness at or above 80% as on track. The
dashboard uses live API data and displays an actionable empty state before the
first extraction. The screenshot deliverable is `task3/dashboard.png`; it was
captured using isolated synthetic preview data, not from the DHIS2 demo.

![HIC district reporting dashboard](task3/dashboard.png)

## Docker

Copy `.env.example` to `.env`, then run:

```sh
docker compose up --build
```

Compose starts PostgreSQL, the API, and the dashboard. The dashboard proxies
API requests through the Vite server to the API container. To load DHIS2 data,
run the one-off extractor against the Compose PostgreSQL database:

```sh
docker compose --profile extract run --rm extractor
```

The API is exposed on port 5000 and the dashboard on port 5173. PostgreSQL data
persists in the `postgres_data` named volume.

For local development instead of Compose, keep the API running in a separate
terminal (`python -m task2.api.app`) while the frontend is running. Start the
database first with `docker compose up -d db`; the Compose file publishes port
5432 for the local Flask process. The Vite proxy forwards browser `/api/*`
requests to the local API on port 5000.

If running the frontend by itself shows an API connection message, start the
backend and database with `docker compose up -d db api` (or start Flask locally
as shown above), then use the dashboard's **Retry connection** button. Starting
only `npm run dev` does not start the Flask API.

## Known limitations and design notes

- The public DHIS2 demo can be reset or unavailable; its metadata may not include
  indicators matching the default terms. Set valid indicator IDs when needed.
- District level is treated as DHIS2 organisation-unit level 3, which can vary
  by country configuration.
- National totals sum district values. This is appropriate for counts, but not
  for non-additive rates or percentages.
- The completeness denominator is the number of indicators loaded for this
  extraction, not a district-specific DHIS2 reporting schedule.
- No authentication is included, per assignment requirements.
- Python/Flask/SQLAlchemy, PostgreSQL, Docker, and React/Vite were selected to
  keep the service runnable and its persistence model easy to extend.
- AI assistance was used while implementing and documenting this assignment.
