"""Read-only explanations tied to a particular saved forecast version."""
from datetime import date
from functools import lru_cache
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel
from sqlalchemy import select

from . import forecast as fc
from .ml_models import DemandForecast, ForecastRun, ModelEvaluation
from .tree_shap import tree_shap


LABELS = (
    "Yesterday", "7 days ago", "14 days ago", "28 days ago", "7-day average",
    "28-day average", "28-day variability", "Weekly change", "Days since start",
    "Weekday · sine", "Weekday · cosine", "Time of year · sine", "Time of year · cosine",
)


class Driver(BaseModel):
    feature: str
    label: str
    inputs: list[float]
    effects: list[float]
    mean_absolute: float


class Explanation(BaseModel):
    run_id: str
    model: str
    method: Literal["SHAP", "Rule"]
    rule: str | None
    dates: list[date]
    predictions: list[float]
    base: float | None
    adjustments: list[float]
    drivers: list[Driver]


@lru_cache(maxsize=12)
def replay(run_id, model_name, parameters, start, history):
    """Refit a frozen configuration, never deserialize pickle data on an API request.

    The run ID keeps the bounded in-memory cache separate across retraining.
    The caller checks every replayed value against the registered forecast.
    """
    params = dict(parameters)
    y = np.asarray(history, dtype=float)
    index = pd.date_range(start, periods=len(y) + fc.MAX_HORIZON)
    model = fc.fit_model(model_name, params, fc.training_matrix(y, index[:len(y)]), y[28:])
    rows = []
    path = fc.predict_path(model, params, y, index[len(y):], feature_rows=rows)
    if model is None:
        return path, None, None, None, None
    inputs = np.array(rows)
    base, effects = tree_shap(model, inputs)
    raw = model.predict(inputs)
    if not np.allclose(base + effects.sum(axis=1), raw, rtol=2e-5, atol=.0001):
        raise ValueError("SHAP contributions failed the prediction check.")
    return path, base, effects, inputs, np.maximum(0, -raw)


def explain(db, run_id, horizon):
    dataset = fc.active_dataset(db)
    run = db.get(ForecastRun, run_id)
    if not dataset or not run or dataset.id != run.dataset_id:
        return None
    chosen = db.scalar(select(ModelEvaluation).where(
        ModelEvaluation.run_id == run_id, ModelEvaluation.selected.is_(True)))
    points = list(db.scalars(select(DemandForecast).where(
        DemandForecast.run_id == run_id).order_by(DemandForecast.date)))
    if (not chosen or run.model != chosen.model or
            chosen.params not in fc.CANDIDATES.get(run.model, []) or
            run.details.get("features") != list(fc.FEATURES) or
            run.details.get("seed") != fc.SEED or len(points) != fc.MAX_HORIZON):
        raise ValueError("Incompatible forecast version. Ask an admin to retrain this series.")
    series = fc.daily_demand(db, run.product_id or fc.ALL, dataset)
    if len(series) < fc.MIN_DAYS or series.index[0].date().isoformat() != run.details["first_day"]:
        raise ValueError("The history for this version is unavailable.")
    dates = pd.date_range(series.index[-1], periods=len(points)+1)[1:]
    path, base, effects, inputs, clipped = replay(
        run.id, run.model, tuple(sorted(chosen.params.items())), series.index[0], tuple(series))
    if any(day.date() != p.date or abs(float(q) - p.units) > .000051
           for p, q, day in zip(points, path, dates)):
        raise ValueError("The saved predictions could not be reproduced. Retrain before explaining.")
    drivers = []
    rule = None
    if effects is not None:
        for j, (key, label) in enumerate(zip(fc.FEATURES, LABELS)):
            values = effects[:horizon, j]
            drivers.append(Driver(feature=key, label=label, inputs=inputs[:horizon, j].tolist(),
                                  effects=values.tolist(), mean_absolute=float(np.abs(values).mean())))
        drivers.sort(key=lambda d: -d.mean_absolute)
    else:
        if "window" in chosen.params:
            rule = f"Average the previous {chosen.params['window']} days for each new day."
        elif "period" in chosen.params:
            rule = f"Repeat the value from {chosen.params['period']} days earlier."
        else:
            rule = "Repeat the last observed daily unit count on every future day."
    return Explanation(run_id=run.id, model=run.model, method="SHAP" if drivers else "Rule",
                       rule=rule, dates=[p.date for p in points[:horizon]],
                       predictions=[p.units for p in points[:horizon]], base=base,
                       adjustments=clipped[:horizon].tolist() if clipped is not None else [],
                       drivers=drivers)
