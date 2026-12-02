import pytest

from task2.api.app import create_app
from task2.api.models import DataValue, Indicator, OrgUnit


@pytest.fixture
def client(tmp_path):
    database_path = tmp_path / "test.sqlite"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{database_path}",
            "AUTO_CREATE_SCHEMA": True,
            "CORS_ORIGINS": [],
        }
    )
    with app.app_context():
        session = app.session_factory()
        session.add_all(
            [
                Indicator(
                    id="ind-malaria",
                    code="MAL",
                    name="Malaria cases",
                    program_area="Malaria",
                ),
                Indicator(
                    id="ind-immunisation",
                    code="IMM",
                    name="Immunisation coverage",
                    program_area="Immunisation",
                ),
                Indicator(
                    id="ind-maternal",
                    code="MAT",
                    name="Maternal visits",
                    program_area="Maternal health",
                ),
                OrgUnit(id="district-a", name="District A", level=3),
                OrgUnit(id="district-b", name="District B", level=3),
            ]
        )
        session.flush()
        session.add_all(
            [
                DataValue(
                    indicator_id="ind-malaria",
                    org_unit_id="district-a",
                    period="202501",
                    value=12,
                ),
                DataValue(
                    indicator_id="ind-malaria",
                    org_unit_id="district-b",
                    period="202501",
                    value=8,
                ),
                DataValue(
                    indicator_id="ind-immunisation",
                    org_unit_id="district-a",
                    period="202501",
                    value=87.5,
                ),
            ]
        )
        session.commit()
        session.close()
    yield app.test_client()
    app.extensions["hic_engine"].dispose()
