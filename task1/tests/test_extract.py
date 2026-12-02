from datetime import date

from task1.extract import DHIS2Client, last_12_months


def test_last_12_months_returns_twelve_completed_months_across_year_boundary():
    assert last_12_months(date(2025, 1, 15)) == [
        "202401",
        "202402",
        "202403",
        "202404",
        "202405",
        "202406",
        "202407",
        "202408",
        "202409",
        "202410",
        "202411",
        "202412",
    ]


def test_get_pages_fetches_each_page_until_pager_count():
    client = DHIS2Client("https://example.test/api", "user", "pass", page_size=2)
    requests = []
    responses = [
        {"organisationUnits": [{"id": "a"}, {"id": "b"}], "pager": {"pageCount": 2}},
        {"organisationUnits": [{"id": "c"}], "pager": {"pageCount": 2}},
    ]

    def fake_get_json(path, params):
        requests.append((path, params))
        return responses[len(requests) - 1]

    client._get_json = fake_get_json
    result = client._get_pages("organisationUnits.json", [], "organisationUnits")

    assert [item["id"] for item in result] == ["a", "b", "c"]
    assert [dict(params)["page"] for _, params in requests] == ["1", "2"]


def test_analytics_fetches_every_page():
    client = DHIS2Client("https://example.test/api", "user", "pass", page_size=1)
    requests = []

    def fake_get_json(path, params):
        requests.append((path, params))
        dimensions = [value for key, value in params if key == "dimension"]
        page = next(value for key, value in params if key == "page")
        period = next(value[3:] for value in dimensions if value.startswith("pe:"))
        if period == "202501" and page == "1":
            return {
                "rows": [["indicator", "202501", "district-a", "4"]],
                "pager": {"pageCount": 2},
            }
        if period == "202501":
            return {
                "rows": [["indicator", "202501", "district-b", "6"]],
                "pager": {"pageCount": 2},
            }
        return {
            "rows": [["indicator", "202502", "district-a", "5"]],
            "pager": {"pageCount": 1},
        }

    client._get_json = fake_get_json
    result = client.analytics(["indicator"], ["202501", "202502"])

    assert len(result) == 3
    assert [dict(params)["page"] for _, params in requests] == ["1", "2", "1"]


def test_default_indicator_discovery_uses_three_health_areas(monkeypatch):
    monkeypatch.delenv("DHIS2_INDICATOR_IDS", raising=False)
    monkeypatch.delenv("DHIS2_INDICATOR_TERMS", raising=False)
    client = DHIS2Client("https://example.test/api", "user", "pass")
    matches = {
        "ANC visits total": {"id": "anc", "name": "ANC visits total"},
        "Maternal death rate": {
            "id": "maternal",
            "name": "Maternal death rate by registered live births",
        },
        "Measles Coverage": {"id": "measles", "name": "Measles Coverage <1y"},
    }

    def fake_get_json(_path, params):
        term = next(value.split(":", 2)[2] for key, value in params if key == "filter")
        return {"indicators": [matches[term]]}

    client._get_json = fake_get_json
    result = client.discover_indicators()

    assert [item["id"] for item in result] == ["anc", "maternal", "measles"]
