# A practical SQL walkthrough

Start from [the data model](../database/SCHEMA.md). The four [reporting views](../powerbi/views.sql) are installed by Alembic at revision 0002. The seven statements in [queries.sql](../powerbi/queries.sql) run independently on SQLite and use SQL syntax shared with PostgreSQL. They are read-only. Run them against an already seeded database.

For an automated check, follow [the export and reconciliation steps](../powerbi/README.md#refresh-or-inspect-the-included-files). On the included UCI data the seven queries yield 227 market leaders, 374 calendar days, 91 cohort-month observations, 3,921 classified SKUs, four trained series, 13 calendar months and 4,713 directional recommendations. These counts depend on the snapshot and its trained models.

## Run the examples in VS Code

Open PowerShell at the repository root. This command runs each numbered statement using SQLAlchemy with the same database settings as the application and prints just the first three rows of each result. The included script has one statement per semicolon and contains no semicolons inside strings.

```powershell
$env:PYTHONPATH = "backend"
@'
from pathlib import Path
from sqlalchemy import text
from app.db import SessionLocal

with SessionLocal() as db:
    for index, sql in enumerate(Path("powerbi/queries.sql").read_text(encoding="utf-8").split(";"), 1):
        if sql.strip():
            print(index, db.execute(text(sql)).mappings().fetchmany(3))
'@ | .\.venv\Scripts\python.exe -
```

## Choose the correct grain

| Business question | Query | Key idea |
| --- | --- | --- |
| Which products lead each country? | 1 | Aggregate sale lines, then use `DENSE_RANK` within each country. A fifth-place tie may return six rows. Divide by market sales before limiting to leaders. |
| Is revenue rising over a full week? | 2 | Read the zero-filled date spine. `LAG` counts rows, so absent days must appear explicitly. Suppress incomplete seven-day totals and use `NULLIF` for zero denominators. |
| How many buyers returned? | 3 | Deduplicate customer-month events in `v_monthly_cohorts`. Assign the first observed month with a windowed minimum. Include a row for every observed month following that cohort. |
| Which SKUs drive sales? | 4 | Compute the fraction of cumulative sales *before* the current row. The item crossing 80% remains in A. Include a SKU tie breaker. |
| Which forecast should the dashboard serve? | 5 | Rank versions within every product, including the NULL aggregate series, then sum only the selected run's predictions. WAPE is recorded in percentage points. |
| Are credits unusual? | 6 | Count invoice headers once. Line-level counts would overweight large baskets. A zero observed return rate does not establish absence of returned goods. |
| Which complements should be tested? | 7 | Require at least 20 shared baskets and lift above one before ranking directional confidence. This is an exploratory screen. Recommendations require experimental validation. |

## Validate your reasoning

First run a control query. The daily view sums header counts and line amounts after deduplication.

```sql
SELECT SUM(orders) AS paid_orders,
       SUM(units) AS units,
       SUM(revenue) AS gross_sales,
       SUM(net_revenue) AS after_credits
FROM v_daily_sales;
```

The included official snapshot has 19,773 paid invoices, 5,561,384 units, £10,247,219.32 gross and £9,771,318.16 after credits. Compare these totals with `Markets.csv` and `Products.csv`. Product order counts are **not additive** because one invoice can contain multiple products.

The next query demonstrates safe drill-down. Bind the country and both inclusive endpoints using the driver.

```python
from datetime import date
from sqlalchemy import text
from app.db import SessionLocal

sql = text("""
    SELECT t.date, COUNT(DISTINCT t.id) AS paid_orders, SUM(i.amount) AS gross_sales
    FROM transactions t JOIN transaction_items i ON i.transaction_id = t.id
    WHERE t.kind = 'sale' AND t.country = :country
      AND t.date BETWEEN :first_day AND :last_day
    GROUP BY t.date ORDER BY t.date
""")
with SessionLocal() as db:
    rows = db.execute(sql, {
        "country": "France", "first_day": date(2011, 10, 1), "last_day": date(2011, 10, 31)
    }).mappings().all()
    print(rows[:3])
```

Use `EXPLAIN QUERY PLAN` before a SELECT in SQLite or `EXPLAIN` on PostgreSQL. For this example, inspect `ix_tx_country_day` and the transaction-item foreign-key index. The optimizer may choose a different access path based on the filter's selectivity. Wrapping the indexed date in a conversion function can prevent a range seek. Compare query plans before changing indexes.

## Interview exercise

For the December 2010 cohort, 323 of 884 first observed buyers were active in January 2011. Compute retention as 323 divided by 884, or 36.54%. If combining cohorts at age one, sum active counts and divide by the sum of their cohort sizes. An arithmetic average gives a small group as much influence as a large one. A cohort whose age-one month falls beyond 9 December 2011 contributes no observation.
