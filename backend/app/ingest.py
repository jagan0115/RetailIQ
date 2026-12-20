"""Validated UCI-compatible imports. The caller owns the enclosing transaction."""
import csv
import hashlib
import os
import re
import tempfile
from datetime import timedelta
from pathlib import Path
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from .demo import COLUMNS
from .models import (
    Base, CalendarDay, Customer, Dataset, Inventory, Product, Reversal, Supplier,
    Transaction, TransactionItem, User, Warehouse,
)
# Register the downstream foreign keys before replacing the active snapshot.
from . import insight_models, ml_models  # noqa: F401

UCI_URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
UCI_FILE = "Online Retail.xlsx"
UCI_SHA256 = "43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d"
MAX_BYTES = 80 * 1024**2
MAX_ROWS = 600_000
MAX_COLUMNS = 32
NON_GOODS = {"POST", "DOT", "M", "C2", "D", "S", "BANK CHARGES", "AMAZONFEE", "CRUK", "PADS", "B"}


def download_uci(directory: Path) -> Path:
    """Only retrieve the official release. Never extract arbitrary member paths."""
    directory.mkdir(exist_ok=True, parents=True)
    destination = directory / UCI_FILE
    if destination.is_file() and _digest(destination) == UCI_SHA256:
        return destination
    try:
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            archive_path = Path(tmp) / "online-retail.zip"
            with urlopen(UCI_URL, timeout=60) as response, archive_path.open("wb") as target:
                while chunk := response.read(1024**2):
                    if target.tell() + len(chunk) > MAX_BYTES:
                        raise ValueError("UCI archive exceeds the download limit")
                    target.write(chunk)
            temporary = Path(tmp) / UCI_FILE
            with ZipFile(archive_path) as archive:
                if archive.getinfo(UCI_FILE).file_size > MAX_BYTES:
                    raise ValueError("UCI workbook exceeds the size limit")
                temporary.write_bytes(archive.read(UCI_FILE))
            if _digest(temporary) != UCI_SHA256:
                raise ValueError("UCI workbook changed. Inspect the new release before updating the checksum.")
            os.replace(temporary, destination)
    except (OSError, BadZipFile, KeyError) as exc:
        raise ValueError("UCI download failed. Check connectivity, upload the workbook or use the demo.") from exc
    return destination


def _digest(path):
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _column_map(columns):
    names = {c.lower(): c for c in COLUMNS}
    names.update({"invoice": "InvoiceNo", "price": "UnitPrice"})
    found = {}
    for column in columns:
        key = re.sub(r"[\s_-]+", "", str(column)).lower()
        if key in names:
            if names[key] in found.values():
                raise ValueError(f"Repeated column: {names[key]}")
            found[column] = names[key]
    missing = set(COLUMNS).difference(found.values())
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    return found


def _read_rows(rows):
    header = next(rows, ())
    if not header or len(header) > MAX_COLUMNS:
        raise ValueError("Provide a header row and at most 32 columns")
    mapping = _column_map(header)
    indices = [i for i, name in enumerate(header) if name in mapping]

    def records():
        for number, row in enumerate(rows, 1):
            if number > MAX_ROWS or len(row) > MAX_COLUMNS:
                raise ValueError("Upload limit: 600,000 lines and 32 columns")
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"Unexpected field count on row {number + 1}")
            yield tuple(row[i] for i in indices)
    return pd.DataFrame.from_records(records(), columns=list(mapping.values()))


def _read_xlsx(path, digest):
    # The known release is large. Use the accelerated reader only for those bytes.
    if digest == UCI_SHA256:
        return pd.read_excel(path, engine="calamine", keep_default_na=False)
    with ZipFile(path) as archive:
        files = archive.infolist()
        if len(files) > 256 or sum(e.file_size for e in files) > 256 * 1024**2:
            raise ValueError("Workbook exceeds the decompression limit")
        if any(e.flag_bits & 1 or e.filename.lower().endswith(".bin") for e in files):
            raise ValueError("Encrypted and macro-enabled workbooks are not supported")
    # Stream the first worksheet; no formula execution, link fetching or ZIP extraction.
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = book.worksheets[0]
        if (sheet.max_column or 0) > MAX_COLUMNS or (sheet.max_row or 0) > MAX_ROWS + 1:
            raise ValueError("Upload limit: 600,000 lines and 32 columns")
        return _read_rows(sheet.iter_rows(values_only=True))
    finally:
        book.close()


def read_upload(path: Path) -> pd.DataFrame:
    """Read a server-controlled staging file and check its schema and size."""
    if path.suffix.lower() not in {".csv", ".xlsx"}:
        raise ValueError("Supported files: .csv and .xlsx")
    if not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError("Upload a nonempty file up to 80 MiB")
    digest = _digest(path)
    try:
        if path.suffix.lower() == ".xlsx":
            frame = _read_xlsx(path, digest)
        else:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                frame = _read_rows(csv.reader(stream, strict=True))
    except UnicodeDecodeError as exc:
        raise ValueError("Save CSV files as UTF-8 before uploading") from exc
    except ValueError:
        raise
    except Exception as exc:
        # Parsers raise different exceptions for corrupt files. Hide server paths.
        raise ValueError("Unreadable file. Submit a valid CSV or XLSX workbook.") from exc
    frame.attrs["file_sha256"] = digest
    return frame


def _normalise(frame: pd.DataFrame, uci: bool):
    if frame.empty or len(frame) > MAX_ROWS:
        raise ValueError("Expected between 1 and 600,000 rows")
    mapping = _column_map(frame.columns)
    df = frame[list(mapping)].rename(columns=mapping)
    for col in ["InvoiceNo", "StockCode", "Description", "CustomerID", "Country"]:
        series = df[col].astype("string").str.strip()
        if col in {"InvoiceNo", "StockCode", "CustomerID"}:
            # Excel often exports identifiers as e.g. 17850.0.
            series = series.str.replace(r"^(\d+)\.0+$", r"\1", regex=True)
        df[col] = series.replace("", pd.NA)
    df["InvoiceNo"] = df.InvoiceNo.str.upper()
    df["Country"] = df.Country.fillna("Unknown")
    df["Description"] = df.Description.fillna(df.StockCode)
    dates = pd.to_datetime(df.InvoiceDate, format="mixed", errors="coerce", utc=True)
    df["InvoiceDate"] = dates.dt.tz_localize(None).dt.floor("s")
    q = pd.to_numeric(df.Quantity, errors="coerce")
    p = pd.to_numeric(df.UnitPrice, errors="coerce").round(4)
    valid = (
        df.InvoiceNo.str.len().between(1, 80)
        & df.StockCode.str.len().between(1, 64)
        & df.StockCode.ne("__all__")
        & df.CustomerID.fillna("").str.len().le(64)
        & df.Description.str.len().le(255)
        & df.Country.str.len().le(120)
        & df.InvoiceDate.dt.year.between(1990, 2100)
        & q.abs().between(1, 1_000_000) & (q == q.round())
        & p.between(0.0001, 1_000_000)
    )
    for col in ["InvoiceNo", "StockCode", "Description", "CustomerID", "Country"]:
        valid &= ~df[col].str.contains(r"[\x00-\x1f]", na=False)
    valid = valid.fillna(False)
    excluded = 0
    if uci:
        code = df.StockCode.str.upper()
        fee = code.isin(NON_GOODS) | code.str.startswith("GIFT_0001_")
        excluded = int((valid & fee).sum())
        valid &= ~fee
    df["Quantity"], df["UnitPrice"] = q, p
    lines = df.loc[valid].drop_duplicates().reset_index(drop=True)
    lines["kind"] = np.where(
        lines.InvoiceNo.str.startswith("C"), "cancellation",
        np.where(lines.Quantity.lt(0), "return", "sale"),
    )
    if not lines.kind.eq("sale").any():
        raise ValueError("No valid sales. Check dates, product codes, quantities and prices.")
    lines["Quantity"] = lines.Quantity.abs().astype(int)
    lines["amount"] = (lines.Quantity * lines.UnitPrice).round(4)
    metadata = {
        "raw_rows": len(frame), "invalid_rows": len(frame) - int(valid.sum()) - excluded,
        "duplicate_rows": int(valid.sum()) - len(lines), "non_merchandise_rows": excluded,
        "anonymous_rows": int(lines.CustomerID.isna().sum()),
        "sales": int(lines.kind.eq("sale").sum()),
        "returns": int(lines.kind.eq("return").sum()),
        "cancellations": int(lines.kind.eq("cancellation").sum()),
        "file_sha256": frame.attrs.get("file_sha256"),
        "currency": "GBP", "supply_chain": "simulated", "pipeline_version": 1,
    }
    return lines, metadata


def _dates(first, last):
    for day in pd.date_range(first, last).date:
        yield {
            "day": day, "year": day.year, "month": day.month, "quarter": (day.month - 1) // 3 + 1,
            "week_start": day - timedelta(days=day.weekday()), "month_start": day.replace(day=1),
            "weekday": day.weekday(), "is_weekend": day.weekday() >= 5,
        }


def _supply(db, lines, dataset):
    """Illustrative stock and procurement costs, separate from observed sales."""
    rng = np.random.default_rng(2025)
    db.execute(Supplier.__table__.insert(), [{"name": f"Demo supplier {i}"} for i in range(1, 6)])
    db.execute(Warehouse.__table__.insert(), [{"name": f"Demo depot {i}"} for i in range(1, 4)])
    suppliers = db.scalars(select(Supplier.id).order_by(Supplier.id)).all()
    warehouses = db.scalars(select(Warehouse.id).order_by(Warehouse.id)).all()
    days = min(60, (dataset.end_date - dataset.start_date).days + 1)
    since = pd.Timestamp(dataset.end_date - timedelta(days=days - 1))
    recent = lines[lines.kind.eq("sale") & lines.InvoiceDate.ge(since)]
    velocity = recent.groupby("StockCode").Quantity.sum() / days
    inventory = []
    for index, (sku, price) in enumerate(lines.groupby("StockCode").UnitPrice.median().items()):
        cost = max(0.01, round(float(price * rng.uniform(0.45, 0.78)), 2))
        coverage = int(rng.choice([0, 4, 7, 11, 18, 25, 37, 60, 120]))
        inventory.append({
            "product_id": sku, "supplier_id": suppliers[index % len(suppliers)],
            "warehouse_id": warehouses[index % len(warehouses)],
            "on_hand": int(round(coverage * velocity.get(sku, 0))),
            "unit_cost": cost, "lead_time": int(rng.integers(4, 19)),
            "holding_cost": max(0.01, round(cost * 0.22, 2)),
            "order_cost": float(rng.integers(15, 76)), "service_level": 0.95,
            "origin": "simulated",
        })
    db.execute(Inventory.__table__.insert(), inventory)


def ingest(db: Session, frame: pd.DataFrame, *, source: str, kind: str) -> Dataset:
    """Replace analytical data atomically. Keep users and historical import metadata."""
    if kind not in {"uci", "upload", "demo"} or not source.strip() or len(source) > 512:
        raise ValueError("Invalid data source")
    lines, stats = _normalise(frame, kind == "uci" or frame.attrs.get("file_sha256") == UCI_SHA256)
    # A single invoice can contain both sale and return lines. Keep each sign
    # separate, while preserving the source invoice number and earliest timestamp.
    groups = lines.groupby(["InvoiceNo", "kind"], sort=False)
    if groups.CustomerID.nunique(dropna=False).max() > 1 or groups.Country.nunique().max() > 1:
        raise ValueError("One invoice has conflicting customer or country values")
    headers = groups.agg(timestamp=("InvoiceDate", "min"), country=("Country", "first"),
                         customer_id=("CustomerID", "first")).reset_index()
    headers["id"] = headers.InvoiceNo
    mixed = headers.InvoiceNo.duplicated(keep=False) & headers.kind.ne("sale")
    headers.loc[mixed, "id"] = headers.loc[mixed, "InvoiceNo"] + ":RETURN"
    if not headers.id.is_unique:
        raise ValueError("Ambiguous invoice identifiers")
    lines["transaction_id"] = headers.id.to_numpy()[groups.ngroup().to_numpy()]
    dataset = Dataset(
        source=source, kind=kind, row_count=len(lines), metadata_json=stats,
        start_date=headers.timestamp.min().date(), end_date=headers.timestamp.max().date(),
    )
    db.add(dataset)
    db.flush()
    for table in reversed(Base.metadata.sorted_tables):
        if table not in (Dataset.__table__, User.__table__):
            db.execute(table.delete())

    db.execute(CalendarDay.__table__.insert(), list(_dates(dataset.start_date, dataset.end_date)))
    customers = [{"id": c} for c in lines.CustomerID.dropna().unique()]
    if customers:
        db.execute(Customer.__table__.insert(), customers)
    latest = lines.sort_values("InvoiceDate", kind="stable").drop_duplicates("StockCode", keep="last")
    products = latest[["StockCode", "Description"]].set_axis(["id", "name"], axis=1)
    db.execute(Product.__table__.insert(), products.to_dict("records"))
    _supply(db, lines, dataset)

    headers["date"] = headers.timestamp.dt.date
    headers["hour"] = headers.timestamp.dt.hour
    headers["dataset_id"] = dataset.id
    headers.rename(columns={"InvoiceNo": "invoice_no"}, inplace=True)
    db.execute(Transaction.__table__.insert(), headers.to_dict("records"))
    items = lines[["transaction_id", "StockCode", "Quantity", "UnitPrice", "amount"]].set_axis(
        ["transaction_id", "product_id", "quantity", "unit_price", "amount"], axis=1
    )
    # Core executemany keeps hundreds of thousands of ORM objects out of memory.
    for start in range(0, len(items), 10_000):
        db.execute(TransactionItem.__table__.insert(), items.iloc[start:start + 10_000].to_dict("records"))
    credits = select(
        TransactionItem.id,
        case((Transaction.kind == "cancellation", "C-prefixed invoice"), else_="Negative quantity"),
    ).join(Transaction).where(Transaction.kind != "sale")
    db.execute(Reversal.__table__.insert().from_select(["item_id", "reason"], credits))
    db.flush()
    return dataset
