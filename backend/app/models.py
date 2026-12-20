"""RetailIQ's core dimensions and facts. A single snapshot serves the analytics API."""
from datetime import date as DateValue, datetime, timezone

from sqlalchemy import (
    JSON, CheckConstraint, Date, DateTime, Float, ForeignKey, Index,
    MetaData, String,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(16))
    __table_args__ = (CheckConstraint("role IN ('admin','analyst')", name="ck_user_role"),)


class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(512))
    kind: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    row_count: Mapped[int]
    start_date: Mapped[DateValue] = mapped_column(Date)
    end_date: Mapped[DateValue] = mapped_column(Date)
    metadata_json: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        CheckConstraint("kind IN ('uci','upload','demo')", name="ck_source_kind"),
        CheckConstraint("end_date >= start_date AND row_count > 0", name="ck_dataset_extent"),
    )


class CalendarDay(Base):
    __tablename__ = "dates"
    day: Mapped[DateValue] = mapped_column(Date, primary_key=True)
    year: Mapped[int]
    month: Mapped[int]
    quarter: Mapped[int]
    week_start: Mapped[DateValue] = mapped_column(Date)
    month_start: Mapped[DateValue] = mapped_column(Date)
    weekday: Mapped[int]
    is_weekend: Mapped[bool]


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)


class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(80), index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    date: Mapped[DateValue] = mapped_column(ForeignKey("dates.day"))
    timestamp: Mapped[datetime] = mapped_column(DateTime)
    hour: Mapped[int]
    country: Mapped[str] = mapped_column(String(120))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    kind: Mapped[str] = mapped_column(String(16))
    __table_args__ = (
        CheckConstraint("kind IN ('sale','return','cancellation')", name="ck_tx_kind"),
        CheckConstraint("hour BETWEEN 0 AND 23", name="ck_tx_hour"),
        Index("ix_tx_day_kind", "date", "kind"),
        Index("ix_tx_country_day", "country", "date"),
        Index("ix_tx_customer_day", "customer_id", "date"),
        Index("ix_tx_kind_day", "kind", "date"),
    )


class TransactionItem(Base):
    __tablename__ = "transaction_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    quantity: Mapped[int]
    unit_price: Mapped[float] = mapped_column(Float)
    amount: Mapped[float] = mapped_column(Float)
    __table_args__ = (
        CheckConstraint("quantity > 0 AND unit_price > 0 AND amount > 0", name="ck_positive_line"),
    )


class Reversal(Base):
    """One reversal entry per credit line; no guessed match to an earlier order."""
    __tablename__ = "returns_cancellations"
    item_id: Mapped[int] = mapped_column(ForeignKey("transaction_items.id"), primary_key=True)
    reason: Mapped[str] = mapped_column(String(48))


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    origin: Mapped[str] = mapped_column(String(16), default="simulated")


class Warehouse(Base):
    __tablename__ = "warehouses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    origin: Mapped[str] = mapped_column(String(16), default="simulated")


class Inventory(Base):
    __tablename__ = "inventory"
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    origin: Mapped[str] = mapped_column(String(16), default="simulated")
    on_hand: Mapped[int]
    unit_cost: Mapped[float]
    lead_time: Mapped[int]
    holding_cost: Mapped[float]
    order_cost: Mapped[float]
    service_level: Mapped[float]
    __table_args__ = (
        CheckConstraint("on_hand >= 0 AND lead_time > 0", name="ck_stock_levels"),
        CheckConstraint("service_level > 0 AND service_level < 1", name="ck_stock_service"),
        CheckConstraint("unit_cost > 0 AND holding_cost > 0 AND order_cost > 0", name="ck_stock_cost"),
        CheckConstraint("origin = 'simulated'", name="ck_stock_origin"),
    )
