"""Whitelisted intents with parameterized ORM queries. No user-written SQL."""
import re
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .forecast import forecast_payload
from .insight_models import BasketRule, CustomerSegment
from .intelligence import rule_query
from .inventory import inventory_report
from .models import Product, Transaction as Tx, TransactionItem as Item
from .sales import Filters, active, sales


def _next_month(day: date) -> date:
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1)


def _sales_period(ds, question: str):
    """Resolve relative dates against the active dataset's last trading date."""
    end = ds.end_date
    if "last month" in question or "previous month" in question:
        end = end.replace(day=1) - timedelta(days=1)
    days = re.search(r"\b(?:last|past) (7|30|90) days?\b", question)
    start = end - timedelta(days=int(days[1])-1) if days else end.replace(day=1)
    if "all time" in question or "overall" in question:
        start = ds.start_date
    return max(ds.start_date, start), end


def _forecast(db, ds, question, respond):
    first = ds.end_date + timedelta(days=1)
    days = re.search(r"\b(7|30|90)\s*[- ]?days?\b", question)
    start = _next_month(ds.end_date) if "next month" in question else first
    end = (
        _next_month(start) - timedelta(days=1) if "next month" in question
        else start + timedelta(days=(int(days[1]) if days else 30)-1)
    )
    result = forecast_payload(db, horizon=90)
    selected = [p for p in result["forecast"] if start <= date.fromisoformat(p["date"]) <= end]
    if not result["run"] or len(selected) != (end-start).days+1:
        return respond(
            "No complete forecast covers this period. Train the all-products model first.",
            "Demand forecasts", [], start, end,
        )
    units = sum(p["units"] for p in selected)
    model = result["run"]["model"]
    return respond(
        f"The {model} forecast across all products is {units:,.0f} units. "
        f"Training data ended on {ds.end_date.isoformat()}.",
        "Demand forecasts",
        [{"Model": model, "Days": len(selected), "Expected units": round(units, 2)}], start, end,
    )


def _bundles(db: Session, respond):
    query = rule_query().order_by(
        BasketRule.pair_count.desc(), BasketRule.lift.desc(),
        BasketRule.confidence.desc(), BasketRule.antecedent_id, BasketRule.consequent_id,
    )
    pairs, seen = [], set()
    for rule in db.execute(query.limit(10)):
        key = frozenset([rule.antecedent_id, rule.consequent_id])
        if key in seen:
            continue
        seen.add(key)
        pairs.append({
            "Item": rule.antecedent, "Offer": rule.consequent, "Orders": rule.pair_count,
            "Support": f"{rule.support:.2%}", "Confidence": f"{rule.confidence:.2%}",
            "Lift": round(rule.lift, 3),
        })
        if len(pairs) == 5:
            break
    answer = (
        "These pairs occurred most often among rules with support ≥ 0.5%, "
        "confidence ≥ 10% and lift ≥ 1. Test each offer before assuming incremental sales."
        if pairs else "No retained pair meets the default support, confidence and lift thresholds."
    )
    return respond(answer, "Apriori · sale invoices", pairs)


def _customers(db: Session, respond):
    c = CustomerSegment
    query = select(c).order_by(c.monetary.desc(), c.customer_id)
    selected = db.scalars(query.where(c.segment == "At risk").limit(5)).all()
    explanation = "These are the highest spenders in the at-risk RFM group."
    if not selected:
        # No cluster qualifies. Offer a transparent descriptive screen instead.
        n = db.scalar(select(func.count()).select_from(c))
        threshold = db.scalar(select(c.recency).order_by(c.recency).offset(n * 3 // 4).limit(1))
        if threshold:
            selected = db.scalars(query.where(c.frequency > 1, c.recency >= threshold).limit(5)).all()
            explanation = (
                f"No cluster has an at-risk label. These repeat buyers have gone at least "
                f"{threshold} days without a purchase, placing them in the oldest recency quartile."
            )
    rows = [{
        "Customer": r.customer_id, "Days since order": r.recency, "Orders": r.frequency,
        "Spend (£)": r.monetary,
    } for r in selected]
    return respond(
        f"{explanation} Review recent activity before outreach. This screen does not estimate churn probability."
        if rows else "No at-risk group or repeat buyers with elevated recency were identified.",
        "RFM · identified customers", rows,
    )


def _inventory(db: Session, respond):
    reorder = [r for r in inventory_report(db) if r["status"] == "Reorder"]
    rows = [{
        "Product": r["name"], "On hand": r["on_hand"], "Reorder point": r["reorder_point"],
        "Order units": r["recommended"], "Demand source": r["model"],
    } for r in reorder[:5]]
    return respond(
        f"{len(reorder):,} products need replenishment under simulated stock and lead-time "
        "assumptions. The table prioritizes stockout risk.",
        "Simulated inventory · forecasts or trailing demand", rows,
    )


def _change(db, respond, start, end):
    report = sales(f=Filters(start=start, end=end), db=db)
    if not report.comparable:
        return respond(
            "There is no complete prior window of equal length for this comparison.",
            "Gross sales", [], start, end,
        )
    changes = []
    for label, metrics in [("Previous", report.previous), ("Current", report.metrics)]:
        changes.append({
            "Period": label, "Gross sales (£)": metrics.revenue,
            "Orders": metrics.orders, "Average order (£)": metrics.aov,
        })
    delta = report.metrics.revenue - report.previous.revenue
    direction = "fell" if delta < 0 else "rose" if delta > 0 else "was unchanged"
    return respond(
        f"Gross revenue {direction} (change £{delta:+,.2f}) compared with "
        f"{report.prior_start} to {report.prior_end}. Orders changed by "
        f"{report.metrics.orders - report.previous.orders:+,} and average order value by "
        f"£{report.metrics.aov - report.previous.aov:+,.2f}. These figures describe "
        "the change but cannot establish a cause.",
        "Gross sales · equal-length comparison", changes, start, end,
    )


def _products(db, respond, start, end):
    revenue = func.sum(Item.amount)
    query = (
        select(Product.name, Product.id, revenue.label("revenue"))
        .select_from(Item).join(Tx, Tx.id == Item.transaction_id)
        .join(Product, Product.id == Item.product_id)
        .where(Tx.kind == "sale", Tx.date.between(start, end))
        .group_by(Product.name, Product.id).order_by(revenue.desc(), Product.id).limit(5)
    )
    rows = [{
        "Product": r.name, "SKU": r.id, "Gross revenue (£)": round(r.revenue, 2)
    } for r in db.execute(query)]
    return respond(
        f"{rows[0]['Product']} led gross sales with £{rows[0]['Gross revenue (£)']:,.2f}."
        if rows else "No sale invoices were recorded in this period.",
        "Gross sales · product ranking", rows, start, end,
    )


def answer_question(db: Session, question: str) -> dict:
    ds = active(db)
    q = " ".join(question.casefold().split())
    origin = {"uci": "UCI Online Retail", "demo": "Simulated demo", "upload": "User upload"}[ds.kind]

    def respond(answer, source, rows, start=ds.start_date, end=ds.end_date):
        return {
            "answer": answer, "source": f"{origin} · {source}",
            "start": start, "end": end, "rows": rows,
        }

    if re.search(r"together|bundl|basket|cross.sell|pair|co.purchase", q):
        return _bundles(db, respond)
    if re.search(r"replenish|re.order|reorder|restock|inventory|stock|purchase order", q):
        return _inventory(db, respond)
    if re.search(r"at.risk|inactiv|churn|laps|retention", q):
        return _customers(db, respond)
    if re.search(r"forecast|demand|predict|expected units", q):
        return _forecast(db, ds, q, respond)
    if re.search(r"\bsales?\b|revenue|best.selling|top products?|top sku", q):
        start, end = _sales_period(ds, q)
        if start > end:
            return respond("The requested month precedes the dataset.", "Gross sales", [])
        if re.search(r"why|decreas|declin|fall|fell|drop|dip|chang|increas|grow|compar", q):
            return _change(db, respond, start, end)
        if re.search(r"top|highest|best|products?|sku|most|rank", q):
            return _products(db, respond, start, end)
        report = sales(f=Filters(start=start, end=end), db=db)
        return respond(
            f"Gross revenue was £{report.metrics.revenue:,.2f} from {report.metrics.orders:,} orders.",
            "Gross sales", [{"Units": report.metrics.units, "Orders": report.metrics.orders,
                             "Revenue (£)": report.metrics.revenue}], start, end,
        )
    return respond(
        "I can answer questions about top products, sales changes, expected demand, "
        "replenishment, at-risk customers and frequently purchased pairs.",
        "Supported questions", [],
    )
