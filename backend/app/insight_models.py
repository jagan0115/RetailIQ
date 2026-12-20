"""Derived tables, rebuilt with each successful dataset import."""
from datetime import date, datetime

from sqlalchemy import (
    JSON, CheckConstraint, Date, DateTime, Float, ForeignKey, Index,
    Integer, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class CustomerSegment(Base):
    __tablename__ = "customer_segments"
    __table_args__ = (
        CheckConstraint("recency >= 0 AND frequency >= 1 AND monetary >= 0"),
        Index("ix_segment_spend", "segment", "monetary"),
    )
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), primary_key=True)
    segment: Mapped[str] = mapped_column(String(64))
    cluster: Mapped[int] = mapped_column(Integer)
    recency: Mapped[int] = mapped_column(Integer)
    frequency: Mapped[int] = mapped_column(Integer)
    monetary: Mapped[float] = mapped_column(Float)


class BasketRule(Base):
    """One row per direction. A→B and B→A generally differ in confidence."""

    __tablename__ = "basket_rules"
    __table_args__ = (
        CheckConstraint("antecedent_id <> consequent_id AND pair_count >= 2"),
        CheckConstraint("support > 0 AND support <= 1 AND confidence > 0 AND confidence <= 1"),
        Index("ix_rule_lift_count", "lift", "pair_count"),
    )
    antecedent_id: Mapped[str] = mapped_column(ForeignKey("products.id"), primary_key=True)
    consequent_id: Mapped[str] = mapped_column(ForeignKey("products.id"), primary_key=True)
    pair_count: Mapped[int] = mapped_column(Integer)
    support: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    lift: Mapped[float] = mapped_column(Float)


class Anomaly(Base):
    __tablename__ = "anomalies"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 1"),
        CheckConstraint("severity IN ('low', 'medium', 'high')"),
        Index("ix_anomaly_kind_severity", "kind", "severity"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    score: Mapped[float] = mapped_column(Float)
    severity: Mapped[str] = mapped_column(String(10))


class Alert(Base):
    __tablename__ = "alerts"
    # An ack from a browser viewing an old import must never apply to a reused ID.
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    anomaly_id: Mapped[int] = mapped_column(ForeignKey("anomalies.id"), unique=True)
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class InsightSnapshot(Base):
    """Only small summaries here. Detail stays in the relational tables."""

    __tablename__ = "insight_snapshots"
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), primary_key=True)
    customers: Mapped[dict] = mapped_column(JSON)
    basket: Mapped[dict] = mapped_column(JSON)
