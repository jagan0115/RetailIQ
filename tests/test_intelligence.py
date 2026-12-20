"""Behavioral checks for actual analytics. No external services are required."""
from datetime import date

import pandas as pd
import pytest
from sqlalchemy import func, select

from app.assistant import answer_question
from app.forecast import train
from app.ingest import ingest
from app.insight_models import Alert, Anomaly, BasketRule, CustomerSegment, InsightSnapshot
from app.intelligence import apriori_pairs, customer_profiles, refresh_insights
from app.models import Transaction


def test_rfm_counts_invoices_and_distinguishes_missing_cohorts():
    sales = pd.DataFrame({
        "id": ["a", "b", "c", "d", "e", "f"],
        "date": pd.to_datetime(["2025-01-01", "2025-01-04", "2025-01-19",
                                "2025-02-14", "2025-03-23", "2025-03-29"]),
        "customer_id": ["1", "2", "2", "3", "1", None],
        "amount": [8, 10.25, 4.25, 3, 4, 500],
    })
    profiles, summary = customer_profiles(sales, date(2025, 3, 31))
    one = profiles.set_index("customer_id").loc["1"]
    assert (one.recency, one.frequency, one.monetary) == (8, 2, 12)
    assert summary["total"] == 3
    assert summary["repeat_rate"] == pytest.approx(2/3, abs=.0001)
    assert summary["cohorts"][0]["rates"][:4] == [1, 0, .5, None]
    assert summary["cohorts"][1]["rates"][:3] == [1, 0, None]
    assert summary["silhouette"] is None


def test_pair_confidence_is_directional_and_deduplicates_items():
    # Four invoices. A occurs three times, B twice, A+B twice.
    lines = pd.DataFrame(
        [("1", "a"), ("1", "a"), ("1", "b"), ("2", "a"), ("2", "b"),
         ("3", "a"), ("4", "c")], columns=["transaction_id", "product_id"],
    )
    pairs, summary = apriori_pairs(lines)
    assert summary["orders"] == 4
    assert list(pairs.pair_count) == [2, 2]
    assert list(pairs.support) == [.5, .5]
    assert list(pairs.confidence) == pytest.approx([2/3, 1])
    assert list(pairs.lift) == pytest.approx([4/3, 4/3])


def test_minimal_anonymous_import(db, demo_frame):
    frame = demo_frame.iloc[:1].copy()
    frame["CustomerID"] = None
    ds = ingest(db, frame, source="one anonymous line", kind="upload")
    refresh_insights(db)
    snapshot = db.get(InsightSnapshot, ds.id)
    assert snapshot.customers["total"] == 0
    assert snapshot.basket["orders"] == 1
    assert db.scalar(select(func.count()).select_from(BasketRule)) == 0
    assert not answer_question(db, "Which products were bought together?")["rows"]


def test_fitted_insights_and_alert_workflow(analyst_client, demo_db):
    refresh_insights(demo_db)
    demo_db.commit()
    http = analyst_client
    c = http.get("/api/customers?size=3").json()
    assert c["total"] == demo_db.scalar(
        select(func.count(func.distinct(Transaction.customer_id))).where(Transaction.kind == "sale")
    )
    assert c["total"] == sum(s["count"] for s in c["segments"])
    assert len(c["items"]) == 3 and c["k"] > 1
    assert -1 <= c["silhouette"] <= 1
    assert c["elbow"][c["k"]-1]["silhouette"] == c["silhouette"]
    first = c["items"][0]
    matches = http.get("/api/customers", params={"segment": first["segment"], "q": first["customer_id"]})
    assert matches.json()["items"] == [first]
    assert http.get("/api/customers?q=%25").json()["matched"] == 0

    b = http.get("/api/basket?min_lift=1.01").json()
    assert b["orders"] == demo_db.scalar(
        select(func.count()).select_from(Transaction).where(Transaction.kind == "sale")
    )
    assert b["items"] and all(row["lift"] >= 1.01 for row in b["items"])
    assert http.get("/api/basket?min_support=-1").status_code == 422
    anomalies = http.get("/api/alerts?status=open").json()
    assert {"Cancellations", "Sales spike", "Inventory"} <= set(anomalies["kinds"])
    assert {"Order quantity", "Order value"} & set(anomalies["kinds"])
    assert all(0 <= row["score"] <= 1 and row["reason"] for row in anomalies["items"])
    assert demo_db.scalar(select(func.count()).select_from(Anomaly)) == anomalies["open"]
    alert_id = anomalies["items"][0]["id"]
    url = f"/api/alerts/{alert_id}/acknowledge"
    assert http.post(url).json()["acknowledged"]
    initial = demo_db.get(Alert, alert_id)
    assert initial.acknowledged_by and initial.acknowledged_at
    timestamp = initial.acknowledged_at
    assert http.post(url).status_code == 200
    demo_db.refresh(initial)
    assert initial.acknowledged_at == timestamp
    assert http.get("/api/alerts?status=acknowledged").json()["total"] == 1
    assert http.post("/api/alerts/999999999/acknowledge").status_code == 404


def test_assistant_supports_all_six_intents_and_bounds_sql(client, demo_db):
    refresh_insights(demo_db)
    demo_db.commit()
    body = {"question": "What will be the expected demand next month?"}
    assert not client.post("/api/assistant", json=body).json()["rows"]
    train(demo_db, "__all__")
    demo_db.commit()
    demand = client.post("/api/assistant", json=body).json()
    assert demand["start"] == "2026-01-01" and demand["end"] == "2026-01-31"
    assert demand["rows"][0]["Days"] == 31
    assert demand["rows"][0]["Expected units"] > 0
    for prompt, expected in [
        ("Which products generated the highest revenue this month?", "ranking"),
        ("Which products need replenishment?", "inventory"),
        ("Which customers are at risk of becoming inactive?", "RFM"),
        ("Why have sales decreased?", "comparison"),
        ("Which products are frequently purchased together?", "Apriori"),
    ]:
        response = client.post("/api/assistant", json={"question": prompt})
        assert response.status_code == 200, response.text
        reply = response.json()
        assert expected in reply["source"] and "Simulated demo" in reply["source"]
        assert reply["rows"] and reply["start"] <= reply["end"]
    assert client.post("/api/assistant", json={"question": "  "}).status_code == 422
    assert not client.post("/api/assistant", json={"question": "DELETE FROM customers"}).json()["rows"]
    assert demo_db.scalar(select(func.count()).select_from(CustomerSegment)) > 0
