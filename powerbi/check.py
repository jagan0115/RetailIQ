"""Reconcile report extracts before loading them in Power BI Desktop.

The bundled CSV checks need only standard Python. With --database, execute
the seven read-only reporting examples on the matching migrated snapshot.
"""
import argparse
import csv
from collections import defaultdict
from datetime import date, timedelta
from math import fsum, isclose
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def read(directory, name):
    with (directory / f"{name}.csv").open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def total(rows, field):
    return fsum(float(row[field]) for row in rows)


def near(a, b):
    # Exports round to six decimals. Reconcile currency within one penny.
    return isclose(float(a), float(b), rel_tol=1e-12, abs_tol=.01)


def validate(directory):
    source, = read(directory, "Dataset")
    first = date.fromisoformat(source["start_date"])
    last = date.fromisoformat(source["end_date"])
    daily = read(directory, "Daily")
    dates = [date.fromisoformat(r["date"]) for r in daily]
    require(dates == [first + timedelta(i) for i in range((last - first).days + 1)],
            "Daily must cover every date exactly once in ascending order.")

    products, inventory = read(directory, "Products"), read(directory, "Inventory")
    keys = {p["sku_key"]: p["product_id"] for p in products}
    require(len(products) == len(keys) == len(inventory)
            and keys == {r["sku_key"]: r["product_id"] for r in inventory},
            "Inventory and product keys do not match one to one.")
    require(all(r["origin"] == "simulated" for r in inventory),
            "Every stock balance must be labelled simulated.")
    markets = read(directory, "Markets")
    for field in ("units", "revenue", "net_revenue", "estimated_profit",
                  "orders", "returns", "cancellations"):
        value = total(daily, field)
        require(near(value, total(markets, field)), f"Market totals disagree on {field}.")
        if field in products[0]:
            require(near(value, total(products, field)), f"SKU totals disagree on {field}.")

    customers, cohorts = read(directory, "Customers"), read(directory, "Cohorts")
    buyers = len({r["buyer_key"] for r in customers})
    joined = sum(int(r["active_customers"]) for r in cohorts if r["age_months"] == "0")
    require(joined == buyers == len(customers), "Check buyer keys and cohort membership.")
    for row in cohorts:
        size, active = int(row["cohort_size"]), int(row["active_customers"])
        require(0 <= active <= size and (row["age_months"] != "0" or active == size),
                "Invalid cohort size or retention.")

    series = defaultdict(list)
    for table in ("StoreForecast", "Forecast"):
        for point in read(directory, table):
            sku = point["product_id"]
            if table == "Forecast":
                require(keys.get(point["sku_key"]) == sku, "Forecast SKU key mismatch.")
            else:
                require(sku == "__all__", "Invalid store-level series.")
            require(0 <= float(point["lower"]) <= float(point["units"]) <= float(point["upper"]),
                    "Invalid forecast interval.")
            series[sku].append(point)
    future = [(last + timedelta(i)).isoformat() for i in range(1, 91)]
    for sku, path in series.items():
        require([r["date"] for r in path] == future, f"Missing or duplicate date for {sku}.")
    print(f"{source['source']} | {first} to {last} | {len(products):,} SKUs | {buyers:,} buyers")
    print(f"Gross GBP {total(daily, 'revenue'):,.2f} | Net GBP {total(daily, 'net_revenue'):,.2f}"
          f" | {total(daily, 'orders'):,.0f} paid invoices | {len(series)} trained series")
    return daily, {r["product_id"]: r["abc"] for r in inventory}, cohorts, series


def compare_database(daily, classes, cohorts, series):
    from sqlalchemy import text
    from app.db import SessionLocal

    statements = [s for s in (HERE / "queries.sql").read_text(encoding="utf-8").split(";")
                  if s.strip()]
    with SessionLocal() as db:
        if db.get_bind().dialect.name == "sqlite":
            db.execute(text("PRAGMA query_only=ON"))
            db.execute(text("BEGIN"))
        else:
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        results = [db.execute(text(s)).mappings().all() for s in statements]
    leaders, rolling, retained, abc, forecasts, credits, rules = results
    require(all(1 <= row["position_in_country"] <= 5 for row in leaders), "Invalid market rank.")
    require(len(rolling) == len(daily), "Wrong number of historical dates.")
    for row, day in zip(rolling, daily):
        require(str(row["date"]) == day["date"] and near(row["revenue"], day["revenue"]),
                "Daily revenue or dates differ from the database.")
    require([(str(r["cohort"]), r["age_months"], r["active_customers"]) for r in retained]
            == [(r["cohort"], int(r["age_months"]), int(r["active_customers"])) for r in cohorts],
            "Cohort counts differ from the database.")
    require({r["product_id"]: r["abc"] for r in abc} == classes, "ABC classification differs.")
    require(len(forecasts) == len(series), "Wrong number of forecast series.")
    for row in forecasts:
        points = series[row["product_id"] or "__all__"]
        for days, field in [(7, "next_seven_days"), (30, "next_thirty_days"), (90, "next_ninety_days")]:
            require(near(total(points[:days], "units"), row[field]), "Forecast totals differ.")
    require(all(0 <= row["return_rate"] + row["cancellation_rate"] <= 1 for row in credits),
            "Invalid monthly reversal rate.")
    require(all(r["pair_count"] >= 20 and r["lift"] > 1 for r in rules), "Invalid cross-sell rule.")
    print("Seven SQL examples passed. Row counts:", [len(rows) for rows in results])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="Check local/ instead of sample/.")
    parser.add_argument("--database", action="store_true", help="Also compare with the live database.")
    args = parser.parse_args()
    tables = validate(HERE / ("local" if args.local else "sample"))
    if args.database:
        compare_database(*tables)
    print("Reconciliation passed.")
