"""Export the active, migrated snapshot. Run from the project root with PYTHONPATH=backend."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select, text

from app.db import SessionLocal
from app.forecast import ALL, forecast_report
from app.ingest import UCI_SHA256
from app.inventory import inventory_report
from app.models import Dataset


HERE = Path(__file__).resolve().parent
MARKETS = """
SELECT date, country,
       COUNT(DISTINCT CASE WHEN kind = 'sale' THEN transaction_id END) AS orders,
       SUM(CASE WHEN kind = 'sale' THEN quantity ELSE 0 END) AS units,
       SUM(CASE WHEN kind = 'sale' THEN amount ELSE 0 END) AS revenue,
       SUM(net_amount) AS net_revenue,
       SUM(CASE WHEN kind = 'sale' THEN amount - quantity * simulated_unit_cost
           ELSE 0 END) AS estimated_profit,
       COUNT(DISTINCT CASE WHEN kind = 'cancellation' THEN transaction_id END) AS cancellations,
       COUNT(DISTINCT CASE WHEN kind = 'return' THEN transaction_id END) AS returns
FROM v_retail_lines
GROUP BY date, country ORDER BY date, country
"""


def clean(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value  # Protect people opening a CSV in a spreadsheet.
    if isinstance(value, float):
        return round(value, 6)
    return value


def write(path, table, fields, rows):
    count = 0
    with (path / f"{table}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields)
        for row in rows:
            writer.writerow([clean(row[field]) for field in fields])
            count += 1
    print(f"{table:<16}{count:>10,} rows")


def extract(db, dest, dataset, include_lines):
    def query(name, sql):
        rows = db.execute(text(sql)).mappings()
        write(dest, name, list(rows.keys()), rows)

    write(dest, "Dataset",
          ["kind", "source", "start_date", "end_date", "rows", "supply", "file_sha256"],
          [{"kind": dataset.kind, "source": dataset.source,
            "start_date": dataset.start_date, "end_date": dataset.end_date, "rows": dataset.row_count,
            "supply": "simulated", "file_sha256": dataset.metadata_json.get("file_sha256")}])
    query("Daily", "SELECT * FROM v_daily_sales ORDER BY date")
    query("Markets", MARKETS)
    query("Cohorts", "SELECT * FROM v_monthly_cohorts ORDER BY cohort, age_months")

    # Power BI text keys can collapse distinct codes such as 'a1' and 'A1'.
    # Use the same numeric dictionary for every extract in this refresh.
    products = db.execute(text("SELECT * FROM v_product_performance ORDER BY product_id")).mappings().all()
    sku = {p["product_id"]: i for i, p in enumerate(products, 1)}
    write(dest, "Products", ["sku_key", *products[0].keys()],
          ({"sku_key": sku[p["product_id"]], **p} for p in products))

    customers = db.execute(text("""
        SELECT customer_id, segment, recency, frequency, monetary
        FROM customer_segments ORDER BY customer_id
    """)).mappings()
    customer_fields = ["buyer_key", *customers.keys()]
    buyers = {}

    def buyer_rows():
        for i, row in enumerate(customers, 1):
            buyers[row["customer_id"]] = i
            yield {"buyer_key": i, **row}

    write(dest, "Customers", customer_fields, buyer_rows())
    sources = db.execute(text("""
        SELECT i.product_id, s.name AS supplier, w.name AS warehouse
        FROM inventory i JOIN suppliers s ON i.supplier_id = s.id
        JOIN warehouses w ON i.warehouse_id = w.id
    """)).mappings()
    locations = {r["product_id"]: r for r in sources}
    stock = inventory_report(db)
    stock_fields = ["sku_key", "supplier", "warehouse", *stock[0].keys()]
    write(dest, "Inventory", stock_fields, (
        {"sku_key": sku[row["product_id"]], **locations[row["product_id"]], **row}
        for row in stock
    ))
    # UUIDs vary between training runs. Keep the exported rows in business order.
    paths = sorted(forecast_report(db), key=lambda p: (p["product_id"], p["date"]))
    fields = ["product_id", "model", "date", "units", "lower", "upper"]
    write(dest, "Forecast", ["sku_key", *fields], (
        {"sku_key": sku[p["product_id"]], **p} for p in paths if p["product_id"] != ALL
    ))
    write(dest, "StoreForecast", fields, (p for p in paths if p["product_id"] == ALL))
    if include_lines:
        lines = db.execute(text("SELECT * FROM v_retail_lines ORDER BY item_id")).mappings()
        write(dest, "Lines", ["sku_key", "buyer_key", *lines.keys()], (
            {"sku_key": sku[line["product_id"]], "buyer_key": buyers.get(line["customer_id"]), **line}
            for line in lines
        ))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--lines", action="store_true", help="Also write full fact data to local/Lines.csv")
    cli.add_argument("--sample", action="store_true", help="Rebuild the checked-in official UCI sample")
    args = cli.parse_args()
    if args.lines and args.sample:
        cli.error("Full transaction exports are local only. Omit --sample.")
    target = HERE / ("sample" if args.sample else "local")
    target.mkdir(exist_ok=True)
    with SessionLocal() as db, TemporaryDirectory(dir=target) as tmp:
        if db.get_bind().dialect.name == "sqlite":
            db.execute(text("PRAGMA query_only=ON"))
            db.execute(text("BEGIN"))
        else:
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        ds = db.scalar(select(Dataset).order_by(Dataset.id.desc()).limit(1))
        if ds is None:
            cli.error("Import a dataset before running the exporter.")
        if args.sample and (ds.kind != "uci" or ds.metadata_json.get("file_sha256") != UCI_SHA256):
            cli.error("Only the official UCI release may be used for sample/.")
        extract(db, Path(tmp), ds, args.lines)
        for file in Path(tmp).glob("*.csv"):
            file.replace(target / file.name)
        if not args.sample and not args.lines and (target / "Lines.csv").exists():
            print("Lines.csv was not refreshed. Re-export with --lines before using that table.")
        print(f"Exported to {target}")


if __name__ == "__main__":
    main()
