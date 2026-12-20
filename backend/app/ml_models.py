"""Forecast experiment registry. One row per model run and per future day."""

from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class ForecastRun(Base):
    __tablename__ = "forecast_runs"
    __table_args__ = (Index("ix_forecast_latest", "product_id", "trained_at"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id"))
    model: Mapped[str]
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    artifact: Mapped[str]
    fold_days: Mapped[int]
    mae: Mapped[float]
    rmse: Mapped[float]
    wape: Mapped[float | None]
    p_value: Mapped[float]
    drift: Mapped[bool]
    details: Mapped[dict] = mapped_column(JSON)


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"
    __table_args__ = (UniqueConstraint("run_id", "model"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("forecast_runs.id"))
    model: Mapped[str]
    params: Mapped[dict] = mapped_column(JSON)
    validation_mae: Mapped[float]
    mae: Mapped[float]
    rmse: Mapped[float]
    wape: Mapped[float | None]
    selected: Mapped[bool]


class DemandForecast(Base):
    __tablename__ = "demand_forecasts"
    __table_args__ = (
        UniqueConstraint("run_id", "date"),
        CheckConstraint("lower >= 0 AND lower <= units AND units <= upper"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("forecast_runs.id"))
    date: Mapped[date]
    units: Mapped[float]
    lower: Mapped[float]
    upper: Mapped[float]


class PredictionLog(Base):
    __tablename__ = "prediction_logs"
    __table_args__ = (CheckConstraint("horizon IN (7,30,90)"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("forecast_runs.id"), index=True)
    served_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    horizon: Mapped[int]
    total: Mapped[float]
