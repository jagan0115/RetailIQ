"""Replace the active snapshot atomically, including derived data."""
import logging
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import admin_user, current_user
from .config import RAW_DIR
from .db import get_db
from .demo import generate_demo
from .forecast import MIN_DAYS, mutation_lock, train
from .ingest import download_uci, ingest, read_upload
from .intelligence import refresh_insights
from .models import Dataset, Transaction as T, TransactionItem as I
from .sales import DatasetInfo

log = logging.getLogger(__name__)
router = APIRouter(prefix="/datasets", tags=["Imports"])
MAX_UPLOAD = 80 * 1024 * 1024


@router.get("", dependencies=[Depends(current_user)])
def history(db: Session = Depends(get_db)) -> list[DatasetInfo]:
    return [DatasetInfo.model_validate(row) for row in
            db.scalars(select(Dataset).order_by(Dataset.id.desc()).limit(30))]


def load(db, kind, file: Path | None = None, name=None):
    if kind == "upload":
        frame = read_upload(file)
    elif kind == "demo":
        frame, name = generate_demo(), "Simulated store · seed 73"
    else:
        path = download_uci(RAW_DIR)
        frame, name = read_upload(path), "UCI Online Retail · Chen (2015)"
    log.info("Cleaning %s rows from %s", len(frame), kind)
    dataset = ingest(db, frame, source=name, kind=kind)
    del frame
    log.info("Refreshing segments, association rules and alerts")
    refresh_insights(db)
    leaders = db.scalars(
        select(I.product_id).join(T, I.transaction_id == T.id).where(T.kind == "sale")
        .group_by(I.product_id)
        .having(func.min(T.date) <= dataset.end_date - timedelta(days=MIN_DAYS-1))
        .order_by(func.sum(I.amount).desc(), I.product_id).limit(3)
    ).all()
    for product in ["__all__", *leaders]:
        log.info("Fitting %s", product)
        train(db, product)
    db.flush()
    return dataset


def replace(db, *args, **kwargs):
    if not mutation_lock.acquire(blocking=False):
        raise HTTPException(409, "Another training or import is running.")
    try:
        result = load(db, *args, **kwargs)
        info = DatasetInfo.model_validate(result)
        db.commit()
        return info
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)[:320]) from exc
    except OSError as exc:
        db.rollback()
        log.exception("Import source unavailable")
        raise HTTPException(502, "Source unavailable. Try a CSV, XLSX or offline demo.") from exc
    finally:
        mutation_lock.release()


@router.post("/upload", dependencies=[Depends(admin_user)])
def upload(file: UploadFile, db: Session = Depends(get_db)) -> DatasetInfo:
    name = Path(file.filename or "").name[:180]
    suffix = Path(name).suffix.lower()
    if suffix not in (".csv", ".xlsx"):
        raise HTTPException(415, "Upload CSV or XLSX only.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / ("import" + suffix)
        with path.open("wb") as dest:
            while chunk := file.file.read(1024 * 1024):
                if dest.tell() + len(chunk) > MAX_UPLOAD:
                    raise HTTPException(413, "Maximum upload size is 80 MiB.")
                dest.write(chunk)
        return replace(db, "upload", path, name)


@router.post("/{source}", dependencies=[Depends(admin_user)])
def import_source(source: Literal["demo","uci"], db: Session = Depends(get_db)) -> DatasetInfo:
    return replace(db, source)
