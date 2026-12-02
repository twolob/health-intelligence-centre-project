import React, { useEffect, useMemo, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

function mostRecentCompletePeriod() {
  const date = new Date();
  date.setDate(1);
  date.setMonth(date.getMonth() - 1);
  return `${date.getFullYear()}${String(date.getMonth() + 1).padStart(2, "0")}`;
}

async function getJson(path) {
  try {
    const response = await fetch(`${API_BASE}${path}`);
    let body;
    try {
      body = await response.json();
    } catch {
      throw new Error(
        "The API did not return JSON. Start the Flask API and database, then retry. See the README for setup commands.",
      );
    }
    if (!response.ok) {
      throw new Error(body.error || `Request failed (${response.status})`);
    }
    return body;
  } catch (requestError) {
    if (requestError instanceof TypeError) {
      throw new Error(
        "Cannot reach the Flask API. Start the API and database, then retry. See the README for setup commands.",
      );
    }
    throw requestError;
  }
}

export default function App() {
  const [indicators, setIndicators] = useState([]);
  const [selectedCode, setSelectedCode] = useState("");
  const [rows, setRows] = useState([]);
  const [completeness, setCompleteness] = useState({});
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [retryCount, setRetryCount] = useState(0);
  const period = useMemo(mostRecentCompletePeriod, []);

  useEffect(() => {
    let active = true;
    getJson("/indicators")
      .then((items) => {
        if (!active) return;
        setIndicators(items);
        if (items.length) setSelectedCode(items[0].code);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [retryCount]);

  useEffect(() => {
    if (!selectedCode) return undefined;
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      getJson(
        `/data?indicator=${encodeURIComponent(selectedCode)}&period=${period}&level=district`,
      ),
      getJson(`/completeness?period=${period}`),
    ])
      .then(([dataResponse, completenessResponse]) => {
        if (!active) return;
        setRows(dataResponse.data);
        setCompleteness(
          Object.fromEntries(
            completenessResponse.map((item) => [item.district, item.completeness]),
          ),
        );
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedCode, period, retryCount]);

  const selectedIndicator = indicators.find((item) => item.code === selectedCode);

  return (
    <main className="page-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Health Intelligence Centre home">
          <span className="brand-mark" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
          </span>
          <span>HIC<span className="brand-divider">/</span>INSIGHTS</span>
        </a>
        <span className="environment-tag"><span /> DEMO ENVIRONMENT</span>
      </header>

      <section className="intro">
        <p className="eyebrow">NATIONAL HEALTH INTELLIGENCE</p>
        <h1>District reporting</h1>
        <p className="intro-copy">
          A clear view of indicator performance and reporting completeness across districts.
        </p>
      </section>

      <section className="dashboard-card" aria-label="District indicator dashboard">
        <div className="toolbar">
          <label htmlFor="indicator-select">Health indicator</label>
          <select
            id="indicator-select"
            value={selectedCode}
            onChange={(event) => setSelectedCode(event.target.value)}
            disabled={!indicators.length}
          >
            {indicators.map((item) => (
              <option key={item.code} value={item.code}>{item.name}</option>
            ))}
          </select>
          <div className="period-chip">
            <span className="period-label">REPORTING PERIOD</span>
            <strong>{period.slice(0, 4)}-{period.slice(4)}</strong>
          </div>
        </div>

        <div className="table-heading">
          <div>
            <p className="eyebrow">DISTRICT SNAPSHOT</p>
            <h2>{selectedIndicator?.name || "Indicator values"}</h2>
          </div>
          <div className="legend"><span /> Completeness ≥ 80%</div>
        </div>

        {error && (
          <div className="notice error" role="alert">
            <p>{error}</p>
            <button
              className="retry-button"
              type="button"
              onClick={() => setRetryCount((count) => count + 1)}
            >
              Retry connection
            </button>
          </div>
        )}
        {!error && loading && <div className="notice">Loading district data…</div>}
        {!error && !loading && rows.length === 0 && (
          <div className="notice">
            No district values were found for {period}. Run the DHIS2 extractor to load data.
          </div>
        )}
        {!error && !loading && rows.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">District</th>
                  <th scope="col">Reported value</th>
                  <th scope="col">Completeness</th>
                  <th scope="col">Reporting status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const score = completeness[row.organisation_unit] ?? 0;
                  const complete = score >= 80;
                  return (
                    <tr key={row.organisation_unit}>
                      <td className="district-name">{row.organisation_unit}</td>
                      <td>{Number(row.value).toLocaleString()}</td>
                      <td>{score.toFixed(1)}%</td>
                      <td>
                        <span className={`status ${complete ? "complete" : "incomplete"}`}>
                          <span /> {complete ? "On track" : "Below target"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <footer className="card-footer">
          <span>{rows.length} district{rows.length === 1 ? "" : "s"} with reported values</span>
          <span>Completeness target <strong>80%</strong></span>
        </footer>
      </section>
      <footer className="page-footer">Health Intelligence Centre <span>·</span> Data for better decisions</footer>
    </main>
  );
}
