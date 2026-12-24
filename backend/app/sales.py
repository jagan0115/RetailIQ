"""Sales API. Collapse qualifying lines to invoices before counting orders."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import current_user
from .business import Insight, business_insights
from .db import get_db
from .models import Dataset, Inventory, Product, Transaction as T, TransactionItem as I

router = APIRouter(tags=["Sales"], dependencies=[Depends(current_user)])
Interval = Literal["daily", "weekly", "monthly"]


class DatasetInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source: str
    kind: str
    row_count: int
    start_date: date
    end_date: date
    metadata_json: dict
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def aware_timestamp(cls, value):
        # SQLite strips offsets from datetime values. Imports use UTC.
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class Filters(BaseModel):
    start: date | None = None
    end: date | None = None
    country: str | None = None
    product_id: str | None = None
    interval: Interval = "weekly"


class Metrics(BaseModel):
    revenue: float
    orders: int
    units: int
    customers: int
    aov: float
    returning_rate: float | None
    cancellation_rate: float | None
    return_rate: float | None
    net: float
    estimated_profit: float
    cancellations: int
    returns: int


class Sales(BaseModel):
    insights: list[Insight]
    start: date
    end: date
    prior_start: date
    prior_end: date
    comparable: bool
    metrics: Metrics
    previous: Metrics
    growth: float | None
    trend: list[dict]
    products: list[dict]
    countries: list[dict]
    heatmap: list[list[float]]


def active(db: Session) -> Dataset:
    ds = db.scalar(select(Dataset).order_by(Dataset.id.desc()).limit(1))
    if ds is None:
        raise HTTPException(409, "Import a dataset first.")
    return ds


@router.get("/catalog")
def catalog(db: Session = Depends(get_db)) -> dict:
    ds = db.scalar(select(Dataset).order_by(Dataset.id.desc()).limit(1))
    return {"dataset": DatasetInfo.model_validate(ds) if ds else None,
            "countries": db.scalars(select(T.country).distinct().order_by(T.country)).all(),
            "products": [dict(r) for r in db.execute(select(Product.id, Product.name)
                                                       .order_by(Product.name)).mappings()]}


def criteria(f: Filters, start: date, end: date):
    where = [T.date.between(start, end)]
    if f.country:
        where.append(T.country == f.country)
    if f.product_id:
        where.append(I.product_id == f.product_id)
    return where


def order_query(f: Filters, start: date, end: date):
    dims = [T.id, T.date, T.hour, T.country, T.customer_id, T.kind]
    return (select(*dims, func.sum(I.quantity).label("units"), func.sum(I.amount).label("revenue"),
                   func.sum(I.quantity * Inventory.unit_cost).label("cost"))
            .select_from(T).join(I, I.transaction_id == T.id)
            .join(Inventory, Inventory.product_id == I.product_id)
            .where(*criteria(f, start, end)).group_by(*dims))


class Totals:
    def __init__(self):
        self.revenue = self.cost = self.reversed = 0.0
        self.orders = self.units = self.cancellations = self.returns = 0
        self.buyers = Counter()

    def add(self, row):
        if row.kind != "sale":
            self.cancellations += int(row.kind == "cancellation")
            self.returns += int(row.kind == "return")
            self.reversed += row.revenue
            return
        self.orders += 1
        self.units += row.units
        self.revenue += row.revenue
        self.cost += row.cost
        if row.customer_id:
            self.buyers[row.customer_id] += 1

    def metrics(self):
        n = self.orders + self.returns + self.cancellations
        return Metrics(
            revenue=round(self.revenue, 2), orders=self.orders, units=self.units,
            customers=len(self.buyers),
            aov=round(self.revenue / self.orders, 2) if self.orders else 0,
            returning_rate=sum(v > 1 for v in self.buyers.values()) / len(self.buyers)
            if self.buyers else None,
            return_rate=self.returns / n if n else None,
            cancellation_rate=self.cancellations / n if n else None,
            net=round(self.revenue - self.reversed, 2),
            estimated_profit=round(self.revenue - self.cost, 2),
            cancellations=self.cancellations, returns=self.returns,
        )


def bucket(day: date, interval: Interval):
    if interval == "monthly":
        return day.replace(day=1)
    if interval == "weekly":
        return day - timedelta(days=day.weekday())
    return day


def scope(db, f):
    ds = active(db)
    start, end = f.start or ds.start_date, f.end or ds.end_date
    if start > end or start < ds.start_date or end > ds.end_date:
        raise HTTPException(422, "Choose an ordered range inside the dataset.")
    return ds, start, end


@router.get("/sales")
def sales(f: Filters = Depends(), db: Session = Depends(get_db)) -> Sales:
    ds, start, end = scope(db, f)
    length = (end - start) + timedelta(days=1)
    prior = start - length
    current, previous = Totals(), Totals()
    trend, comparison = defaultdict(Totals), defaultdict(Totals)
    by_market = defaultdict(Totals)
    heat = [[0.0] * 24 for _ in range(7)]
    for row in db.execute(order_query(f, prior, end)):
        if row.date < start:
            previous.add(row)
            comparison[bucket(row.date + length, f.interval)].add(row)
            continue
        current.add(row)
        trend[bucket(row.date, f.interval)].add(row)
        if row.kind == "sale":
            by_market[row.country].add(row)
            heat[row.date.weekday()][row.hour] += row.revenue
    top = (select(Product.id, Product.name, func.sum(I.quantity).label("units"),
                  func.sum(I.amount).label("revenue")).select_from(I)
           .join(T, I.transaction_id == T.id).join(Product, Product.id == I.product_id)
           .where(T.kind == "sale", *criteria(f, start, end)).group_by(Product.id, Product.name)
           .order_by(func.sum(I.amount).desc(), Product.id).limit(25))
    products = [dict(id=r.id, name=r.name, units=r.units, revenue=round(r.revenue, 2))
                for r in db.execute(top)]
    dates = sorted({bucket(start + timedelta(days=i), f.interval) for i in range(length.days)})
    comparable = prior >= ds.start_date
    earlier = None
    if prior - length >= ds.start_date and previous.buyers:
        cohort = (select(T.customer_id).distinct()
                  .where(T.kind == "sale", T.customer_id.is_not(None), T.dataset_id == ds.id,
                         *criteria(f, prior - length, prior - timedelta(days=1))))
        if f.product_id:
            cohort = cohort.join(I, I.transaction_id == T.id)
        earlier = set(db.scalars(cohort))
    return Sales(insights=business_insights(current, previous, comparable, earlier),
                 start=start, end=end, prior_start=prior, prior_end=start - timedelta(days=1),
                 comparable=comparable, metrics=current.metrics(), previous=previous.metrics(),
                 growth=current.revenue / previous.revenue - 1 if comparable and previous.revenue else None,
                 trend=[dict(date=max(d, start), **trend[d].metrics().model_dump(),
                             previous=round(comparison[d].revenue, 2) if comparable else None)
                        for d in dates],
                 products=products,
                 countries=[dict(name=name, revenue=round(v.revenue, 2), orders=v.orders)
                            for name, v in sorted(by_market.items(), key=lambda p: -p[1].revenue)],
                 heatmap=[[round(x, 2) for x in row] for row in heat])


@router.get("/orders")
def orders(f: Filters = Depends(), q: str = Query("", max_length=120),
           page: int = Query(1, ge=1), size: int = Query(15, ge=1, le=100),
           db: Session = Depends(get_db)) -> dict:
    _, start, end = scope(db, f)
    query = order_query(f, start, end)
    if q:
        query = query.where(T.id.icontains(q, autoescape=True) |
                            T.customer_id.icontains(q, autoescape=True))
    rows = db.execute(query.order_by(T.date.desc(), T.hour.desc(), T.id)
                      .limit(size).offset((page-1)*size)).mappings()
    return {"items":[dict(r) for r in rows],
            "total":db.scalar(select(func.count()).select_from(query.subquery()))}


def sales_report(db: Session, f: Filters):
    _, start, end = scope(db, f)
    daily = defaultdict(Totals)
    for row in db.execute(order_query(f, start, end)):
        daily[row.date].add(row)
    if not daily:
        return []
    # Match the sales chart's calendar, including zero-activity days.
    dates = (start + timedelta(days=i) for i in range((end - start).days + 1))
    return [dict(date=d, **daily[d].metrics().model_dump()) for d in dates]
