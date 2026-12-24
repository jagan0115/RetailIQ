"""Inventory decision support. Inventory inputs are explicitly simulated."""

from collections import defaultdict
from datetime import timedelta
from math import ceil, erfc, sqrt
from statistics import NormalDist, fmean, pstdev

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .forecast import ALL, MAX_HORIZON, active_dataset, forecast_report
from .models import Inventory, Product, Transaction, TransactionItem


def abc_classes(ranked):
    """Classify each SKU by the share already accounted for before adding it."""
    total = sum(revenue for _, revenue in ranked)
    prior_revenue = 0
    classes = {}
    for sku, revenue in ranked:
        share = prior_revenue / total if total else 1.0
        classes[sku] = "A" if share < .8 else "B" if share < .95 else "C"
        prior_revenue += revenue
    return classes


def recommendation(inputs, demand, sigma):
    """Continuous review, independent daily demand errors, fixed supplier lead time."""
    stock, lead = inputs["on_hand"], inputs["lead_time"]
    mean_daily = fmean(demand)
    mean_lead = sum(demand[:lead])
    std_lead = sigma * sqrt(lead)
    safety = ceil(NormalDist().inv_cdf(inputs["service_level"]) * std_lead)
    reorder = ceil(mean_lead + safety)
    annual = mean_daily * 365
    eoq = ceil(sqrt(2 * annual * inputs["order_cost"] / inputs["holding_cost"]))
    if std_lead > 0:
        risk = .5 * erfc((stock - mean_lead) / (sqrt(2) * std_lead))
    else:
        risk = float(stock < mean_lead)

    recommended = 0
    if stock <= reorder and mean_daily > 0:
        status = "Reorder"
        recommended = max(eoq, reorder - stock)
    elif stock > reorder + eoq:
        status = "Overstock"
    else:
        status = "Healthy"

    # Typical replenishment cycle stock, used in lieu of unavailable snapshots.
    average_stock = safety + eoq / 2
    return {
        "daily_demand": round(mean_daily, 4),
        "safety_stock": safety, "reorder_point": reorder,
        "eoq": eoq, "risk": round(100 * risk, 2),
        "turnover": round(annual / average_stock, 2) if average_stock else None,
        "coverage": round(stock / mean_daily, 2) if mean_daily else None,
        "status": status, "recommended": recommended,
    }


def simulate(plan, demand, end_date):
    """Compare one immediate order to no purchase. Unfilled orders are lost."""
    stock = baseline = plan["on_hand"]
    lost = lost_baseline = stock_days = 0
    timeline = []
    for offset, units in enumerate(demand, start=1):
        # The receipt arrives after lead_time complete days of exposure.
        if offset == plan["lead_time"] + 1:
            stock += plan["recommended"]
        shortage = max(units - stock, 0)
        lost += shortage
        lost_baseline += max(units - baseline, 0)
        stock, baseline = max(stock - units, 0), max(baseline - units, 0)
        stock_days += stock
        timeline.append({
            "date": (end_date + timedelta(days=offset)).isoformat(),
            "units": round(stock, 2), "without_order": round(baseline, 2),
            "lost": round(shortage, 2),
        })
    return {**plan, "simulation": timeline, "lost_units": round(lost, 2),
            "fulfilled": max(0.0, sum(demand) - lost), "stock_days": stock_days,
            "lost_without_order": round(lost_baseline, 2)}


def project(inputs, demand, sigma, end_date, price):
    """One 90-day plan and realized revenue limited by units actually available."""
    policy = {**inputs, **recommendation(inputs, demand, sigma)}
    result = simulate(policy, demand, end_date)
    requested = sum(demand)
    # Use the full precision shortage before daily display rounding.
    sold = result["fulfilled"]
    holding = result["stock_days"] * inputs["holding_cost"] / 365
    ordering = inputs["order_cost"] if policy["recommended"] else 0
    revenue = sold * price if price is not None else None
    margin = revenue - sold * inputs["unit_cost"] if revenue is not None else None
    financials = {
        "price": price, "requested": round(requested, 2), "sold": round(sold, 2),
        "lost": result["lost_units"], "order": policy["recommended"], "risk": policy["risk"],
        "lead_days": inputs["lead_time"],
        "revenue": round(revenue, 2) if revenue is not None else None,
        "gross_profit": round(margin, 2) if margin is not None else None,
        "holding": round(holding, 2), "ordering": round(ordering, 2),
        "contribution": round(margin - holding - ordering, 2) if margin is not None else None,
    }
    return result, financials


def compare_plans(inputs, demand, sigma, end_date, price, overrides):
    """Compare the stored plan to independent user inputs without writing stock."""
    changes = dict(overrides or {})
    price_ratio = 1 + changes.pop("price_change_pct", 0) / 100
    multiplier = (1 + changes.pop("demand_change_pct", 0) / 100)
    elasticity = changes.pop("price_elasticity", 0)
    if price is not None:
        multiplier *= price_ratio ** (-elasticity)
    delay = changes.pop("supplier_delay_days", 0)
    adjusted = {**inputs, **changes}
    adjusted["lead_time"] += delay
    if adjusted["lead_time"] > MAX_HORIZON:
        raise ValueError("Lead time plus delay must be 90 days or less.")
    base, before = project(inputs, demand, sigma, end_date, price)
    revised, after = project(adjusted, [v * multiplier for v in demand], sigma * multiplier,
                             end_date, price * price_ratio if price is not None else None)
    for day, original in zip(revised["simulation"], base["simulation"]):
        day["original"] = original["units"]
    return {**revised, "baseline": before, "scenario": after, "demand_factor": multiplier}


def inventory_report(db: Session, product_id=None, overrides=None):
    """Current inventory or a product simulation, batched independently of SKU count."""
    dataset = active_dataset(db)
    if dataset is None:
        return []
    revenue = func.sum(TransactionItem.amount)
    ranked = db.execute(
        select(TransactionItem.product_id, revenue)
        .join(Transaction, TransactionItem.transaction_id == Transaction.id)
        .where(Transaction.kind == "sale", Transaction.dataset_id == dataset.id)
        .group_by(TransactionItem.product_id)
        .order_by(revenue.desc(), TransactionItem.product_id)
    ).all()
    classes = abc_classes(ranked)

    window = min(28, (dataset.end_date - dataset.start_date).days + 1)
    daily = defaultdict(lambda: [0] * window)
    sales = (
        select(TransactionItem.product_id, Transaction.date, func.sum(TransactionItem.quantity))
        .join(Transaction, TransactionItem.transaction_id == Transaction.id)
        .where(Transaction.kind == "sale", Transaction.dataset_id == dataset.id,
               Transaction.date > dataset.end_date - timedelta(days=window))
        .group_by(TransactionItem.product_id, Transaction.date)
    )
    stock = select(Inventory, Product.name).join(Product, Inventory.product_id == Product.id)
    if product_id:
        sales = sales.where(TransactionItem.product_id == product_id)
        stock = stock.where(Inventory.product_id == product_id)
    for sku, day, qty in db.execute(sales):
        daily[sku][(dataset.end_date - day).days] = qty

    paths, models = defaultdict(list), {}
    for p in forecast_report(db):
        sku = p["product_id"]
        if sku != ALL:
            paths[sku].append(p["units"])
            models[sku] = p["model"]

    report = []
    for inv, name in db.execute(stock):
        sku = inv.product_id
        history = daily[sku]
        demand = paths[sku] or [fmean(history)] * MAX_HORIZON
        inputs = {
            "product_id": sku, "name": name, "abc": classes.get(sku, "C"),
            "on_hand": inv.on_hand, "lead_time": inv.lead_time,
            "holding_cost": inv.holding_cost, "order_cost": inv.order_cost,
            "service_level": inv.service_level, "unit_cost": inv.unit_cost,
            "model": models.get(sku, f"{window}d trailing mean (baseline)"),
            "origin": inv.origin,
        }
        if product_id:
            price = db.scalar(
                select(func.sum(TransactionItem.amount) / func.sum(TransactionItem.quantity))
                .select_from(TransactionItem)
                .join(Transaction, TransactionItem.transaction_id == Transaction.id)
                .where(Transaction.kind == "sale", Transaction.dataset_id == dataset.id,
                       TransactionItem.product_id == sku))
            result = compare_plans(inputs, demand, pstdev(history), dataset.end_date,
                                   price, overrides)
        else:
            result = {**inputs, **recommendation(inputs, demand, pstdev(history))}
        report.append(result)
    return sorted(report, key=lambda r: (-r["risk"], -r["recommended"], r["product_id"]))
