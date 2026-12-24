# Learn RetailIQ by following one order

Start with the [installation guide](../README.md). Open the **RetailIQ folder** in VS Code and select `.venv\Scripts\python.exe` as the Python interpreter. Use the generated accounts from your local `.env`. Keep this file out of version control. If the workspace already contains UCI data, keep it. You can complete the exercises on either dataset.

A helpful question through every lesson is **what does one row represent?** One sale, one item in a sale and one day of sales all answer different questions.

## 1. Start both halves of the application

After initial installation, use two PowerShell terminals in the project root.

**API terminal**

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Browser application terminal**

```powershell
Set-Location frontend
npm.cmd run dev
```

Open [the dashboard](http://127.0.0.1:5173), [API health](http://127.0.0.1:8000/api/health) and [the API explorer](http://127.0.0.1:8000/api/docs). Log in as an analyst first. An admin can also replace the dataset and train models. Those operations have lasting effects. Use the test suite for destructive experiments.

Locate the source label, earliest date and latest date. Write these down. When the data ends in 2011, a forecast for the following month refers to January 2012.

**Checkpoint.** Explain to a classmate how a browser can connect to port 5173 while Python listens on port 8000. Check the `proxy` setting in [vite.config.ts](../frontend/vite.config.ts).

## 2. Learn the vocabulary with one small sale

Imagine an invoice containing two mugs at £8 each and one notebook at £5. A second invoice contains a single mug at £8. The same buyer placed both orders.

| Question | Answer | How to calculate |
| --- | ---: | --- |
| How many sale lines? | 3 | Two lines in the first invoice, one in the second |
| How many orders? | 2 | Count distinct sale invoices |
| How many units? | 4 | Add quantities |
| How much gross revenue? | £29 | £16 + £5 + £8 |
| How much per order? | £14.50 | £29 divided by two invoices |
| How many identified buyers? | 1 | Count unique customer IDs |

If an £8 cancellation arrives, gross revenue stays £29 and net revenue becomes £21. No cost data was given, so actual profit is unknown. These numbers are a hand calculation for practice.

Now select one product in Sales Analytics. An order containing that product is counted once. Revenue includes just the selected product's lines. Filtering to mugs in the example gives two orders and £24.

## 3. Trace the original data into tables

Open these files side by side.

1. [demo.py](../backend/app/demo.py) describes the eight source columns and the offline generator. A fixed seed makes the simulated example repeatable.
2. [ingest.py](../backend/app/ingest.py) reads a CSV or workbook, validates its fields, converts dates and numbers, applies quality rules and derives the transaction kind. Look for `_normalise`.
3. [models.py](../backend/app/models.py) defines database tables as Python classes. A primary key uniquely identifies one row. A foreign key ties it to a row in another table.
4. [datasets.py](../backend/app/datasets.py) orchestrates import, customer analysis, baskets, anomaly detection and eligible forecasting runs. A commit makes the rebuilt snapshot visible. A rollback abandons a failed database update.
5. [views.sql](../powerbi/views.sql) reshapes stored records for reporting. A view stores a query definition and presents its result like a table.

The `transaction_items` table contains quantities and money. The `transactions` table carries the invoice date, buyer, country and sale or credit classification. Joining the two adds invoice context to each line. Joining by customer instead would create many incorrect combinations.

**Exercise.** Read the tests in [test_ingest.py](../tests/test_ingest.py). Find one rule that rejects an invalid row and another that retains useful information. Predict what would happen if a buyer ID were missing.

## 4. Reconcile the dashboard with SQL

The following PowerShell block assumes the default SQLite setup, a migrated schema and a seeded dataset. It opens the database in read-only mode.

```powershell
@'
from pathlib import Path
import sqlite3
import pandas as pd

path = Path("data/retailiq.db").resolve()
with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
    numbers = pd.read_sql_query("""
        SELECT COUNT(*) AS lines,
               COUNT(DISTINCT transaction_id) AS orders,
               SUM(quantity) AS units, ROUND(SUM(amount), 2) AS revenue
        FROM v_retail_lines WHERE kind = 'sale'
    """, db)
    print(numbers.to_string(index=False))
    print(pd.read_sql_query("""
        SELECT product_id, product_name, ROUND(revenue,2) AS gross_gbp
        FROM v_product_performance ORDER BY revenue DESC, product_id LIMIT 5
    """, db).to_string(index=False))
'@ | .\.venv\Scripts\python.exe -
```

Compare with the **entire date range** and all countries and products. On the checked UCI import, the query returns 522,537 sale lines, 19,773 sale invoices, 5,561,384 units and £10,247,219.32 gross sales. A demo or uploaded file has its own totals.

Try counting the unique products in the first five invoices. Next, read the top-products-per-country query in [queries.sql](../powerbi/queries.sql). Explain why it groups before ranking. For extra practice, change the rank cutoff from five to three in a local copy.

## 5. Follow one number from SQL to React

Open your browser's network inspector on Sales Analytics. Change the country. Inspect the `/api/sales` request and response locally. Avoid sharing screenshots that expose tokens or customer details.

| Stage | Where to look | What to find |
| --- | --- | --- |
| Filter state | [Sales.tsx](../frontend/src/Sales.tsx) | A country or product selection changes a request parameter |
| Data fetching | [api.ts](../frontend/src/api.ts) | A query key identifies the requested scope and the authorization header carries the bearer token |
| Route registration | [main.py](../backend/app/main.py) | Each router is mounted with the API prefix |
| Authentication | [auth.py](../backend/app/auth.py) | Password verification, signed tokens and permissions |
| Arithmetic | [sales.py](../backend/app/sales.py) | Invoice aggregation and the `Totals` class |
| Rendering | [ui.tsx](../frontend/src/ui.tsx) | Shared table, chart and page controls |

React state stores a current selection. TypeScript describes the expected response shape for the developer. FastAPI and Pydantic validate incoming values at runtime. TanStack Query fetches and caches responses. Recharts draws chart marks from the returned numbers.

**Exercise.** Change only the trend interval. Explain why monthly and daily charts have different point counts but should agree on total gross revenue for the same filters. Do not sum daily customer counts to get unique buyers over a whole month.

## 6. Build a forecast in your head

Suppose the last seven days were 8, 9, 10, 8, 7, 13 and 15 units. A naive forecast uses 15 tomorrow. A weekly seasonal forecast uses 8. A seven-day mean forecasts 10. Which is best depends on unseen demand.

Open [forecast.py](../backend/app/forecast.py). In order, inspect `daily_demand`, `features`, `predict_path`, `experiment` and `train`.

- The target is fulfilled daily quantity. Features summarize only the preceding observations and known calendar.
- Two validation blocks compare models. A final test block measures how a locked selection performed. A refit on available data then supplies future estimates.
- MAE answers how many units off the daily forecast was on average. RMSE increases more for large misses. WAPE compares absolute error with total observed volume.
- The 7- and 30-day charts show prefixes of the 90-day path. A 28-day holdout cannot establish 90-day accuracy.
- A saved version links the model, evaluation, forecast dates and artifact. Retraining appends a new version for the same snapshot.

Use [the demand notebook](../notebooks/Demand_walkthrough.ipynb) and [the ML guide](ML_EXPLANATION.md) to inspect the held-out dates and compare the best simple baseline with the selected model.

**Exercise.** In [test_ml.py](../tests/test_ml.py), find the test changing only holdout values. Explain why selection should stay the same while the measured error can change.

## 7. Use a forecast to plan stock

Pick an item in Inventory Management. Record its demand source, on-hand count, lead time, safety stock, reorder point and recommended order. Keep units consistent. The service level in the API is a fraction, while an interface may display a percentage.

1. Double the lead time within the supported range. Compare expected demand before receipt and the safety buffer.
2. Raise the service level. More protection against uncertainty generally means more buffer.
3. Double the annual holding cost. A larger cost favors smaller economic order quantities.
4. Set a very low starting stock. Check whether unmet demand occurs before a new order arrives.

Open [inventory.py](../backend/app/inventory.py) and connect these observations to `recommendation` and `simulate`. The simulator compares one proposed purchase to no purchase. It places no real order. A unit sold today and a lost sale are different events, and the source observes only the former.

## 8. Study buyers, baskets and alerts

Use [the intelligence guide](INTELLIGENCE.md) for exact calculations. Work through these four tasks.

| Page | Try this | Explain it aloud |
| --- | --- | --- |
| Customer intelligence | Compare recency and spending across two groups. Inspect one cohort row. | Lower recency means a more recent purchase. A blank future month means no observation yet. |
| Market basket | Raise the confidence threshold and search for one product. | Explain why A → B and B → A can differ, even though their support is identical. |
| Anomaly detection | Filter observed order signals separately from inventory signals. | Explain why a large legitimate wholesale order might be flagged. Acknowledge only a case you have reviewed in a demo. |
| AI business assistant | Ask why sales decreased, then read the comparison dates and totals. | Check whether a decline occurred. Explain the difference between decomposing a revenue change and proving its cause. |

The implementation is split among [intelligence.py](../backend/app/intelligence.py), [insights_api.py](../backend/app/insights_api.py) and [assistant.py](../backend/app/assistant.py). Read the basket test before tackling the sparse matrix code. Its four invoices let you check every fraction by hand.

## 9. Explain BI and report exports

Download one sales report in CSV, Excel and PDF formats from Reports. Compare a date and its revenue across formats. Spreadsheet formats retain more fields. For any nonempty match, daily sales exports include zero-activity calendar dates. An empty selection produces a message instead of a file.

Open [the Power BI directory](../powerbi). Read the SQL views, then the Power Query transformations and DAX measures. Power Query prepares data when a report refreshes. DAX calculates values for the active selection. Model a single direction from dimensions to facts. Check total orders, revenue, buyer count and the dataset label against the original source before formatting visuals.

**Checkpoint.** Explain why multiplying each sale line by inventory on hand and summing would duplicate stock. Show a safer layout with separate facts for inventory and sales joined by a shared product dimension.

## 10. Practice testing and deployment

In a fresh PowerShell terminal at the project root, run the backend and frontend checks.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
Set-Location frontend
npm.cmd test
npm.cmd run build
```

The backend tests use temporary SQLite databases. [conftest.py](../tests/conftest.py) provides fixtures, including a test API client. Read a test in three parts. What data does it arrange? Which function or request does it execute? What must the result satisfy?

For a safe first change, use a new local Git branch and add a basket test where every invoice contains only one SKU. Predict the number of rules and check it. Run the targeted tests before the full suite.

```powershell
# From the project root
git switch -c practice/one-sku-test
.\.venv\Scripts\python.exe -m pytest tests/test_intelligence.py -q
git diff -- tests/test_intelligence.py
```

Read the Dockerfiles alongside [Compose](../docker-compose.yml). Trace the path from browser to web container to API and database. Compare it with the two local terminals. Understand why database data and model files must survive replacing application containers. A local container demonstration is different from operating a public service with monitoring, backups, access controls and tested recovery.

## Practice explaining the new decision tools

Follow the [decision support walkthrough](DECISION_SUPPORT.md) and reproduce the three examples. Check that the two revenue effects sum to the change in revenue. Change only the price with sensitivity set to zero, then set sensitivity to one and compare the number of units sold. Finally, compare the feature rankings for one forecast day with the rankings across 90 days. Be ready to explain why a high SHAP value does not prove a causal relationship.

## A three-minute project demonstration

- **First 30 seconds.** State the decision, data source and dates. Show which fields are simulated.
- **Next 45 seconds.** Filter one country or SKU, reconcile revenue with a query and point out a partial month.
- **Next minute.** Show the selected model, validation and test separation, simple baseline and one inventory simulation. Explain a limitation.
- **Next 30 seconds.** Choose an at-risk group or basket pair and propose a measured follow-up test.
- **Final 15 seconds.** Show one automated test and describe what you would improve before using real procurement decisions.

Finish with the [interview questions](INTERVIEW_QUESTIONS.md). Pick three questions at random and answer without opening the solution. Keep a short list of places where your explanation diverges from the implementation.
