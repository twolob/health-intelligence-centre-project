from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from task2.api.database import Base


class Indicator(Base):
    __tablename__ = "indicators"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    program_area: Mapped[str] = mapped_column(
        String(100), nullable=False, default="Other"
    )
    values: Mapped[list["DataValue"]] = relationship(back_populates="indicator")


class OrgUnit(Base):
    __tablename__ = "org_units"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    values: Mapped[list["DataValue"]] = relationship(back_populates="org_unit")


class DataValue(Base):
    __tablename__ = "data_values"

    indicator_id: Mapped[str] = mapped_column(
        ForeignKey("indicators.id"), primary_key=True
    )
    org_unit_id: Mapped[str] = mapped_column(ForeignKey("org_units.id"), primary_key=True)
    period: Mapped[str] = mapped_column(String(6), primary_key=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    indicator: Mapped[Indicator] = relationship(back_populates="values")
    org_unit: Mapped[OrgUnit] = relationship(back_populates="values")


class DataFlag(Base):
    __tablename__ = "flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    org_unit_id: Mapped[str] = mapped_column(ForeignKey("org_units.id"), nullable=False)
    indicator_id: Mapped[str] = mapped_column(ForeignKey("indicators.id"), nullable=False)
    period: Mapped[str] = mapped_column(String(6), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
