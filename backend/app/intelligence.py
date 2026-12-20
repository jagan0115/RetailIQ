"""Customer lifecycle, Apriori pairs and anomaly review for the active dataset.

Keep expensive fitting out of HTTP reads. The importer calls refresh_insights in
its own transaction, so a failed fit cannot publish a half-rebuilt dashboard.
"""
from datetime import date
from math import ceil

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, triu
from scipy.stats import binom, median_abs_deviation
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session, aliased
from threadpoolctl import threadpool_limits

from .insight_models import Alert, Anomaly, BasketRule, CustomerSegment, InsightSnapshot
from .models import Dataset, Inventory, Product, Transaction as Tx, TransactionItem as Item

RFM = ["recency", "frequency", "monetary"]
SEED = 42


def rule_query(support=.005, confidence=.1, lift=1.0, search=""):
    """Use the same qualified rules for the dashboard and the assistant."""
    left, right = aliased(Product), aliased(Product)
    query = (
        select(
            BasketRule.antecedent_id, BasketRule.consequent_id,
            left.name.label("antecedent"), right.name.label("consequent"),
            BasketRule.pair_count, BasketRule.support, BasketRule.confidence, BasketRule.lift,
        )
        .select_from(BasketRule)
        .join(left, left.id == BasketRule.antecedent_id)
        .join(right, right.id == BasketRule.consequent_id)
        .where(BasketRule.support >= support, BasketRule.confidence >= confidence,
               BasketRule.lift >= lift)
    )
    if search:
        query = query.where(
            left.name.icontains(search, autoescape=True) | right.name.icontains(search, autoescape=True)
            | left.id.icontains(search, autoescape=True) | right.id.icontains(search, autoescape=True)
        )
    return query


def _cluster(rfm: pd.DataFrame) -> tuple[np.ndarray, list[dict], int]:
    """Prefer the elbow among models close to the best silhouette."""
    data = StandardScaler().fit_transform(np.log1p(rfm[RFM]))
    max_k = min(8, len(np.unique(data, axis=0)), len(data) - 1)
    if len(data) < 6 or max_k < 2:
        return np.zeros(len(data), dtype=int), [], 1

    fits, curve = {}, []
    # Score a fixed sample to bound the quadratic distance work.
    sample = np.random.default_rng(SEED).choice(len(data), min(1500, len(data)), replace=False)
    with threadpool_limits(limits=1):
        for k in range(1, max_k + 1):
            model = KMeans(n_clusters=k, random_state=SEED, n_init=10).fit(data)
            labels = model.labels_[sample]
            score = None
            if 1 < len(np.unique(labels)) < len(sample):
                score = round(float(silhouette_score(data[sample], labels)), 4)
                fits[k] = model.labels_
            curve.append({"k": k, "inertia": round(float(model.inertia_), 4), "silhouette": score})

    if not fits:
        return np.zeros(len(data), dtype=int), curve, 1
    inertia = np.array([point["inertia"] for point in curve])
    explained = (inertia[0] - inertia) / max(1e-9, inertia[0] - inertia[-1])
    elbow = max(2, int(np.argmax(explained - np.linspace(0, 1, len(curve)))) + 1)
    # A binary split can have an attractive silhouette but lose most of
    # the distinctions needed by an outreach team. Prefer a useful level
    # of granularity when the candidate clusters are still well separated.
    candidates = [
        k for k in fits if inertia[k-1] <= 0.25 * inertia[0]
        and curve[k-1]["silhouette"] >= 0.25
    ] or list(fits)
    best = max(curve[k-1]["silhouette"] for k in candidates)
    near_best = [k for k in candidates if curve[k-1]["silhouette"] >= best - 0.03]
    k = min(near_best, key=lambda candidate: (abs(candidate - elbow), candidate))
    return fits[k], curve, elbow


def _name_profiles(rfm: pd.DataFrame) -> dict[int, str]:
    """Names are based on observed medians. No label is tied to a KMeans ID."""
    medians = rfm.groupby("cluster")[RFM + ["tenure"]].median()
    if len(medians) == 1:
        return {int(medians.index[0]): "Unsegmented"}
    typical = rfm[RFM].median()
    upper = rfm[RFM].quantile(0.75)
    stale = rfm.recency.quantile(0.60)
    names = {}
    for i, profile in medians.iterrows():
        if (profile.recency > typical.recency and profile.recency >= stale
                and profile.frequency > 1 and profile.frequency >= typical.frequency):
            label = "At risk"
        elif profile.recency > typical.recency and profile.recency >= upper.recency:
            label = "Inactive"
        elif profile.monetary >= upper.monetary and profile.monetary > typical.monetary:
            label = "High value"
        elif profile.frequency > 1 and profile.frequency >= typical.frequency:
            label = "Loyal"
        elif (profile.tenure <= rfm.tenure.quantile(0.25)
              and profile.recency <= typical.recency):
            label = "New"
        else:
            label = "Occasional"
        # Clusters can share a commercial interpretation. The numeric ID
        # stays available in the detail table for an analyst to inspect.
        names[int(i)] = label
    return names


def _cohorts(known: pd.DataFrame, end: date) -> list[dict]:
    """Monthly repeat activity. None denotes a month not yet observed."""
    month = known["date"].dt.to_period("M")
    first = month.groupby(known["customer_id"]).transform("min")
    active = known.groupby([first.rename("cohort"), month.rename("activity")])["customer_id"].nunique()
    last = pd.Period(end, freq="M")
    output = []
    for cohort in sorted(first.unique()):
        size = int(active.loc[cohort, cohort])
        rates = [
            round(int(active.get((cohort, cohort+i), 0)) / size, 4)
            if cohort+i <= last else None for i in range(12)
        ]
        output.append({"month": str(cohort), "size": size, "rates": rates})
    return output


def customer_profiles(sales: pd.DataFrame, end: date) -> tuple[pd.DataFrame, dict]:
    """Input has one row per sale invoice. Anonymous invoices have no RFM."""
    known = sales.dropna(subset=["customer_id"])
    if known.empty:
        return pd.DataFrame(), {
            "total": 0, "repeat_rate": 0.0, "avg_spend": 0.0, "k": 0, "silhouette": None,
            "elbow": [], "elbow_k": None, "segments": [], "cohorts": [],
        }
    rfm = known.groupby("customer_id").agg(
        recency=("date", "max"), frequency=("id", "size"), monetary=("amount", "sum"),
        tenure=("date", "min"),
    )
    rfm["recency"] = (pd.Timestamp(end) - rfm.recency).dt.days
    rfm["tenure"] = (pd.Timestamp(end) - rfm.tenure).dt.days
    rfm["monetary"] = rfm.monetary.round(2)
    rfm["cluster"], curve, elbow = _cluster(rfm)
    rfm["segment"] = rfm.cluster.map(_name_profiles(rfm))
    k = int(rfm.cluster.nunique())

    segments = []
    for name, group in rfm.groupby("segment"):
        segments.append({
            "name": name, "count": len(group),
            **{key: round(float(group[key].mean()), 2) for key in RFM},
        })
    return rfm.drop(columns="tenure").reset_index(), {
        "total": len(rfm), "repeat_rate": round(float((rfm.frequency >= 2).mean()), 4),
        "avg_spend": round(float(rfm.monetary.mean()), 2),
        "k": k, "silhouette": curve[k-1]["silhouette"] if curve else None,
        "elbow": curve, "elbow_k": elbow, "segments": segments, "cohorts": _cohorts(known, end),
    }


def apriori_pairs(lines: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Apriori levels 1 and 2. Each invoice votes at most once per SKU."""
    lines = lines.drop_duplicates(["transaction_id", "product_id"])
    n = int(lines.transaction_id.nunique())
    minimum = max(2, ceil(n * 0.001))
    counts = lines.groupby("product_id").size().sort_values(ascending=False, kind="stable")
    frequent = counts[counts >= minimum]
    # Guard against adversarial uploads with enormous, identical invoices.
    kept = frequent.iloc[:2500]
    summary = {
        "orders": n, "products": len(counts), "eligible_products": len(kept),
        "product_cap_applied": len(kept) < len(frequent), "min_count": minimum,
    }
    if len(kept) < 2:
        return pd.DataFrame(), summary
    valid = lines[lines.product_id.isin(kept.index)]
    rows, _ = pd.factorize(valid.transaction_id)
    columns = kept.index.get_indexer(valid.product_id)
    matrix = csr_matrix(
        (np.ones(len(rows), dtype=np.int32), (rows, columns)), shape=(n, len(kept))
    )
    # Sparse multiplication counts unordered pairs only after singleton pruning.
    pairs = triu(matrix.T @ matrix, k=1, format="coo")
    if len(pairs.data) > 100_000:
        # Never truncate one half of a tie. Increase support and expose the floor.
        minimum = max(minimum, int(np.partition(pairs.data, -100_001)[-100_001]) + 1)
        summary["min_count"] = minimum
    mask = pairs.data >= minimum
    left, right = pairs.row[mask], pairs.col[mask]
    count = np.tile(pairs.data[mask], 2)
    a, b = np.r_[left, right], np.r_[right, left]
    sku, singleton = kept.index.to_numpy(), kept.to_numpy()
    rules = pd.DataFrame({
        "antecedent_id": sku[a], "consequent_id": sku[b], "pair_count": count,
        "support": count / n, "confidence": count / singleton[a],
        "lift": count.astype(float) * n / (singleton[a] * singleton[b]),
    })
    return rules, summary


def _robust_z(values: np.ndarray) -> np.ndarray:
    """Use the normal-consistent MAD with an SD fallback for tied observations."""
    scale = float(median_abs_deviation(values, scale="normal"))
    scale = scale or float(values.std()) or 1.0
    return (values - np.median(values)) / scale


def _event(day, kind: str, subject: str, reason: str, score: float) -> dict:
    value = round(float(np.clip(score, 0, 1)), 4)
    return {
        "date": pd.Timestamp(day).date(), "kind": kind, "subject": str(subject),
        "reason": reason, "score": value,
        "severity": "high" if value >= 0.75 else "medium" if value >= 0.6 else "low",
    }


def _invoice_outliers(sales: pd.DataFrame) -> list[dict]:
    if len(sales) < 20:
        return []
    data = np.log1p(sales[["quantity", "amount"]].to_numpy(dtype=float))
    z = np.abs(np.column_stack([_robust_z(data[:, 0]), _robust_z(data[:, 1])]))
    forest = IsolationForest(n_estimators=100, random_state=SEED, n_jobs=1)
    anomaly = -forest.fit(data).score_samples(data)
    cutoff = max(float(np.quantile(anomaly, 0.99)), 0.55)
    flagged = (z.max(axis=1) >= 3.5) | (anomaly > cutoff)
    results = []
    for i in np.flatnonzero(flagged):
        row = sales.iloc[i]
        key = "Order quantity" if z[i, 0] >= z[i, 1] else "Order value"
        deviation = z[i].max()
        reason = (
            f"{row.quantity:,} units, £{row.amount:,.2f}. Absolute log-scale z scores "
            f"{z[i, 0]:.1f} for units and {z[i, 1]:.1f} for value. "
            f"Isolation Forest score {anomaly[i]:.3f}."
        )
        results.append(_event(
            row.date, key, row.id, reason, max(anomaly[i], deviation / (deviation + 2))
        ))
    return results


def _daily_outliers(orders: pd.DataFrame, sales: pd.DataFrame) -> list[dict]:
    output = []
    daily = sales.groupby("date").amount.sum()
    # Compare matching weekdays where history permits. Missing trading days
    # are not treated as zeros when identifying unusually high daily revenue.
    if len(daily) >= 7:
        baseline = [daily] if len(daily) < 49 else [
            group for _, group in daily.groupby(daily.index.dayofweek) if len(group) >= 7
        ]
        for group in baseline:
            z = _robust_z(group.to_numpy())
            for i in np.flatnonzero(z >= 3.5):
                reason = (
                    f"Gross sales £{group.iloc[i]:,.2f} vs median £{group.median():,.2f} "
                    f"across {len(group)} comparable trading days. Robust z score {z[i]:.2f}."
                )
                output.append(_event(
                    group.index[i], "Sales spike", "All products", reason, z[i] / (z[i]+2)
                ))

    # Screening heuristic, not a test of causal effects. A transaction is a
    # cancellation if the importer classified it as such, excluding returns.
    sample = orders[orders.kind != "return"]
    if len(sample) >= 20:
        cancelled = sample.kind.eq("cancellation")
        p = float(cancelled.mean())
        counts = cancelled.groupby(sample.date).agg(["sum", "size"])
        tails = binom.sf(counts["sum"] - 1, counts["size"], p)
        for i in np.flatnonzero((counts["sum"].to_numpy() >= 3) & (tails < 0.01)):
            count, total = counts.iloc[i]
            reason = (
                f"{count} cancellations among {total} sale or cancellation invoices "
                f"vs {p:.1%} overall. Binomial upper tail {tails[i]:.2g}."
            )
            strength = -np.log10(max(float(tails[i]), 1e-12))
            output.append(_event(
                counts.index[i], "Cancellations", "All products", reason, strength / (strength+1)
            ))
    return output


def _inventory_outliers(db: Session, dataset: Dataset) -> list[dict]:
    days = (dataset.end_date - dataset.start_date).days + 1
    units = (
        select(Item.product_id, func.sum(Item.quantity).label("units"))
        .join(Tx, Item.transaction_id == Tx.id)
        .where(Tx.kind == "sale")
        .group_by(Item.product_id).subquery()
    )
    query = select(Inventory, units.c.units).join(units, Inventory.product_id == units.c.product_id)
    output = []
    for stock, quantity in db.execute(query):
        expected = float(quantity) / days * stock.lead_time
        if expected < 1:
            continue
        ratio = stock.on_hand / expected
        if ratio < 0.5 or ratio > 6:
            reason = (
                f"Simulated inventory of {stock.on_hand:,} units vs {expected:,.1f} expected "
                f"over {stock.lead_time} lead days at historical mean demand."
            )
            score = 1 - ratio if ratio < 1 else 1 - 3 / ratio
            output.append(_event(
                dataset.end_date, "Inventory", stock.product_id, reason, score
            ))
    return output


def _bulk_insert(db: Session, model, frame: pd.DataFrame):
    for i in range(0, len(frame), 5000):
        db.execute(insert(model), frame.iloc[i:i+5000].to_dict(orient="records"))


def refresh_insights(db: Session) -> None:
    """Rebuild derived analyses after ingestion. The caller owns commit/rollback."""
    db.flush()
    dataset = db.scalar(select(Dataset).order_by(Dataset.id.desc()).limit(1))
    if dataset is None:
        raise ValueError("Import a dataset before running intelligence.")
    for table in (Alert, Anomaly, BasketRule, CustomerSegment, InsightSnapshot):
        db.execute(delete(table))

    query = (
        select(Tx.id, Tx.date, Tx.customer_id, Tx.kind,
               func.sum(Item.quantity).label("quantity"), func.sum(Item.amount).label("amount"))
        .join(Item, Tx.id == Item.transaction_id)
        .group_by(Tx.id, Tx.date, Tx.customer_id, Tx.kind)
        .order_by(Tx.id)
    )
    orders = pd.read_sql(query, db.connection(), parse_dates=["date"])
    sales = orders[orders.kind == "sale"]
    profiles, customer_summary = customer_profiles(sales, dataset.end_date)
    _bulk_insert(db, CustomerSegment, profiles)

    query = (
        select(Item.transaction_id, Item.product_id)
        .join(Tx, Tx.id == Item.transaction_id)
        .where(Tx.kind == "sale")
    )
    rules, basket_summary = apriori_pairs(pd.read_sql(query, db.connection()))
    _bulk_insert(db, BasketRule, rules)

    anomalies = _invoice_outliers(sales) + _daily_outliers(orders, sales) + _inventory_outliers(db, dataset)
    if anomalies:
        db.execute(insert(Anomaly), anomalies)
        db.execute(insert(Alert).from_select(["anomaly_id"], select(Anomaly.id)))
    db.add(InsightSnapshot(
        dataset_id=dataset.id, customers=customer_summary, basket=basket_summary,
    ))
    db.flush()
