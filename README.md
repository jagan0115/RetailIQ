# RetailIQ – AI-Powered Retail & Supply Chain Intelligence Platform

RetailIQ connects invoice analysis to product-level planning. An analyst can trace a revenue change back to the orders, compare daily demand forecasts with simple baselines, and simulate the effect of placing a replenishment order. The project runs locally with SQLite or with PostgreSQL.

![Executive overview with the UCI dataset, revenue trend and market mix](docs/screenshots/overview.png)

[Forecast screen](docs/screenshots/forecast.png) · [Dark theme](docs/screenshots/dark.png) · [Mobile](docs/screenshots/mobile.png) · [Sign-in](docs/screenshots/login.png) · [Beginner guide](docs/BEGINNER_LEARNING_GUIDE.md)

## Business problem

A high-revenue product can be a poor candidate for automatic replenishment. A single bulk order can push it to the top of a ranking, while the typical day has few or no sales. RetailIQ separates the questions of sales performance, predictive reliability and replenishment cost. Compare the store forecast with product 47566 in the [evaluation table](#measured-forecast-results) for an example.

## Start on Windows

Open the project root in VS Code. Use 64-bit Python 3.13 and Node.js 24 with npm. Git is useful for recording changes. This path requires no Docker, paid service or database server.

**Install once on a fresh copy** in PowerShell.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Source uci
```

Use `-Source demo` for reproducible simulated transactions if the official download is unavailable. Package installation needs network access or a populated package cache. Setup creates a virtual environment, installs locked dependencies, generates private credentials, migrates the schema and seeds an empty database. It leaves existing data alone.

**Run after setup** by double-clicking `Start RetailIQ.cmd` in File Explorer. The launcher builds the client if needed, starts one local server, checks the API and dashboard, then opens Chrome or your default browser. Keep the window open. Use the address printed there, normally http://127.0.0.1:8765/. If that port is busy, the launcher picks a free one. Press Ctrl+C in the launcher window to stop. To check startup without opening a browser, run `& '.\Start RetailIQ.cmd' --check` in PowerShell.

**For development** use the two terminals below for live frontend changes. Rebuild with `npm run build --prefix frontend` to pick up edits in the one-window launcher.

**Terminal 1** starts the backend.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\backend.ps1
```

**Terminal 2** starts the client.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\frontend.ps1
```

Open [RetailIQ](http://127.0.0.1:5173) and use the generated login in the local `.env` file. Run this privately to display only the application accounts.

```powershell
Get-Content -LiteralPath .env | Select-String '^(ADMIN|ANALYST)_(EMAIL|PASSWORD)='
```

| Account | Password location | Permissions |
| --- | --- | --- |
| `admin@retailiq.local` | `ADMIN_PASSWORD` in .env | Analyst permissions, dataset replacement and retraining |
| `analyst@retailiq.local` | `ANALYST_PASSWORD` in .env | Explore data, ask questions, simulate, export and review alerts |

Passwords are random on first setup. Keep the original .env private and backed up. Editing it does not rotate an existing user's password. Press Ctrl+C in each terminal to stop.

**Docker alternative** uses PostgreSQL, a separate database volume and the default simulated demo. For UCI, set `SEED_SOURCE=uci` in .env before the first launch.

```powershell
python scripts/configure.py
docker compose up --build -d
```

Use [the container frontend](http://127.0.0.1:8080). See [deployment and migrations](docs/DEPLOYMENT.md) for local PostgreSQL, credential handling and replacement commands.

## What you can do

### Three questions to try

1. **What changed?** Open **Business insights → Show details** in Overview or Sales analytics. Compare order count and basket size effects and see how often prior customers returned. [Filtered-period comparison](docs/screenshots/insights.png)
2. **What if the supplier is late?** Open **Inventory → Simulate**. Change price, demand, price sensitivity and delivery delay. Compare 90-day revenue, contribution and units lost to stockouts against the original plan. [Scenario example](docs/screenshots/scenario.png)
3. **Why did the model predict that?** In **Demand forecasting → Forecast drivers**, choose a date for signed SHAP effects or **Across horizon** for average magnitude. Baselines show their calculation. [Forecast drivers](docs/screenshots/drivers.png)

See the [worked examples and assumptions](docs/DECISION_SUPPORT.md) for a walkthrough. All three tools work locally for analysts and admins.

### Workspace guide

| Workspace | Capabilities |
| --- | --- |
| Executive overview and Sales analytics | Gross and net sales, order value, units, unique buyers, repeat buyers, credits, growth, estimated gross profit, product and country rankings, invoice ledger, daily to monthly trends and an hourly heatmap. Date, country and SKU filters persist between these two pages. |
| Demand forecasting | Choose a series, inspect 7, 30 or 90 days, compare all five model families, review error bands and drift, retrain and inspect version history. |
| Inventory | Inspect ABC class, coverage, reorder point, EOQ, safety stock, turnover and estimated risk. Change assumptions and compare 90 days of stock with and without one purchase. |
| Customers | Explore identified buyers through RFM, scaled K-Means, elbow and silhouette diagnostics, segments, repeat behavior and monthly cohorts. |
| Market basket | Find two-item Apriori cross-sell rules. Filter by product, support, confidence and lift. |
| Anomaly detection | Review unusual quantities, order values, daily sales, cancellation concentrations and simulated inventory. Reviewers can acknowledge alerts. A flag is a prompt to investigate. |
| AI assistant | Ask about top products, sales changes, demand, low stock, customer risk and common pairs. A local intent router makes predefined queries and shows the source and dates. |
| Reports, datasets and settings | Download five report families as CSV, Excel or PDF. Import UCI, demo, CSV or XLSX. Review processing metadata and switch appearance. |

Press **Ctrl+K** to find a page or product. The overview starts with the latest 90 calendar days available. Click the date control and choose **All dates** to reproduce full-history figures. Modeling and customer, inventory, basket and anomaly views use the entire active snapshot.

## Data and provenance

The primary source is Daqing Chen (2015), [Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail), UCI Machine Learning Repository, [DOI 10.24432/C5BW33](https://doi.org/10.24432/C5BW33), distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The included BI extracts and screenshots are adaptations. Keep this attribution when redistributing them. The source contains historical UK non-store retail invoices from 1 December 2010 through 9 December 2011. The final month is partial.

| Type | Contents |
| --- | --- |
| Observed | Merchandise quantities, prices in GBP, dates, country and customer codes where provided. |
| Derived | Revenue, calendar features, customer profiles, forecasts, anomaly scores and basket rules. |
| Simulated | All stock balances, suppliers, warehouses, lead times, cost and service assumptions. Profit uses simulated unit costs. Demo mode also simulates every transaction. |

The verified UCI run removed 2,517 invalid rows, 2,930 non-merchandise rows and 5,257 duplicate rows from 541,909 inputs. Its **531,205 retained lines** yielded 19,773 sale invoices, 5,561,384 sold units, 4,334 identified buyers and £10,247,219.32 gross merchandise sales. Credits reduced this to £9,771,318.16. The importer classifies C-prefixed invoices as cancellations and other negative quantities as returns. There were 3,422 cancellation invoices and zero separately classified return invoices. Anonymous sales count toward revenue but never become one artificial customer. See the [import specification](database/SCHEMA.md).

Manual uploads use UTF-8 CSV or an XLSX first worksheet, up to 80 MiB, 600,000 lines and 32 columns. Include the fields below. Use ISO timestamps to avoid ambiguity. Blank customer codes are accepted.

```text
InvoiceNo,StockCode,Description,Quantity,InvoiceDate,UnitPrice,CustomerID,Country
```

**Importing replaces the current snapshot.** Users and source metadata remain. Old transaction details, alerts, acknowledgements, runs and logs leave the database on successful replacement. Back up the database and artifacts together if you need them. A failed refresh rolls back its SQL changes.

## Measured forecast results

The aggregate task used 374 calendar days. Two expanding validation windows began on 17 September and 15 October 2011. The lowest validation MAE selected the winner. The holdout below spans 12 November to 9 December 2011. MAE and RMSE are daily units. WAPE is an error percentage.

| Aggregate model | Validation MAE | Test MAE | Test RMSE | Test WAPE |
| --- | ---: | ---: | ---: | ---: |
| **Random Forest** | **6,757.70** | **6,482.16** | **13,197.65** | **23.84%** |
| Seasonal naïve | 7,712.52 | 7,766.86 | 14,163.26 | 28.56% |
| XGBoost | 7,948.69 | 7,175.87 | 13,735.32 | 26.39% |
| Moving average | 9,989.73 | 12,006.28 | 18,272.37 | 44.15% |
| Naïve | 11,255.20 | 11,989.86 | 18,321.83 | 44.09% |

| Pretrained SKU | Validation winner | Test MAE | Test RMSE | Test WAPE |
| --- | --- | ---: | ---: | ---: |
| 22423 | XGBoost | 25.59 | 34.35 | 63.18% |
| 85123A | Random Forest | 102.93 | 117.77 | 78.79% |
| 47566 | Naïve | 29.68 | 60.94 | 97.42% |

Automatic training covers the aggregate and three highest-revenue eligible products. A series requires at least 77 days. Admins can train additional SKUs. Remaining inventory rows use a labeled trailing-mean estimate. SKU forecasts were much less reliable than the aggregate. The 90-day projection extends beyond the test horizon. The error band is based on validation residuals, with no guaranteed future coverage. These results measure observed sales on one historical holdout. See [ML methods](docs/ML_EXPLANATION.md), the [walkthrough notebook](notebooks/Demand_walkthrough.ipynb) and [customer and anomaly methods](docs/INTELLIGENCE.md).

## Architecture

```mermaid
flowchart LR
    Files[UCI / CSV / XLSX / Demo] --> ETL[Pandas and NumPy]
    ETL --> DB[(PostgreSQL or SQLite)]
    DB <--> Models[scikit-learn / XGBoost / SciPy]
    Models --> Artifacts[Joblib artifacts]
    DB <--> API[FastAPI / SQLAlchemy]
    Client[React / TypeScript / Vite] <-->|REST and JWT| API
    API --> Reports[CSV / Excel / PDF]
    DB --> Views[SQL reporting views]
    Views --> BI[Power BI extracts]
```

The browser uses Tailwind CSS, Recharts, Lucide icons, Inter and TanStack Query. FastAPI uses Pydantic, Argon2id and JWT. Alembic installs normalized operational tables and four reporting views. The analytics star exposes a signed item fact with date, product, customer and source dimensions. Country belongs to the invoice. Inventory is a separate simulated snapshot. [Detailed architecture](docs/ARCHITECTURE.md)

```mermaid
erDiagram
    DATASETS ||--o{ TRANSACTIONS : sources
    DATES ||--o{ TRANSACTIONS : dates
    CUSTOMERS o|--o{ TRANSACTIONS : places
    TRANSACTIONS ||--|{ TRANSACTION_ITEMS : contains
    PRODUCTS ||--o{ TRANSACTION_ITEMS : identifies
    TRANSACTION_ITEMS ||--o| RETURNS_CANCELLATIONS : credits
    SUPPLIERS ||--o{ INVENTORY : supplies
    WAREHOUSES ||--o{ INVENTORY : stores
    PRODUCTS ||--|| INVENTORY : balances
    CUSTOMERS ||--o| CUSTOMER_SEGMENTS : profiles
    PRODUCTS o|--o{ FORECAST_RUNS : targets
    FORECAST_RUNS ||--|{ MODEL_EVALUATIONS : compares
    FORECAST_RUNS ||--|{ DEMAND_FORECASTS : predicts
    FORECAST_RUNS ||--o{ PREDICTION_LOGS : logs
    ANOMALIES ||--o| ALERTS : raises
    USERS o|--o{ ALERTS : reviews
```

[Full schema and ER diagram](database/SCHEMA.md) · [SQL walkthrough](docs/SQL_QUERIES.md) · [Power BI construction guide](powerbi/README.md)

## API quick reference

Visit [Swagger UI](http://127.0.0.1:8000/api/docs) or [OpenAPI JSON](http://127.0.0.1:8000/api/openapi.json). Submit email and password to `POST /api/auth/login`, then paste the returned `access_token` into **Authorize**. The browser handles this automatically. All paths below start with `/api`.

| Method and path | Behavior |
| --- | --- |
| GET /health, /auth/me, /catalog | Database ping, current role and active filter catalog. Health is public. |
| GET /sales, /orders | Optional start, end, country, product_id and interval. Sales includes period insights. Ledger supports q, page and size. |
| GET /forecast/explanation | Required run_id from the forecast response and optional horizon of 7, 30 or 90 days. Returns feature inputs and effects or a baseline rule. |
| GET /forecast, /models | Use product_id or `__all__`, and horizon 7, 30 or 90. Review recent runs. |
| POST /models/train | Admin retraining with product_id as a query parameter. |
| GET /inventory | Search q, status, page and page_size. |
| POST /inventory/simulate | Supply product_id and optional lead_time, on_hand, service_level, order_cost, holding_cost, price_change_pct, demand_change_pct, price_elasticity and supplier_delay_days. Service level uses a fraction. |
| GET /customers, /basket, /alerts | Paginated insight tables with q, page, size and endpoint-specific filters. |
| POST /alerts/{id}/acknowledge, /assistant | Record a review or post JSON containing a question. |
| GET /datasets | Latest 30 imports. |
| POST /datasets/uci, /datasets/demo, /datasets/upload | Admin import. Upload uses a multipart field called file. |
| GET /reports/{report}.{fmt} | sales, inventory, customers, evaluation or forecast with csv, xlsx or pdf. Sales accepts scope filters. |

## Project map

```text
RetailIQ/
  backend/       FastAPI app, Alembic migrations and Python dependency lock
  frontend/      React client, component tests, Chrome workflow and npm lock
  database/      Schema notes and PostgreSQL initialization
  data/          Ignored local database and raw workbook cache
  models/        Ignored local versioned joblib files
  notebooks/     Reproducible forecasting walkthrough
  powerbi/       SQL, DAX, Power Query, nine CSV extracts and checks
  tests/         Isolated database, API, ingestion and ML tests
  scripts/       Credentials generator, Windows setup and launchers
  docs/          Learning material, architecture, deployment and screenshots
  .github/       Windows and Compose CI definitions
  docker-compose.yml
  PROGRESS.md
```

## Testing

Run these commands at the project root after setup. Browser tests compile the frontend and create a temporary database with generated accounts on a free loopback port. They exercise destructive actions only on that isolated snapshot. Windows tests use installed Chrome by default. Set `$env:SMOKE_CHANNEL='msedge'` for Edge.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini check
.\.venv\Scripts\python.exe powerbi/check.py
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run smoke
```

To repeat the browser run on UCI and regenerate screenshots, set `$env:SMOKE_UCI='1'` and `$env:CAPTURE='1'` before the smoke command. See [verification notes](docs/VERIFICATION.md) for measured results and coverage limits.

## Learning and presentation

- [Project explanation and demo route](docs/PROJECT_EXPLANATION.md)
- [Beginner learning guide](docs/BEGINNER_LEARNING_GUIDE.md)
- [Interview and viva questions](docs/INTERVIEW_QUESTIONS.md)
- [Resume bullet options](docs/RESUME_DESCRIPTION.md)

## Publish your own repository

Create an empty repository under your account. From a Git checkout with a local commit, inspect the files, add the remote and push when ready. Replace YOUR-USERNAME in the URL.

```powershell
git status --short
git ls-files
git remote add origin https://github.com/YOUR-USERNAME/RetailIQ.git
git push -u origin main
```

For a source ZIP, initialize Git first with `git init -b main`, `git add .` and `git commit -m "Build RetailIQ"`. Keep .env, account credentials, private uploads, runtime databases and model artifacts out of the repository. Choose code licensing terms before public distribution and preserve the UCI dataset attribution.

## Limitations and next improvements

Use a single API worker. Imports and training run synchronously, and on-disk model artifacts need an explicit retention policy. The app serves one shared dataset. The supply scenario assumes fixed lead time, independent daily demand errors and one order. The assistant handles predefined intents. The BI kit requires Desktop assembly. The next engineering steps are background jobs, artifact retention, tenant isolation, calibrated horizon-specific uncertainty and longer rolling backtests with stock availability and promotion data.
