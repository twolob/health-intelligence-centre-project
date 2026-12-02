def test_get_indicators_returns_catalog(client):
    response = client.get("/indicators")

    assert response.status_code == 200
    assert len(response.json) == 3
    assert response.json[0]["name"] == "Immunisation coverage"


def test_get_data_returns_district_values_and_national_sum(client):
    district_response = client.get(
        "/data?indicator=Malaria%20cases&period=202501&level=district"
    )
    national_response = client.get(
        "/data?indicator=MAL&period=202501&level=national"
    )

    assert district_response.status_code == 200
    assert district_response.json["data"] == [
        {"organisation_unit": "District A", "value": 12.0},
        {"organisation_unit": "District B", "value": 8.0},
    ]
    assert national_response.status_code == 200
    assert national_response.json["data"] == [
        {"organisation_unit": "National", "value": 20.0}
    ]


def test_get_data_rejects_bad_period_and_unknown_indicator(client):
    assert client.get("/data?indicator=MAL&period=202513").status_code == 400
    assert client.get("/data?indicator=Unknown&period=202501").status_code == 404


def test_get_completeness_uses_indicator_catalog_as_expected_count(client):
    response = client.get("/completeness?period=202501")

    assert response.status_code == 200
    assert response.json == [
        {
            "district": "District A",
            "period": "202501",
            "reported": 2,
            "expected": 3,
            "completeness": 66.67,
        },
        {
            "district": "District B",
            "period": "202501",
            "reported": 1,
            "expected": 3,
            "completeness": 33.33,
        },
    ]


def test_post_flag_persists_valid_flag_and_rejects_bad_input(client):
    response = client.post(
        "/flag",
        json={
            "district": "District A",
            "indicator": "Malaria cases",
            "period": "202501",
            "reason": "Unexpected increase",
        },
    )

    assert response.status_code == 201
    assert response.json["district"] == "District A"
    assert response.json["reason"] == "Unexpected increase"
    assert client.post("/flag", json={"district": "District A"}).status_code == 400
    assert (
        client.post(
            "/flag",
            json={
                "district": "missing",
                "indicator": "Malaria cases",
                "period": "202501",
                "reason": "Check",
            },
        ).status_code
        == 404
    )


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json == {"status": "ok"}
