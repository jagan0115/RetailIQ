"""Numerical and API contracts for the three decision-support features."""
from datetime import date
from itertools import permutations

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor
from sqlalchemy import select
from xgboost import XGBRegressor

from app import forecast
from app.business import bridge, business_insights
from app.demo import COLUMNS
from app.explanations import explain
from app.ingest import ingest
from app.inventory import compare_plans
from app.ml_models import DemandForecast
from app.sales import Totals
from app.tree_shap import tree_shap


def test_revenue_and_units_reconcile_and_retention_is_distinct():
    prior, now = Totals(), Totals()
    prior.orders, prior.revenue, prior.units = 4, 400, 50
    now.orders, now.revenue, now.units = 5, 360, 60
    prior.buyers.update(["A", "A", "B", "D"])
    now.buyers.update(["B", "C", "C", "C"])
    assert bridge(now, prior, "revenue") == (86, -126)
    assert sum(bridge(now, prior, "units")) == 10
    revenue, units, repeat, retention = business_insights(now, prior, True, {"A", "B"})
    assert revenue.highlight and revenue.change == pytest.approx(-.10)
    assert units.change == pytest.approx(.2)
    assert repeat.after == .5 and repeat.before == pytest.approx(1/3)
    assert retention.before == 1 and retention.after == pytest.approx(1/3)
    assert retention.change == pytest.approx(-200/3)
    assert "50.0% for one order and 0.0% for two or more" in retention.explanation
    assert business_insights(now, prior, False) == []
    fresh = business_insights(now, Totals(), True)
    assert fresh[0].change is None and fresh[2].after == .5
    assert business_insights(Totals(), prior, True)[0].change == -1


def test_insights_match_filtered_cohorts(client):
    csv = """InvoiceNo,StockCode,Description,Quantity,InvoiceDate,UnitPrice,CustomerID,Country
1,A,Mug,1,2025-02-01,10,X,UK
2,A,Mug,1,2025-02-01,10,Y,UK
3,A,Mug,1,2025-02-02,10,X,UK
4,A,Mug,2,2025-02-03,10,X,UK
5,A,Mug,3,2025-02-03,10,,UK
C6,A,Mug,-1,2025-02-03,10,Y,UK
7,B,Pot,3,2025-02-02,100,Y,UK
8,A,Mug,5,2025-02-02,100,Y,France
"""
    assert client.post("/api/datasets/upload",files={"file":("test.csv",csv.encode())}).is_success
    assert client.get("/api/sales").json()["insights"] == []
    scope = dict(start="2025-02-03",end="2025-02-03",country="UK", product_id="A")
    data = client.get("/api/sales",params=scope).json()
    by_name = {r["metric"]:r for r in data["insights"]}
    assert by_name["revenue"]["before"] == 10 and by_name["revenue"]["after"] == 50
    assert by_name["retention"]["change"] == 50
    assert by_name["repeat"]["after"] == 0
    assert by_name["units"]["after"] == 5
    blank = client.get("/api/sales",params={**scope,"country":"ZZ"}).json()
    assert blank["insights"] == []


def test_base_price_delay_and_zero_demand():
    setup = dict(on_hand=0,lead_time=2,service_level=.95,order_cost=10,holding_cost=1,unit_cost=3)
    def compare(price=10, **options):
        return compare_plans(setup, [10.0]*90, 1, date(2025,1,1), price, options)
    base = compare()
    assert base["baseline"] == base["scenario"]
    assert base["scenario"]["revenue"] == base["scenario"]["sold"] * 10
    adjusted = compare(price_change_pct=20, demand_change_pct=44, price_elasticity=1,
                       supplier_delay_days=3)
    assert adjusted["demand_factor"] == pytest.approx(1.2)
    assert adjusted["scenario"]["price"] == 12
    assert adjusted["scenario"]["requested"] == 1080
    assert adjusted["simulation"][2]["original"] > 0
    assert adjusted["simulation"][4]["units"] == 0 < adjusted["simulation"][5]["units"]
    assert adjusted["scenario"]["gross_profit"] == adjusted["scenario"]["sold"] * 9
    assert adjusted["scenario"]["contribution"] == pytest.approx(
        adjusted["scenario"]["gross_profit"] - 10 - adjusted["scenario"]["holding"],abs=.01)
    zero = compare(demand_change_pct=-100)["scenario"]
    assert zero["order"] == zero["sold"] == zero["lost"] == zero["revenue"] == 0
    assert compare(price=None)["scenario"]["contribution"] is None
    assert compare(supplier_delay_days=88)["scenario"]["sold"] == 0
    assert compare(price_change_pct=50)["scenario"]["requested"] == 900
    assert setup["lead_time"] == 2


def test_analyst_what_if_validation_and_read_only(analyst_client):
    api = "/api/inventory/simulate"
    first = analyst_client.get("/api/inventory").json()["items"][0]
    data = {"product_id":first["product_id"]}
    for bad in ({"price_change_pct":-100}, {"demand_change_pct":-101}, {"price_elasticity":-2},
                {"supplier_delay_days":90}, {"lead_time":90, "supplier_delay_days":1},
                {"price_change_pct":"nan"}, {"unknown":1}):
        assert analyst_client.post(api,json={**data,**bad}).status_code == 422
    plan = analyst_client.post(api,json={**data,"price_change_pct":25,"supplier_delay_days":2}).json()
    assert plan["scenario"]["price"] == pytest.approx(plan["baseline"]["price"]*1.25)
    assert plan["scenario"]["lead_days"] == first["lead_time"]+2
    assert len(plan["simulation"]) == 90
    assert analyst_client.get("/api/inventory").json()["items"][0] == first


def exhaustive_tree(tree, x, known, node=0):
    """Independent small-tree reference using conditional branch counts."""
    left, right = tree.children_left[node], tree.children_right[node]
    if left < 0:
        return tree.value[node,0,0]
    j = tree.feature[node]
    if j in known:
        child = left if x[j] <= tree.threshold[node] else right
        return exhaustive_tree(tree,x,known,child)
    w = tree.weighted_n_node_samples
    return sum(w[c] * exhaustive_tree(tree,x,known,c) for c in (left,right)) / w[node]


def test_rf_shap_matches_exhaustive_permutations_with_repeated_splits():
    rng = np.random.default_rng(15)
    x = rng.normal(size=(80,3)).astype(np.float32)
    y = x[:,0]**2 + x[:,1]*x[:,2]
    model = RandomForestRegressor(n_estimators=3,max_depth=5, random_state=0).fit(x,y)
    rows = x[:4]
    base, impacts = tree_shap(model, rows)
    for i,row in enumerate(rows):
        def value(known):
            return np.mean([exhaustive_tree(t.tree_, row, known) for t in model.estimators_])
        assert base == pytest.approx(value(set()))
        exact = np.zeros(3)
        for order in permutations(range(3)):
            known = set()
            for feature in order:
                exact[feature] += (value(known | {feature}) - value(known))/6
                known.add(feature)
        np.testing.assert_allclose(impacts[i], exact, atol=1e-10)
    np.testing.assert_allclose(base+impacts.sum(axis=1),model.predict(rows))
    model.fit(x, np.ones(len(y)))
    expected, values = tree_shap(model, rows)
    assert expected == 1 and not values.any()


def test_xgboost_additivity():
    x = np.arange(60,dtype=np.float32).reshape(-1,3)
    model = XGBRegressor(n_estimators=5,max_depth=2,n_jobs=1).fit(x,x[:,0]**.5)
    base, impacts = tree_shap(model, x)
    assert np.any(impacts)
    np.testing.assert_allclose(base+impacts.sum(axis=1),model.predict(x),rtol=1e-5)


def test_versioned_explanations_and_stale_guard(analyst_client, demo_db):
    endpoint = "/api/forecast/explanation"
    assert analyst_client.get(endpoint,params={"run_id":"../x"}).status_code == 422
    assert analyst_client.get(endpoint,params={"run_id":"0"*32}).status_code == 404
    run = forecast.train(demo_db, forecast.ALL)
    demo_db.commit()
    for horizon in (7,30,90):
        resp = analyst_client.get(endpoint,params={"run_id":run.id,"horizon":horizon})
        assert resp.is_success, resp.text
        body = resp.json()
        assert body["method"] == "SHAP" and len(body["drivers"]) == len(forecast.FEATURES)
        assert body["run_id"] == run.id and len(body["dates"]) == horizon
        effects = np.array([d["effects"] for d in body["drivers"]])
        np.testing.assert_allclose(np.abs(effects).mean(axis=1),[d["mean_absolute"] for d in body["drivers"]])
        np.testing.assert_allclose(body["base"]+effects.sum(axis=0)+body["adjustments"],
                                   body["predictions"],rtol=1e-5,atol=.0001)
    point = demo_db.scalar(select(DemandForecast).where(DemandForecast.run_id == run.id))
    point.units += 20
    point.upper += 20
    demo_db.commit()
    assert analyst_client.get(endpoint,params={"run_id":run.id}).status_code == 409
    analyst_client.headers.clear()
    assert analyst_client.get(endpoint,params={"run_id":run.id}).status_code == 401


@pytest.mark.parametrize("model", ["Naive", "Seasonal naive", "Moving average"])
def test_rule_explanations_are_grounded_in_recursive_forecasts(db, monkeypatch, model):
    days = pd.date_range("2025-01-01", periods=80)
    units = [1+i%11 for i in range(len(days))]
    rows = [[str(i), "A", "Mug", units[i], d, 4, "X", "France"] for i,d in enumerate(days)]
    ingest(db, pd.DataFrame(rows, columns=COLUMNS), source="baseline fixture", kind="upload")
    # Restrict candidates so each baseline gets its own genuine fitted snapshot.
    monkeypatch.setattr(forecast, "CANDIDATES", {model: forecast.CANDIDATES[model]})
    run = forecast.train(db, "A")
    result = explain(db, run.id, 7)
    assert result.method == "Rule" and result.rule and result.base is None
    assert result.drivers == [] and result.adjustments == []
    assert len(result.predictions) == 7
    if model == "Naive":
        assert result.predictions == [units[-1]]*7
    elif model == "Seasonal naive":
        assert result.predictions == units[-7:]
    else:
        window = int(result.rule.split()[3])
        for predicted in result.predictions:
            exact = sum(units[-window:]) / window
            assert predicted == pytest.approx(exact, abs=.000051)
            units.append(exact)
