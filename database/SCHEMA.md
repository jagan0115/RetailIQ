# RetailIQ database and import contract

The application serves **one active snapshot**. Every import inserts a `datasets` record and replaces the sales, supply, forecasting and insight tables in foreign-key order. The caller commits after refreshing the analytics. On failure the database transaction rolls back. User accounts and import metadata survive a successful replacement. Model runs, prediction logs, acknowledgments and evaluations belong to the old snapshot and leave the active database when it changes. Local artifact files are outside the SQL transaction. Archive any files and database history needed for a long-term audit before replacing data.

The schema separates invoice headers and lines to avoid repeating customer, country and timestamp. The [reporting views](../powerbi/views.sql) expose an analytical star at line grain, with invoice details projected onto each line. Product, date, customer and source are conformed dimensions. Country remains on the event, so a buyer who relocates does not rewrite historical sales. Inventory has a separate grain of one simulated point-in-time balance per SKU.

## Entities and keys

```mermaid
erDiagram
    DATASETS ||--o{ TRANSACTIONS : sources
    DATES ||--o{ TRANSACTIONS : calendar
    CUSTOMERS o|--o{ TRANSACTIONS : places
    TRANSACTIONS ||--|{ TRANSACTION_ITEMS : contains
    PRODUCTS ||--o{ TRANSACTION_ITEMS : sold
    TRANSACTION_ITEMS ||--o| RETURNS_CANCELLATIONS : reverses
    PRODUCTS ||--|| INVENTORY : stocks
    SUPPLIERS ||--o{ INVENTORY : supplies
    WAREHOUSES ||--o{ INVENTORY : stores
    CUSTOMERS ||--o| CUSTOMER_SEGMENTS : profiles
    PRODUCTS ||--o{ BASKET_RULES : antecedent
    PRODUCTS ||--o{ BASKET_RULES : consequent
    DATASETS ||--o| INSIGHT_SNAPSHOTS : summarises
    DATASETS ||--o{ FORECAST_RUNS : trains
    PRODUCTS o|--o{ FORECAST_RUNS : targets
    FORECAST_RUNS ||--|{ MODEL_EVALUATIONS : compares
    FORECAST_RUNS ||--|{ DEMAND_FORECASTS : generates
    FORECAST_RUNS ||--o{ PREDICTION_LOGS : serves
    ANOMALIES ||--o| ALERTS : raises
    USERS o|--o{ ALERTS : acknowledges
    DATASETS {
        int id PK
        string source
        string kind
        date start_date
        date end_date
        json metadata_json
    }
    TRANSACTIONS {
        string id PK
        string invoice_no
        int dataset_id FK
        string customer_id FK
        date date FK
        datetime timestamp
        string country
        string kind
    }
    TRANSACTION_ITEMS {
        int id PK
        string transaction_id FK
        string product_id FK
        int quantity
        float unit_price
        float amount
    }
    INVENTORY {
        string product_id PK,FK
        int supplier_id FK
        int warehouse_id FK
        string origin
        int on_hand
        float unit_cost
        int lead_time
    }
    FORECAST_RUNS {
        string id PK
        string product_id FK
        int dataset_id FK
        string model
        datetime trained_at
    }
```

| Table | Grain and interpretation |
| --- | --- |
| `datasets` | One successful import. Kind is `uci`, `upload` or `demo`. JSON stores row reconciliation, SHA-256 for files, GBP, source class of stock data and pipeline version. The greatest ID identifies the active snapshot. |
| `dates` | Every calendar date in the active inclusive range. Monday starts both the week and weekday index 0. Quarter is a calendar quarter. |
| `customers`, `products` | Text IDs preserve leading zeros supplied as text. Product name is the latest cleaned description. The source contains no age, gender or verified demographics. |
| `transactions` | One normalized invoice and event kind. Search and aggregations use invoice, customer/date, country/date and kind/date indexes. |
| `transaction_items` | One surviving line. Positive quantity and amount for every kind. Product and transaction FKs are indexed. |
| `returns_cancellations` | Only reversed items, keyed by item ID. The reason records the classification rule. No assumed original invoice. |
| `inventory`, `suppliers`, `warehouses` | Simulated SKU balance and assumptions in GBP, days and service fractions. Positive costs and lead times, nonnegative stock and a service level strictly between zero and one. |
| `customer_segments`, `basket_rules` | Latest RFM features and cluster per identified buyer, and directional product pairs keyed by both SKUs. |
| `insight_snapshots` | Per-dataset JSON summaries of clustering diagnostics, cohort activity and basket statistics. |
| `anomalies`, `alerts` | Flagged event, day or SKU with score in [0,1] and explanation. Alert has a unique anomaly and optional user acknowledgment. The subject may span different grain types. |
| `forecast_runs` | One immutable run version per training invocation for a SKU or the entire store (NULL product). Includes relative artifact path, model and diagnostics. |
| `model_evaluations`, `demand_forecasts`, `prediction_logs` | Per-run candidate, dated forecast point and served horizon respectively. Run/model and run/day combinations are unique. |
| `users` | Unique login email, encoded password hash, role restricted to admin or analyst. Never exported. |

## Source, transformations and checks

**Official transactions.** Daqing Chen (2015), [Online Retail](https://doi.org/10.24432/C5BW33), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [dataset page](https://archive.ics.uci.edu/dataset/352/online+retail) describes sterling prices and prefix C for cancellations. The importer fetches the public ZIP over HTTPS, reads only the named workbook and verifies its SHA-256 before caching it. The known release has digest `43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d`. New workbook bytes require review.

**Uploads.** Supply a UTF-8 comma-separated file or XLSX with headers on row one of the first worksheet. Up to 80 MiB, 600,000 data rows and 32 columns are accepted. Use ordinary values or cached formula results. The importer does not evaluate formulas. The accelerated reader is reserved for the known workbook. Other XLSX inputs are size-checked and read in streaming mode. Use ISO 8601 dates for unambiguous input. Ambiguous slash dates use month first. Timezone-aware input is converted to UTC. Naive invoice times retain their wall-clock values. Every uploaded file is labelled user-supplied. Its authenticity cannot be inferred.

```csv
InvoiceNo,StockCode,Description,Quantity,InvoiceDate,UnitPrice,CustomerID,Country
1001,0108,Blue cup,2,2025-11-11 09:30,4.25,0018,United Kingdom
C1002,0108,Blue cup,-1,2025-11-12 10:15,4.25,0018,United Kingdom
```

The example rows are illustrative. Case, spaces, hyphens and underscores in headers are ignored. `Invoice` and `Price` are accepted aliases. Additional columns are ignored. All eight named columns are required, including `CustomerID` even when its cells are blank.

1. Strip surrounding whitespace, remove Excel's integer decimal suffix and uppercase invoice IDs. Preserve SKU case. Missing country becomes `Unknown`, missing description uses the SKU and missing customer remains SQL NULL. Anonymous purchases count toward revenue and orders but cannot support retention analysis.
2. Exclude rows with missing keys, control characters, unusable dates outside 1990–2100, non-integer or zero quantity, absolute quantity above 1,000,000, a reserved `__all__` SKU or a non-positive or excessively large unit price. Bound text lengths to the column definitions. Prices are rounded to four decimals.
3. On the official release only, remove non-merchandise codes `POST`, `DOT`, `M`, `C2`, `D`, `S`, `BANK CHARGES`, `AMAZONFEE`, `CRUK`, `PADS`, `B` and `GIFT_0001_*`. A manually converted CSV lacks the official checksum and therefore retains any such rows. Exclude these before uploading a converted CSV if exact cross-file parity matters.
4. Deduplicate on all eight normalized fields. This assumes identical repeated lines are accidental. Distinct quantities or timestamps survive. If an invoice and kind has conflicting customer or country fields, reject the file. Use the earliest timestamp within each invoice and kind. Retain a separate `:RETURN` header for a mixed sale and return invoice.
5. Classify C-prefixed credits as cancellations, remaining negative quantities as returns and remaining lines as sales. A C-prefixed event may represent a physical return, but the source does not distinguish these. Store positive magnitudes. Compute gross only from sales and net by subtracting both credit classes. RetailIQ uses floating-point analytics with four-decimal line amounts and display rounding. Use a fixed-decimal ledger for accounting.
6. Insert facts through parameterized SQLAlchemy statements, writing transaction items in batches of 10,000 lines. The materialized calendar fills gaps for time-series analysis. Review [ingest.py](../backend/app/ingest.py) for bounds and cleanup and [demo.py](../backend/app/demo.py) for the deterministic offline generator.

The official import reconciled 541,909 source rows. It removed 2,517 invalid rows, 2,930 non-merchandise rows and 5,257 duplicates. The remaining **531,205** include 522,537 sale lines and 8,668 cancellation lines. No separate non-C returns survived. A total of 131,549 retained lines lack a customer ID. The last month covers only 1–9 December 2011.

**Simulated inputs.** Demo invoices use seed 73. Independently, every import generates inventory with seed 2025, five demonstration suppliers and three depots. For each sorted SKU, draw a unit-cost fraction from 45–78% of its median line price, with a £0.01 floor. Annual holding cost per unit is 22% of that simulated cost with the same floor. Draw 4–18 lead days, £15–75 per order and one opening coverage factor from 0, 4, 7, 11, 18, 25, 37, 60 or 120 days. Multiply the factor by average daily sale units over the latest 60 calendar days or the available shorter range, then round. The service target is 95%. These values support scenario analysis only. Estimated gross profit omits returns, taxes, delivery and operating expenses.

## Migration workflow

Run these in PowerShell at the repository root after installing dependencies. Configuration comes from `app.config` and `DATABASE_URL`. The default database is SQLite.

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head
.\.venv\Scripts\alembic.exe -c backend/alembic.ini current
.\.venv\Scripts\alembic.exe -c backend/alembic.ini check
```

Revision `0001` freezes the tables, keys and indexes. Revision `0002` installs the line, daily, product and cohort views. For new schema revisions, use `revision --autogenerate -m "describe change"`, review the SQL and update views explicitly when needed. Downgrade to base drops application tables. Run downgrade tests against an isolated database only.
