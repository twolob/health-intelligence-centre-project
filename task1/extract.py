import logging
import math
import os
import sys
from datetime import date
from typing import Any

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from task2.api.database import Base, create_database_engine, create_session_factory
from task2.api.models import DataValue, Indicator, OrgUnit

LOGGER = logging.getLogger("hic.extract")


def last_12_months(as_of: date | None = None) -> list[str]:
    """Return the twelve complete calendar months ending before as_of's month."""
    current = as_of or date.today()
    year, month = current.year, current.month - 1
    if month == 0:
        year, month = year - 1, 12

    periods = []
    for _ in range(12):
        periods.append(f"{year:04d}{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(periods))


class DHIS2Client:
    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        page_size: int = 500,
        timeout: int = 30,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.page_size = page_size
        self.timeout = timeout
        self.session = requests.Session()
        self.session.auth = (username, password)
        retry = Retry(
            total=3,
            connect=3,
            read=3,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(("GET",)),
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.session.mount("http://", HTTPAdapter(max_retries=retry))

    def _get_json(self, path: str, params: list[tuple[str, str]]) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            status_text = f" (HTTP {status})" if status else ""
            raise RuntimeError(f"DHIS2 request failed{status_text}: {exc}") from exc
        except ValueError as exc:
            raise RuntimeError(f"DHIS2 returned invalid JSON for {url}") from exc

    def _get_pages(
        self, path: str, params: list[tuple[str, str]], collection: str
    ) -> list[dict[str, Any]]:
        page = 1
        results: list[dict[str, Any]] = []
        while True:
            page_params = params + [
                ("paging", "true"),
                ("pageSize", str(self.page_size)),
                ("page", str(page)),
            ]
            response = self._get_json(path, page_params)
            items = response.get(collection, [])
            if not isinstance(items, list):
                raise RuntimeError(
                    f"Unexpected DHIS2 response: {collection!r} is not a list"
                )
            results.extend(items)

            pager = response.get("pager", {})
            page_count = pager.get("pageCount") if isinstance(pager, dict) else None
            if page_count is not None:
                if page >= int(page_count):
                    break
            elif len(items) < self.page_size:
                break
            page += 1
        return results

    def discover_indicators(self) -> list[dict[str, str]]:
        configured_ids = [
            item.strip()
            for item in os.getenv("DHIS2_INDICATOR_IDS", "").split(",")
            if item.strip()
        ]
        if configured_ids:
            indicators = self._get_json(
                "indicators.json",
                [
                    ("fields", "id,name,code"),
                    ("paging", "false"),
                ],
            ).get("indicators", [])
            by_id = {indicator["id"]: indicator for indicator in indicators}
            missing = [item for item in configured_ids if item not in by_id]
            if missing:
                raise RuntimeError(
                    "Configured DHIS2 indicator IDs were not found: "
                    + ", ".join(missing)
                )
            selected = [by_id[item] for item in configured_ids]
        else:
            terms = [
                term.strip()
                for term in os.getenv(
                    "DHIS2_INDICATOR_TERMS",
                    "ANC visits total,Maternal death rate,Measles Coverage",
                ).split(",")
                if term.strip()
            ]
            selected = []
            seen_ids: set[str] = set()
            for term in terms:
                response = self._get_json(
                    "indicators.json",
                    [
                        ("filter", f"name:ilike:{term}"),
                        ("fields", "id,name,code"),
                        ("paging", "false"),
                    ],
                )
                matches = response.get("indicators", [])
                match = next(
                    (item for item in matches if item.get("id") not in seen_ids),
                    None,
                )
                if match:
                    selected.append(match)
                    seen_ids.add(match["id"])
        if len(selected) < 3:
            raise RuntimeError(
                "Could not identify three DHIS2 indicators. Set "
                "DHIS2_INDICATOR_IDS to three or more valid indicator IDs, or "
                "adjust DHIS2_INDICATOR_TERMS."
            )
        return [
            {
                "id": item["id"],
                "name": item["name"],
                "code": item.get("code") or item["id"],
            }
            for item in selected
        ]

    def district_units(self) -> list[dict[str, Any]]:
        return self._get_pages(
            "organisationUnits.json",
            [
                ("filter", "level:eq:3"),
                ("fields", "id,name,level,parent[id]"),
            ],
            "organisationUnits",
        )

    def analytics(
        self, indicator_ids: list[str], periods: list[str]
    ) -> list[list[str]]:
        rows: list[list[str]] = []
        for indicator_id in indicator_ids:
            for period in periods:
                LOGGER.info(
                    "Requesting DHIS2 analytics for %s, %s", indicator_id, period
                )
                page = 1
                params = [
                    ("dimension", f"dx:{indicator_id}"),
                    ("dimension", f"pe:{period}"),
                    ("dimension", "ou:LEVEL-3"),
                    ("displayProperty", "NAME"),
                    ("paging", "true"),
                    ("pageSize", str(self.page_size)),
                ]
                while True:
                    response = self._get_json(
                        "analytics.json", params + [("page", str(page))]
                    )
                    page_rows = response.get("rows", [])
                    if not isinstance(page_rows, list):
                        raise RuntimeError(
                            "Unexpected DHIS2 analytics response: rows is not a list"
                        )
                    rows.extend(page_rows)

                    pager = response.get("pager", {})
                    page_count = (
                        pager.get("pageCount") if isinstance(pager, dict) else None
                    )
                    if page_count is not None:
                        if page >= int(page_count):
                            break
                    elif len(page_rows) < self.page_size:
                        break
                    page += 1
        return rows


def extract() -> int:
    load_dotenv()
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    base_url = os.getenv("DHIS2_BASE_URL", "https://play.im.dhis2.org/dev/api")
    username = os.getenv("DHIS2_USERNAME", "admin")
    password = os.getenv("DHIS2_PASSWORD", "district")
    database_url = os.getenv(
        "DATABASE_URL", "postgresql+psycopg://hic:hic@localhost:5432/hic"
    )
    try:
        client = DHIS2Client(
            base_url,
            username,
            password,
            page_size=int(os.getenv("DHIS2_PAGE_SIZE", "500")),
            timeout=int(os.getenv("DHIS2_TIMEOUT", "30")),
        )
        indicators = client.discover_indicators()
        districts = client.district_units()
        periods = last_12_months()
        LOGGER.info(
            "Extracting %d indicators for %d district units across %d months",
            len(indicators),
            len(districts),
            len(periods),
        )
        rows = client.analytics([item["id"] for item in indicators], periods)

        engine = create_database_engine(database_url)
        Base.metadata.create_all(engine)
        session = create_session_factory(engine)()
        try:
            indicator_by_id = {}
            for item in indicators:
                record = session.get(Indicator, item["id"])
                if record is None:
                    record = Indicator(id=item["id"])
                    session.add(record)
                record.name = item["name"]
                record.code = item["code"]
                indicator_name = item["name"].lower()
                if "maternal" in indicator_name or indicator_name.startswith("anc "):
                    record.program_area = "Maternal health"
                elif any(
                    term in indicator_name
                    for term in ("malaria", "immunisation", "immunization", "measles")
                ):
                    record.program_area = (
                        "Malaria" if "malaria" in indicator_name else "Immunisation"
                    )
                else:
                    record.program_area = "Other"
                indicator_by_id[item["id"]] = record

            district_by_id = {}
            for item in districts:
                record = session.get(OrgUnit, item["id"])
                if record is None:
                    record = OrgUnit(id=item["id"])
                    session.add(record)
                record.name = item["name"]
                record.level = int(item.get("level", 3))
                parent = item.get("parent") or {}
                record.parent_id = parent.get("id")
                district_by_id[item["id"]] = record
            session.flush()

            saved_count = 0
            skipped_count = 0
            for row in rows:
                if len(row) < 4:
                    LOGGER.warning("Skipping malformed DHIS2 analytics row: %r", row)
                    skipped_count += 1
                    continue
                indicator_id, period, org_unit_id, raw_value = row[:4]
                if (
                    indicator_id not in indicator_by_id
                    or org_unit_id not in district_by_id
                    or period not in periods
                ):
                    skipped_count += 1
                    continue
                try:
                    value = float(raw_value)
                except (TypeError, ValueError):
                    LOGGER.warning("Skipping non-numeric data value %r", raw_value)
                    skipped_count += 1
                    continue
                if not math.isfinite(value):
                    LOGGER.warning("Skipping non-finite data value %r", raw_value)
                    skipped_count += 1
                    continue
                session.merge(
                    DataValue(
                        indicator_id=indicator_id,
                        org_unit_id=org_unit_id,
                        period=period,
                        value=value,
                    )
                )
                saved_count += 1
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
            engine.dispose()

        if not rows:
            LOGGER.warning("DHIS2 returned no values for the requested 12-month period")
        LOGGER.info("Saved %d values; skipped %d rows", saved_count, skipped_count)
        return 0
    except Exception as exc:
        LOGGER.error("Extraction failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(extract())
