"""Tests exercise the real estimators and SQLite-backed, authenticated endpoints."""
from datetime import date

import joblib
import numpy as np
import pandas as pd
import pytest
from sqlalchemy import func, select

from app import forecast
from app.demo import COLUMNS
from app.ingest import ingest
from app.inventory import abc_classes, recommendation, simulate
from app.ml_models import PredictionLog


def test_no_sales_days_credits_and_product_launch(db):
    frame = pd.DataFrame([
        ["1", "x", "Set", 3, "2024-02-27", 1, None, "UK"],
        ["2", "y", "Pen", 4, "2024-02-29", 1, None, "UK"],
        ["C3", "y", "Pen", -1, "2024-03-01", 1, None, "UK"],
        ["4", "x", "Set", -1, "2024-03-02", 1, None, "UK"],
    ], columns=COLUMNS)
    ds = ingest(db, frame, source="calendar check", kind="upload")
    assert forecast.daily_demand(db, forecast.ALL, ds).tolist() == [3, 0, 4, 0, 0]
    assert forecast.daily_demand(db, "y", ds).tolist() == [4, 0, 0]
    assert forecast.train(db, "y") is None
    assert forecast.forecast_payload(db, "y")["forecast"] == []
    assert not forecast.training_products


def test_recursive_baselines_and_zero_denominator():
    future = pd.date_range("2025-01-01", periods=4)
    assert forecast.predict_path(None, {}, [1, 2], future).tolist() == [2] * 4
    assert forecast.predict_path(None, {"period": 2}, [1, 2], future).tolist() == [1, 2] * 2
    avg = forecast.predict_path(None, {"window": 2}, [2, 4], future)
    assert avg.tolist() == [3, 3.5, 3.25, 3.375]
    assert forecast.metrics([0, 0], [1, 1]) == {"mae": 1, "rmse": 1, "wape": None}
    with pytest.raises(ValueError):
        forecast.experiment(pd.Series([1.0] * (forecast.MIN_DAYS - 1)))


def test_holdout_never_selects_the_model():
    idx = pd.date_range("2024-10-01", periods=77)
    series = pd.Series([2, 4, 9, 1, 80, 3, 8] * 11, index=idx)
    original = forecast.experiment(series)
    assert original["winner"]["model"] == "Seasonal naive"
    assert original["winner"]["mae"] == 0
    series.iloc[-7:] += 1000
    perturbed = forecast.experiment(series)
    # Every validation trial stays identical, though the holdout error changes.
    assert original["details"]["trials"] == perturbed["details"]["trials"]
    assert perturbed["winner"]["model"] == original["winner"]["model"]
    assert perturbed["winner"]["mae"] == 1000
    assert not np.allclose(original["history"], perturbed["history"])


def test_policy_and_receipt_timing():
    params = {"on_hand": 15, "lead_time": 2, "service_level": .95,
              "order_cost": 10, "holding_cost": 2}
    path = [10.0] * 90
    plan = recommendation(params, path, sigma=2)
    assert plan["safety_stock"] == 5 and plan["reorder_point"] == 25
    assert plan["eoq"] == 192 and plan["recommended"] == 192
    assert plan["coverage"] == 1.5 and plan["risk"] > 95
    result = simulate({**params, **plan}, path, date(2024, 12, 31))
    assert [p["units"] for p in result["simulation"][:3]] == [5, 0, 182]
    assert result["lost_without_order"] - result["lost_units"] == plan["recommended"]
    idle = recommendation(params, [0] * 90, sigma=0)
    assert idle["coverage"] is None and idle["risk"] == 0
    assert idle["status"] == "Overstock" and idle["recommended"] == 0
    assert abc_classes([("a", 80), ("b", 15), ("c", 5)]) == {"a": "A", "b": "B", "c": "C"}


def test_forecast_models_snapshots_and_logs(client, demo_db):
    assert client.get("/api/forecast").json()["run"] is None
    assert client.get("/api/forecast?horizon=12").status_code == 422
    with forecast.mutation_lock:
        assert client.post("/api/models/train").status_code == 409
    response = client.post("/api/models/train")
    assert response.status_code == 200, response.text
    run = response.json()
    artifact_path = forecast.MODEL_DIR / run["artifact"]
    assert artifact_path.is_file()
    # Load only the artifact just created in the temporary test directory.
    bundle = joblib.load(artifact_path)
    assert bundle["winner"]["model"] == run["model"]
    for horizon in (7, 30, 90):
        payload = client.get("/api/forecast", params={"horizon": horizon}).json()
        path = payload["forecast"]
        assert len(path) == horizon
        assert payload["run"]["id"] == run["id"]
        assert pd.Timestamp(path[0]["date"]) - pd.Timestamp(payload["end_date"]) == pd.Timedelta(days=1)
        assert all(0 <= p["lower"] <= p["units"] <= p["upper"] for p in path)
        assert payload["total"] == pytest.approx(sum(p["units"] for p in path))
        scores = payload["evaluations"]
        assert len(scores) == 5
        assert scores[0]["model"] == run["model"] and scores[0]["selected"]
    replay = forecast.predict_path(bundle["fitted"], bundle["winner"]["params"],
                                   bundle["history"], pd.to_datetime([p["date"] for p in path]))
    np.testing.assert_allclose(replay, [p["units"] for p in path], atol=.0001)
    assert demo_db.scalar(select(func.count()).select_from(PredictionLog)) == 3
    rerun = client.post("/api/models/train").json()
    assert rerun["id"] != run["id"]
    assert len(client.get("/api/models").json()["runs"]) == 2
    assert len(forecast.evaluation_report(demo_db)) == 5
    fresh = forecast.forecast_report(demo_db)
    assert len(fresh) == 90 and all(row["run_id"] == rerun["id"] for row in fresh)


def test_inventory_endpoints_and_trained_sku(client):
    rows = client.get("/api/inventory?page_size=2").json()
    assert rows["total"] > len(rows["items"]) == 2
    item = rows["items"][0]
    sku = item["product_id"]
    assert item["origin"] == "simulated" and "baseline" in item["model"]
    assertion = client.get("/api/inventory", params={"status": item["status"]})
    assert all(r["status"] == item["status"] for r in assertion.json()["items"])
    endpoint = "/api/inventory/simulate"
    assert client.post(endpoint, json={"product_id": sku, "holding_cost": 0}).status_code == 422
    result = client.post(endpoint, json={"product_id": sku, "on_hand": 0}).json()
    assert result["recommended"] >= result["eoq"] > 0
    assert result["lost_units"] < result["lost_without_order"]
    trained = client.post("/api/models/train", params={"product_id": sku}).json()
    after = client.get("/api/inventory", params={"q": sku}).json()["items"][0]
    assert after["model"] == trained["model"]
    assert after["on_hand"] == item["on_hand"]


def test_analyst_can_simulate_but_cannot_retrain(analyst_client):
    assert analyst_client.post("/api/models/train").status_code == 403
    row = analyst_client.get("/api/inventory").json()["items"][0]
    assert analyst_client.post("/api/inventory/simulate", json={"product_id": row["product_id"]}).is_success
