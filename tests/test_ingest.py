"""ETL, referential integrity and executable migration checks."""
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.demo import COLUMNS, generate_demo
from app.ingest import download_uci, ingest, read_upload
from app.models import (
    CalendarDay, Customer, Dataset, Inventory, Product, Reversal, Transaction,
    TransactionItem, User,
)


def fixture_frame():
    return pd.DataFrame([
        ["001", "010", "Mug", 2, "2025-01-31 05:15", 4.25, "0003", "UK"],
        ["001", "010", "Mug", 2, "2025-01-31 05:15", 4.25, "0003", "UK"],
        ["001", "012", "Cup", 1, "2025-01-31 05:16", 3.00, "0003", "UK"],
        ["001", "013", "Tray", -1, "2025-01-31 05:17", 2.00, "0003", "UK"],
        ["c002", "010", "Mug", -1, "2025-02-01", 4.25, "0003", "UK"],
        ["003", "015", "", 3, "2025-02-02", 1.25, None, None],
        ["004", "016", "Corrupt", 1.5, "2025-02-02", 1, None, "UK"],
        ["005", "016", "Corrupt", 1, "invalid", 1, None, "UK"],
        ["006", "016", "Corrupt", 1, "2025-02-02", -3, None, "UK"],
        ["007", "__all__", "Reserved", 1, "2025-02-02", 1, None, "UK"],
    ], columns=COLUMNS)


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_import_credits_and_provenance(tmp_path, db, extension):
    path = tmp_path / f"retail.{extension}"
    frame = fixture_frame().rename(columns={"InvoiceNo": "Invoice", "CustomerID": "Customer ID"})
    if extension == "csv":
        frame.to_csv(path, index=False)
    else:
        frame.to_excel(path, index=False, engine="openpyxl")
    result = ingest(db, read_upload(path), kind="upload", source=path.name)
    stats = result.metadata_json
    assert len(stats["file_sha256"]) == 64
    assert result.row_count == 5 and stats["invalid_rows"] == 4 and stats["duplicate_rows"] == 1
    assert [stats[k] for k in ("sales", "returns", "cancellations", "anonymous_rows")] == [3, 1, 1, 1]
    assert db.get(Product, "015").name == "015"
    assert db.get(Customer, "0003") is not None
    assert db.get(Transaction, "003").country == "Unknown"
    assert db.get(Transaction, "003").customer_id is None
    assert db.get(Transaction, "001").hour == 5
    assert db.get(Transaction, "001:RETURN").kind == "return"
    assert db.get(Transaction, "C002").kind == "cancellation"
    assert db.scalar(select(func.count()).select_from(Reversal)) == 2
    assert db.scalar(select(func.sum(TransactionItem.amount))) == pytest.approx(21.5)
    assert db.get(CalendarDay, date(2025, 2, 1)).week_start == date(2025, 1, 27)
    assert {r.origin for r in db.scalars(select(Inventory))} == {"simulated"}


def test_invalid_data_cannot_replace_valid_snapshot(db):
    original = ingest(db, fixture_frame(), kind="upload", source="original")
    db.add(User(email="viewer@example.org", role="analyst", password_hash="unused"))
    db.commit()
    broken = fixture_frame()
    broken.loc[2, "Country"] = "Ireland"
    with pytest.raises(ValueError, match="conflicting"):
        ingest(db, broken, kind="upload", source="bad")
    ingest(db, generate_demo(days=3), kind="demo", source="sample")
    db.rollback()
    assert db.scalar(select(Dataset.id)) == original.id
    assert db.scalar(select(func.count()).select_from(TransactionItem)) == 5
    ingest(db, generate_demo(days=2), kind="demo", source="sample")
    db.commit()
    assert db.scalar(select(func.count()).select_from(Dataset)) == 2
    assert db.get(Product, "010") is None
    assert db.scalar(select(User.role)) == "analyst"
    with pytest.raises(IntegrityError):
        db.execute(text("UPDATE transaction_items SET quantity=0 WHERE id=1"))
    db.rollback()
    with pytest.raises(IntegrityError):
        db.execute(text("UPDATE transaction_items SET product_id='missing' WHERE id=1"))


def test_invalid_files_and_schema(tmp_path):
    for suffix, data in [
        (".exe", "not a workbook"), (".xlsx", "not a workbook"),
        (".csv", "InvoiceNo,Quantity\n1,2"),
        (".csv", "InvoiceNo,Invoice,StockCode\n1,2,3"),
        (".csv", ",".join(COLUMNS) + "\n1,2"),
    ]:
        path = tmp_path / ("sample" + suffix)
        path.write_text(data, encoding="utf-8")
        with pytest.raises(ValueError):
            read_upload(path)


def test_uci_download_refuses_unexpected_payload(tmp_path, monkeypatch):
    payload = BytesIO()
    with ZipFile(payload, "w") as archive:
        archive.writestr("Online Retail.xlsx", b"unexpected release")
        archive.writestr("../other.txt", b"never extract")
    monkeypatch.setattr("app.ingest.urlopen", lambda url, timeout: BytesIO(payload.getvalue()))
    with pytest.raises(ValueError, match="changed"):
        download_uci(tmp_path / "cache")
    assert not list((tmp_path / "cache").iterdir())
    assert not (tmp_path / "other.txt").exists()


def test_demo_repeats():
    pd.testing.assert_frame_equal(generate_demo(days=3), generate_demo(days=3))


def test_alembic_upgrade_views_and_downgrade(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setattr(config, "DATABASE_URL", url)
    settings = Config(str(Path(__file__).parents[1] / "backend" / "alembic.ini"))
    command.upgrade(settings, "head")
    engine = create_engine(url)
    with Session(engine) as session:
        ingest(session, fixture_frame(), kind="upload", source="migration-test")
        session.commit()
        daily = session.execute(text("SELECT * FROM v_daily_sales ORDER BY date")).mappings().all()
        assert [row["orders"] for row in daily] == [1, 0, 1]
        assert [row["revenue"] for row in daily] == [11.5, 0, 3.75]
        assert [row["net_revenue"] for row in daily] == [9.5, -4.25, 3.75]
        assert session.scalar(text("SELECT SUM(units) FROM v_product_performance")) == 6
        cohorts = session.execute(text(
            "SELECT age_months, active_customers FROM v_monthly_cohorts ORDER BY age_months"
        )).all()
        assert cohorts == [(0, 1), (1, 0)]
    command.downgrade(settings, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    assert inspect(engine).get_view_names() == []
    engine.dispose()
