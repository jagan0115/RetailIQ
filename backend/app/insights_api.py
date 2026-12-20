"""Authenticated read surfaces for derived insights and an atomic review action."""
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .assistant import answer_question
from .auth import current_user
from .db import get_db
from .insight_models import Alert, Anomaly, BasketRule, CustomerSegment, InsightSnapshot
from .intelligence import rule_query
from .models import User
from .sales import active

router = APIRouter(tags=["Intelligence"], dependencies=[Depends(current_user)])
DB = Annotated[Session, Depends(get_db)]
Search = Annotated[str, Query(max_length=120)]
Page = Annotated[int, Query(ge=1, le=1_000_000)]
Size = Annotated[int, Query(ge=1, le=100)]


def snapshot(db: Session) -> InsightSnapshot:
    current = db.get(InsightSnapshot, active(db).id)
    if current is None:
        raise HTTPException(409, "Insights are unavailable. Run the complete import first.")
    return current


def count_rows(db: Session, query) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery()))


class Customer(BaseModel):
    customer_id: str
    segment: str
    recency: int
    frequency: int
    monetary: float


class Customers(BaseModel):
    total: int
    repeat_rate: float
    avg_spend: float
    k: int
    silhouette: float | None
    elbow: list[dict]
    elbow_k: int | None
    segments: list[dict]
    cohorts: list[dict]
    matched: int
    items: list[Customer]


@router.get("/customers")
def customers(db: DB, page: Page = 1, size: Size = 20,
              q: Search = "", segment: Search = "") -> Customers:
    summary = snapshot(db).customers
    c = CustomerSegment
    query = select(c.customer_id, c.recency, c.frequency, c.monetary, c.segment)
    if segment:
        query = query.where(c.segment == segment)
    if q:
        query = query.where(
            c.customer_id.icontains(q, autoescape=True) | c.segment.icontains(q, autoescape=True)
        )
    matched = count_rows(db, query)
    query = query.order_by(c.monetary.desc(), c.customer_id).limit(size).offset((page - 1) * size)
    return Customers(**summary, matched=matched, items=db.execute(query).mappings().all())


class Rule(BaseModel):
    antecedent_id: str
    consequent_id: str
    antecedent: str
    consequent: str
    pair_count: int
    support: float
    confidence: float
    lift: float


class Basket(BaseModel):
    orders: int
    products: int
    eligible_products: int
    product_cap_applied: bool
    min_count: int
    total: int
    items: list[Rule]


@router.get("/basket")
def basket(
    db: DB, page: Page = 1, size: Size = 20, q: Search = "",
    min_support: Annotated[float, Query(ge=.001, le=1)] = .005,
    min_confidence: Annotated[float, Query(ge=0, le=1)] = .1,
    min_lift: Annotated[float, Query(ge=0, le=1000)] = 1,
) -> Basket:
    summary = snapshot(db).basket
    query = rule_query(min_support, min_confidence, min_lift, q)
    total = count_rows(db, query)
    query = query.order_by(
        BasketRule.lift.desc(), BasketRule.pair_count.desc(), BasketRule.confidence.desc(),
        BasketRule.antecedent_id, BasketRule.consequent_id,
    ).limit(size).offset((page - 1) * size)
    return Basket(**summary, total=total, items=db.execute(query).mappings().all())


class Event(BaseModel):
    id: int
    date: date
    kind: str
    subject: str
    reason: str
    score: float
    severity: str
    acknowledged: bool


class Alerts(BaseModel):
    total: int
    open: int
    high: int
    kinds: list[str]
    items: list[Event]


@router.get("/alerts")
def alerts(
    db: DB, page: Page = 1, size: Size = 20, q: Search = "", kind: Search = "",
    severity: Literal["", "high", "medium", "low"] = "",
    status: Literal["", "open", "acknowledged"] = "",
) -> Alerts:
    a = Anomaly
    acknowledged = Alert.acknowledged_at.is_not(None)
    query = select(
        Alert.id, a.date, a.kind, a.subject, a.reason, a.score, a.severity,
        acknowledged.label("acknowledged"),
    ).select_from(Alert).join(a, Alert.anomaly_id == a.id)
    pending = query.where(~acknowledged)
    if status:
        query = query.where(acknowledged if status == "acknowledged" else ~acknowledged)
    if q:
        query = query.where(
            a.subject.icontains(q, autoescape=True) | a.reason.icontains(q, autoescape=True)
            | a.kind.icontains(q, autoescape=True)
        )
    if severity:
        query = query.where(a.severity == severity)
    if kind:
        query = query.where(a.kind == kind)
    total = count_rows(db, query)
    # Keep simulated stock mismatches from burying observed trading anomalies.
    query = query.order_by(
        acknowledged, a.kind == "Inventory", a.score.desc(), a.date.desc(), Alert.id,
    ).limit(size).offset((page - 1) * size)
    return Alerts(
        total=total, open=count_rows(db, pending), high=count_rows(db, pending.where(a.severity == "high")),
        kinds=db.scalars(select(a.kind).distinct().order_by(a.kind)).all(),
        items=db.execute(query).mappings().all(),
    )


class Acknowledgement(BaseModel):
    id: int
    acknowledged: bool


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: int, db: DB, user: User = Depends(current_user)) -> Acknowledgement:
    # A second reviewer cannot overwrite the original reviewer or time.
    changed = db.execute(
        update(Alert).where(Alert.id == alert_id, Alert.acknowledged_at.is_(None))
        .values(acknowledged_by=user.id, acknowledged_at=datetime.now(timezone.utc))
    )
    if not changed.rowcount and db.get(Alert, alert_id) is None:
        raise HTTPException(404, "No such alert.")
    db.commit()
    return Acknowledgement(id=alert_id, acknowledged=True)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=400, pattern=r"\S")


class Answer(BaseModel):
    answer: str
    source: str
    start: date
    end: date
    rows: list[dict[str, str | int | float]]


@router.post("/assistant")
def assistant(payload: Question, db: DB) -> Answer:
    return Answer(**answer_question(db, payload.question))
