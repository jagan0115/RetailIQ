"""Leakage-resistant daily sales forecasting and versioned prediction snapshots."""

from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from scipy.stats import ks_2samp
from sklearn.ensemble import RandomForestRegressor
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from xgboost import XGBRegressor

from .config import MODEL_DIR
from .ml_models import DemandForecast, ForecastRun, ModelEvaluation
from .models import Dataset, Product, Transaction, TransactionItem

ALL = "__all__"
MIN_DAYS = 77
SEED = 42
MAX_HORIZON = 90
# Shared by API writers, including dataset replacement. Run a single API worker.
mutation_lock = Lock()
training_products: set[str] = set()

# Models within a family share the same validation origins.
CANDIDATES = {
    "Naive": [{}],
    "Seasonal naive": [{"period": 7}],
    "Moving average": [{"window": 7}, {"window": 28}],
    "Random Forest": [{"max_depth": d, "n_estimators": 40, "min_samples_leaf": 3}
                      for d in (4, 8)],
    "XGBoost": [{"max_depth": d, "n_estimators": 48, "learning_rate": 0.08}
                for d in (2, 4)],
}
FEATURES = (
    "lag_1", "lag_7", "lag_14", "lag_28", "mean_7", "mean_28",
    "std_28", "wow_delta", "elapsed_days", "weekday_sin", "weekday_cos",
    "year_sin", "year_cos",
)


def features(history, when):
    """Features for one target date. history ends BEFORE that day."""
    weekly_angle = 2 * np.pi * when.weekday() / 7
    annual_angle = 2 * np.pi * when.dayofyear / 365.25
    avg_week = np.mean(history[-7:])
    return [
        history[-1], history[-7], history[-14], history[-28],
        avg_week, np.mean(history[-28:]), np.std(history[-28:]),
        avg_week - np.mean(history[-14:-7]), len(history),
        np.sin(weekly_angle), np.cos(weekly_angle),
        np.sin(annual_angle), np.cos(annual_angle),
    ]


def fit_model(name, params, x, y):
    if name == "Random Forest":
        model = RandomForestRegressor(random_state=SEED, n_jobs=1, **params)
    elif name == "XGBoost":
        model = XGBRegressor(random_state=SEED, n_jobs=1, tree_method="hist", **params)
    else:
        return None  # Baselines use only the history buffer.
    return model.fit(x, y)


def training_matrix(y, index):
    return np.asarray([features(y[:i], index[i]) for i in range(28, len(y))], dtype=np.float32)


def predict_path(model, params, history, dates, feature_rows=None):
    """Recursive fixed-origin forecast. Never append actual future observations."""
    past = list(history)
    out = []
    for when in dates:
        if model is not None:
            row = np.asarray(features(past, when), dtype=np.float32)
            if feature_rows is not None:
                feature_rows.append(row)
            y = model.predict(row[None, :])[0]
        elif "window" in params:
            y = np.mean(past[-params["window"]:])
        else:
            y = past[-params.get("period", 1)]
        if not np.isfinite(y):
            raise ValueError("Non-finite forecast. Check the quantity range.")
        past.append(max(0.0, float(y)))
        out.append(past[-1])
    return np.asarray(out)


def metrics(actual, predicted):
    error = np.abs(np.asarray(actual) - np.asarray(predicted))
    scale = np.abs(actual).sum()
    return {
        "mae": float(error.mean()),
        "rmse": float(np.sqrt(np.mean(error ** 2))),
        "wape": float(100 * error.sum() / scale) if scale else None,
    }


def experiment(series: pd.Series):
    """Tune on two expanding windows, freeze selection, then audit on held-out days."""
    if len(series) < MIN_DAYS:
        raise ValueError(f"At least {MIN_DAYS} daily observations are required.")
    y = series.to_numpy(dtype=float)
    index = series.index
    # At least 56 days before first validation, two validation blocks and one test.
    block = min(28, 7 * ((len(y) - 56) // 21))
    test_start = len(y) - block
    origins = [test_start - 2 * block, test_start - block]
    # Each row uses only its past. The model fits prefixes, never future rows.
    x = training_matrix(y, index)

    def predict(name, params, split):
        model = fit_model(name, params, x[:split - 28], y[28:split])
        return predict_path(model, params, y[:split], index[split:split + block])

    scores, errors, trials = [], {}, []
    for name, grid in CANDIDATES.items():
        best = None
        for params in grid:
            predictions = np.concatenate([predict(name, params, split) for split in origins])
            truth = y[origins[0]:test_start]
            value = metrics(truth, predictions)["mae"]
            trial = {"model": name, "params": params, "validation_mae": value}
            trials.append(trial.copy())
            if best is None or value < best["validation_mae"]:
                errors[name] = np.abs(truth - predictions)
                best = trial
        scores.append(best)

    winner = min(scores, key=lambda r: r["validation_mae"])
    for row in scores:
        row["selected"] = row is winner
        row.update(metrics(y[test_start:], predict(row["model"], row["params"], test_start)))

    # Refit only after evaluation. Artifact also retains state for naive winners.
    model = fit_model(winner["model"], winner["params"], x, y[28:])
    future = pd.date_range(index[-1] + pd.Timedelta(days=1), periods=MAX_HORIZON)
    demand = predict_path(model, winner["params"], y, future)
    radius = float(np.quantile(errors[winner["model"]], 0.8, method="higher"))
    path = [
        {"date": day.date(), "units": round(q, 4), "lower": round(max(0, q - radius), 4),
         "upper": round(q + radius, 4)}
        for day, q in zip(future, demand.tolist())
    ]
    p = float(ks_2samp(y[-56:-28], y[-28:], method="asymp").pvalue)
    details = {
        "trials": trials, "seed": SEED, "features": list(FEATURES),
        "first_day": index[0].date().isoformat(), "last_day": index[-1].date().isoformat(),
        "validation_starts": [index[i].date().isoformat() for i in origins],
        "test_start": index[test_start].date().isoformat(), "interval_radius": radius,
        "sklearn": sklearn.__version__, "xgboost": xgboost.__version__,
    }
    return {
        "winner": winner, "scores": scores, "path": path, "p_value": p,
        "details": details, "fold_days": block, "fitted": model, "history": y,
    }


def active_dataset(db):
    return db.scalar(select(Dataset).order_by(Dataset.id.desc()).limit(1))


def daily_demand(db: Session, product_id: str, dataset: Dataset):
    stmt = (select(Transaction.date, func.sum(TransactionItem.quantity))
            .join(TransactionItem, TransactionItem.transaction_id == Transaction.id)
            .where(Transaction.kind == "sale", Transaction.dataset_id == dataset.id)
            .group_by(Transaction.date).order_by(Transaction.date))
    if product_id != ALL:
        stmt = stmt.where(TransactionItem.product_id == product_id)
    rows = db.execute(stmt).all()
    if not rows:
        return pd.Series(dtype=float)
    # Exclude pre-launch days for individual SKUs. Closed days count as zero.
    start = dataset.start_date if product_id == ALL else rows[0][0]
    index = pd.date_range(start, dataset.end_date)
    observed = pd.Series([float(q) for _, q in rows],
                         index=pd.to_datetime([d for d, _ in rows]))
    return observed.reindex(index, fill_value=0.0)


def train(db: Session, product_id: str) -> ForecastRun | None:
    """Stage one complete snapshot. The caller commits or rolls back the database."""
    training_products.add(product_id)
    try:
        ds = active_dataset(db)
        if ds is None:
            return None
        series = daily_demand(db, product_id, ds)
        if len(series) < MIN_DAYS:
            return None
        result = experiment(series)
        chosen = result["winner"]
        run_id = uuid4().hex
        run = ForecastRun(
            id=run_id, product_id=None if product_id == ALL else product_id, dataset_id=ds.id,
            trained_at=datetime.now(timezone.utc), artifact=f"{run_id}.joblib",
            model=chosen["model"], mae=chosen["mae"], rmse=chosen["rmse"],
            wape=chosen["wape"], fold_days=result["fold_days"],
            p_value=result["p_value"], drift=result["p_value"] < 0.05,
            details=result["details"],
        )
        db.add(run)
        db.flush()
        db.add_all(ModelEvaluation(run_id=run_id, **v) for v in result["scores"])
        db.add_all(DemandForecast(run_id=run_id, **v) for v in result["path"])
        db.flush()
        MODEL_DIR.mkdir(exist_ok=True, parents=True)
        # Never deserialize uploads. Only trusted deployment operators use these files.
        temp = MODEL_DIR / f".{run_id}.tmp"
        artifact = {k: result[k] for k in ("fitted", "winner", "history", "details")}
        try:
            joblib.dump(dict(artifact, product_id=product_id, dataset_id=ds.id), temp, compress=3)
            temp.replace(MODEL_DIR / run.artifact)
        finally:
            temp.unlink(missing_ok=True)
        return run
    finally:
        training_products.discard(product_id)


def run_dict(run: ForecastRun):
    timestamp = run.trained_at
    if timestamp.tzinfo is None:  # SQLite stores UTC without the offset.
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return {
        "id": run.id, "product_id": run.product_id or ALL, "model": run.model,
        "trained_at": timestamp.isoformat(), "mae": run.mae, "rmse": run.rmse,
        "wape": run.wape, "drift": run.drift, "p_value": run.p_value,
        "fold_days": run.fold_days, "artifact": run.artifact,
    }


def evaluation_dict(row):
    return dict(model=row.model, params=row.params, selected=row.selected,
                validation_mae=row.validation_mae, mae=row.mae, rmse=row.rmse, wape=row.wape)


def point_dict(row):
    return dict(date=row.date.isoformat(), units=row.units, lower=row.lower, upper=row.upper)


def forecast_payload(db: Session, product_id=ALL, horizon=30):
    ds = active_dataset(db)
    if ds is None:
        raise ValueError("Import a dataset first.")
    product = db.get(Product, product_id) if product_id != ALL else None
    if product_id != ALL and product is None:
        raise ValueError("Product not found.")
    history = daily_demand(db, product_id, ds)
    stmt = (select(ForecastRun)
            .where(ForecastRun.product_id == (product_id if product else None),
                   ForecastRun.dataset_id == ds.id)
            .order_by(ForecastRun.trained_at.desc(), ForecastRun.id.desc()).limit(10))
    runs = [run_dict(r) for r in db.scalars(stmt)]
    forecast, evaluations = [], []
    if runs:
        latest = runs[0]["id"]
        forecast = [point_dict(p) for p in db.scalars(
            select(DemandForecast).where(DemandForecast.run_id == latest)
            .order_by(DemandForecast.date).limit(horizon))]
        evaluations = [evaluation_dict(e) for e in db.scalars(
            select(ModelEvaluation).where(ModelEvaluation.run_id == latest)
            .order_by(ModelEvaluation.validation_mae, ModelEvaluation.id))]
    return {
        "product_id": product_id, "name": product.name if product else "All products",
        "start_date": history.index[0].date().isoformat() if len(history) else ds.start_date.isoformat(),
        "end_date": ds.end_date.isoformat(),
        "history": [{"date": d.date().isoformat(), "units": v} for d, v in history.items()],
        "forecast": forecast, "total": round(sum(q["units"] for q in forecast), 4),
        "training": product_id in training_products, "run": runs[0] if runs else None,
        "runs": runs, "evaluations": evaluations,
    }


def latest_rows(db, entity):
    """One SQL query per snapshot type even when many products are trained."""
    latest = select(
        ForecastRun.id,
        func.row_number().over(
            partition_by=ForecastRun.product_id,
            order_by=(ForecastRun.trained_at.desc(), ForecastRun.id.desc()),
        ).label("rank"),
    ).subquery()
    stmt = (select(ForecastRun, entity)
            .join(entity, entity.run_id == ForecastRun.id)
            .where(ForecastRun.id.in_(select(latest.c.id).where(latest.c.rank == 1)))
            .order_by(ForecastRun.id, entity.date if entity is DemandForecast else entity.id))
    return db.execute(stmt)


def forecast_report(db):
    return [
        {"product_id": run.product_id or ALL, "run_id": run.id, "model": run.model, **point_dict(p)}
        for run, p in latest_rows(db, DemandForecast)
    ]


def evaluation_report(db):
    return [
        {"product_id": run.product_id or ALL, "run_id": run.id,
         **evaluation_dict(row), "params": str(row.params),
         "test_start": run.details["test_start"], "test_end": run.details["last_day"],
         "drift": run.drift, "ks_p_value": run.p_value}
        for run, row in latest_rows(db, ModelEvaluation)
    ]
