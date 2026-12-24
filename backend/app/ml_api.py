"""REST surface for demand experiments, monitoring and inventory scenarios."""

import logging
from datetime import date, datetime, timezone
from enum import IntEnum
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import admin_user, current_user
from .db import get_db
from .explanations import Explanation, explain
from .forecast import (
    ALL, MIN_DAYS, forecast_payload, mutation_lock, run_dict, train, training_products,
)
from .inventory import inventory_report
from .ml_models import ForecastRun, PredictionLog
from .models import Product

router = APIRouter(tags=["Planning"], dependencies=[Depends(current_user)])
logger = logging.getLogger(__name__)


class Horizon(IntEnum):
    week = 7
    month = 30
    quarter = 90


class Metrics(BaseModel):
    model: str
    mae: float
    rmse: float
    wape: float | None


class Run(Metrics):
    id: str
    product_id: str
    trained_at: datetime
    drift: bool
    p_value: float
    fold_days: int
    artifact: str


class TrainingHistory(BaseModel):
    training: list[str]
    runs: list[Run]


class Evaluation(Metrics):
    validation_mae: float
    params: dict
    selected: bool


class DailyUnits(BaseModel):
    date: date
    units: float


class Prediction(DailyUnits):
    lower: float
    upper: float


class Forecast(BaseModel):
    product_id: str
    name: str
    start_date: date
    end_date: date
    history: list[DailyUnits]
    forecast: list[Prediction]
    total: float
    training: bool
    run: Run | None
    evaluations: list[Evaluation]
    runs: list[Run]


@router.get("/forecast", response_model=Forecast)
def get_forecast(
    product_id: str = Query(ALL, min_length=1, max_length=64),
    horizon: Horizon = Horizon.month,
    db: Session = Depends(get_db),
):
    try:
        payload = forecast_payload(db, product_id=product_id, horizon=int(horizon))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if payload["run"]:
        run_id = payload["run"]["id"]
        logger.info("Served forecast run=%s horizon=%s total=%s", run_id, int(horizon), payload["total"])
        # Do not block readers or mix snapshots during a dataset replacement.
        if mutation_lock.acquire(blocking=False):
            try:
                if db.get(ForecastRun, run_id):
                    db.add(PredictionLog(run_id=run_id, horizon=int(horizon),
                                         served_at=datetime.now(timezone.utc), total=payload["total"]))
                    db.commit()
            finally:
                mutation_lock.release()
    return payload


@router.get("/forecast/explanation", response_model=Explanation)
def forecast_explanation(
    run_id: str = Query(pattern=r"^[a-f0-9]{32}$"),
    horizon: Horizon = Horizon.month,
    db: Session = Depends(get_db),
):
    try:
        result = explain(db, run_id, int(horizon))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if result is None:
        raise HTTPException(404, "Forecast version unavailable. Refresh the forecast.")
    return result


@router.get("/models", response_model=TrainingHistory)
def get_runs(db: Session = Depends(get_db)):
    stmt = select(ForecastRun).order_by(ForecastRun.trained_at.desc()).limit(100)
    return {"training": sorted(training_products), "runs": [run_dict(r) for r in db.scalars(stmt)]}


@router.post("/models/train", response_model=Run, dependencies=[Depends(admin_user)])
def retrain(product_id: str = Query(ALL, min_length=1, max_length=64), db: Session = Depends(get_db)):
    if not mutation_lock.acquire(blocking=False):
        raise HTTPException(409, "Dataset or model update in progress. Retry shortly.")
    try:
        if product_id != ALL and db.get(Product, product_id) is None:
            raise HTTPException(404, "Unknown product.")
        run = train(db, product_id)
        if run is None:
            raise HTTPException(422, f"At least {MIN_DAYS} calendar days of sales history required.")
        db.commit()
        logger.info("Trained run=%s model=%s sample=%s", run.id, run.model, run.dataset_id)
        return run_dict(run)
    except Exception:
        db.rollback()
        raise
    finally:
        mutation_lock.release()


Status = Literal["Reorder", "Overstock", "Healthy"]


class InventoryRow(BaseModel):
    product_id: str
    name: str
    on_hand: int
    lead_time: int
    holding_cost: float
    order_cost: float
    service_level: float
    unit_cost: float
    model: str
    abc: Literal["A", "B", "C"]
    daily_demand: float
    safety_stock: int
    reorder_point: int
    eoq: int
    risk: float
    turnover: float | None
    coverage: float | None
    status: Status
    recommended: int
    origin: str


class InventoryPage(BaseModel):
    total: int
    reorder_count: int
    overstock_count: int
    items: list[InventoryRow]


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    product_id: str = Field(min_length=1, max_length=64)
    lead_time: int | None = Field(None, ge=1, le=90)
    holding_cost: float | None = Field(None, ge=0.0001, le=10_000_000)
    order_cost: float | None = Field(None, ge=0.0001, le=10_000_000)
    service_level: float | None = Field(None, gt=0.50, lt=1.0)
    on_hand: int | None = Field(None, ge=0, le=2_000_000_000)
    price_change_pct: float = Field(0, ge=-80, le=200)
    demand_change_pct: float = Field(0, ge=-100, le=300)
    price_elasticity: float = Field(0, ge=0, le=3)
    supplier_delay_days: int = Field(0, ge=0, le=89)


class DailyStock(DailyUnits):
    without_order: float
    original: float
    lost: float


class Plan(BaseModel):
    price: float | None
    requested: float
    sold: float
    lost: float
    order: int
    risk: float
    lead_days: int
    revenue: float | None
    gross_profit: float | None
    holding: float
    ordering: float
    contribution: float | None


class Simulation(InventoryRow):
    baseline: Plan
    scenario: Plan
    demand_factor: float
    simulation: list[DailyStock]
    lost_units: float
    lost_without_order: float


@router.get("/inventory", response_model=InventoryPage)
def get_inventory(
    q: str = Query("", max_length=255),
    status: Status | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows = inventory_report(db)
    query = q.strip().casefold()
    if query:
        rows = [r for r in rows if query in (r["product_id"] + " " + r["name"]).casefold()]
    reorder = sum(r["status"] == "Reorder" for r in rows)
    overstock = sum(r["status"] == "Overstock" for r in rows)
    if status:
        rows = [r for r in rows if r["status"] == status]
    start = (page - 1) * page_size
    return {"total": len(rows), "reorder_count": reorder, "overstock_count": overstock,
            "items": rows[start:start + page_size]}


@router.post("/inventory/simulate", response_model=Simulation)
def simulate_inventory(scenario: Scenario, db: Session = Depends(get_db)):
    inputs = scenario.model_dump(exclude_none=True, exclude={"product_id"})
    try:
        rows = inventory_report(db, scenario.product_id, inputs)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not rows:
        raise HTTPException(404, "Unknown inventory item.")
    return rows[0]
