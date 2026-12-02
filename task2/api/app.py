import os
import re
from datetime import datetime

from flask import Flask, g, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv
from sqlalchemy import func, select

from task2.api.database import Base, create_database_engine, create_session_factory
from task2.api.models import DataFlag, DataValue, Indicator, OrgUnit

PERIOD_PATTERN = re.compile(r"^\d{6}$")


def valid_period(value: str | None) -> bool:
    if value is None or PERIOD_PATTERN.fullmatch(value) is None:
        return False
    try:
        datetime.strptime(value, "%Y%m")
    except ValueError:
        return False
    return True


def create_app(test_config: dict | None = None) -> Flask:
    load_dotenv()
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE_URL=os.getenv(
            "DATABASE_URL", "postgresql+psycopg://hic:hic@localhost:5432/hic"
        ),
        AUTO_CREATE_SCHEMA=True,
        CORS_ORIGINS=os.getenv("CORS_ORIGINS", "http://localhost:5173"),
    )
    if test_config:
        app.config.update(test_config)

    engine = create_database_engine(app.config["DATABASE_URL"])
    if app.config["AUTO_CREATE_SCHEMA"]:
        Base.metadata.create_all(engine)
    app.session_factory = create_session_factory(engine)
    app.extensions["hic_engine"] = engine
    origins = app.config["CORS_ORIGINS"]
    CORS(app, origins=origins.split(",") if isinstance(origins, str) else origins)

    @app.before_request
    def open_session():
        g.db = app.session_factory()

    @app.teardown_appcontext
    def close_session(_error=None):
        db_session = g.pop("db", None)
        if db_session is not None:
            db_session.close()

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/indicators")
    def indicators():
        records = g.db.scalars(select(Indicator).order_by(Indicator.name)).all()
        return jsonify(
            [
                {
                    "name": item.name,
                    "code": item.code,
                    "program_area": item.program_area,
                }
                for item in records
            ]
        )

    @app.get("/data")
    def data():
        indicator_name = request.args.get("indicator", "").strip()
        period = request.args.get("period", "")
        level = request.args.get("level", "district").strip().lower()
        if not indicator_name:
            return jsonify({"error": "Query parameter 'indicator' is required"}), 400
        if not valid_period(period):
            return jsonify({"error": "period must be a valid YYYYMM value"}), 400
        if level not in {"district", "national"}:
            return jsonify({"error": "level must be 'district' or 'national'"}), 400

        indicator = g.db.scalar(
            select(Indicator).where(
                func.lower(Indicator.name) == indicator_name.lower()
            )
        )
        if indicator is None:
            indicator = g.db.scalar(
                select(Indicator).where(
                    func.lower(Indicator.code) == indicator_name.lower()
                )
            )
        if indicator is None:
            return jsonify({"error": f"Unknown indicator: {indicator_name}"}), 404

        query = (
            select(OrgUnit.name, DataValue.value)
            .join(DataValue, DataValue.org_unit_id == OrgUnit.id)
            .where(
                DataValue.indicator_id == indicator.id,
                DataValue.period == period,
                OrgUnit.level == 3,
            )
            .order_by(OrgUnit.name)
        )
        records = g.db.execute(query).all()
        if level == "national":
            total = sum(value for _name, value in records)
            result = [{"organisation_unit": "National", "value": total}] if records else []
        else:
            result = [
                {"organisation_unit": name, "value": value}
                for name, value in records
            ]
        return jsonify(
            {
                "indicator": indicator.name,
                "period": period,
                "level": level,
                "data": result,
            }
        )

    @app.get("/completeness")
    def completeness():
        period = request.args.get("period", "")
        if not valid_period(period):
            return jsonify({"error": "period must be a valid YYYYMM value"}), 400

        expected_count = g.db.scalar(select(func.count()).select_from(Indicator)) or 0
        districts = g.db.scalars(
            select(OrgUnit).where(OrgUnit.level == 3).order_by(OrgUnit.name)
        ).all()
        reported_rows = g.db.execute(
            select(DataValue.org_unit_id, func.count(DataValue.indicator_id))
            .join(OrgUnit, OrgUnit.id == DataValue.org_unit_id)
            .where(DataValue.period == period, OrgUnit.level == 3)
            .group_by(DataValue.org_unit_id)
        ).all()
        reported_by_district = dict(reported_rows)
        result = []
        for district in districts:
            reported = reported_by_district.get(district.id, 0)
            percentage = (reported / expected_count * 100) if expected_count else 0
            result.append(
                {
                    "district": district.name,
                    "period": period,
                    "reported": reported,
                    "expected": expected_count,
                    "completeness": round(percentage, 2),
                }
            )
        return jsonify(result)

    @app.post("/flag")
    def create_flag():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be a JSON object"}), 400

        required_fields = ("district", "indicator", "period", "reason")
        missing_fields = [
            field
            for field in required_fields
            if not isinstance(payload.get(field), str) or not payload[field].strip()
        ]
        if missing_fields:
            return jsonify(
                {"error": "Required non-empty fields: " + ", ".join(missing_fields)}
            ), 400
        period = payload["period"].strip()
        if not valid_period(period):
            return jsonify({"error": "period must be a valid YYYYMM value"}), 400

        indicator = g.db.scalar(
            select(Indicator).where(
                func.lower(Indicator.name) == payload["indicator"].strip().lower()
            )
        )
        if indicator is None:
            return jsonify({"error": f"Unknown indicator: {payload['indicator']}"}), 404
        district = g.db.scalar(
            select(OrgUnit).where(
                func.lower(OrgUnit.name) == payload["district"].strip().lower(),
                OrgUnit.level == 3,
            )
        )
        if district is None:
            return jsonify({"error": f"Unknown district: {payload['district']}"}), 404

        flag = DataFlag(
            org_unit_id=district.id,
            indicator_id=indicator.id,
            period=period,
            reason=payload["reason"].strip(),
        )
        g.db.add(flag)
        g.db.commit()
        return jsonify(
            {
                "id": flag.id,
                "district": district.name,
                "indicator": indicator.name,
                "period": flag.period,
                "reason": flag.reason,
            }
        ), 201

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "Not found"}), 404

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
