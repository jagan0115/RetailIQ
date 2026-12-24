# Verification record

The local build was exercised on Windows with Python 3.13.7, Node.js 24.19.0 and npm 11.17.0. Repeat the checks from the repository root. The tests use disposable data. The checked-in reporting samples describe the cleaned UCI release.

| Check | Observed outcome |
| --- | --- |
| Python dependencies | `pip check` found no broken requirements. |
| Backend | 36 Pytest cases passed. One third-party Starlette warning concerned the deprecated AnyIO BlockingPortal import. |
| React | Ten Vitest tests passed, including percentage points, local and horizon effects, rule explanations and price scenarios. |
| Production bundle | TypeScript checking and the Vite production build passed. |
| Browser | Both Playwright workflows passed in Chrome using UCI. Both passed again using the simulated demo. |
| Local setup | Windows PowerShell 5.1 installed from local package caches into an isolated copy, seeded the demo, and launched FastAPI and Vite. Health, login and a seven-day forecast worked through the development setup. A repeat seed without the replacement flag preserved the snapshot. |
| SQLite | The active UCI database passed the integrity check and had zero foreign-key violations. Alembic was at revision 0002 and detected no pending changes. The API returned 21 documented paths. |
| PostgreSQL | A temporary PostgreSQL 19.0 instance on Windows passed migrations up and down, schema comparison, demo training, seven SQL examples, authentication, core GET checks, four insight metrics, pricing and lead-time scenarios and explanations for all four trained series. The server was stopped. |
| Report formats | All 15 combinations of five reports and three formats were requested in API tests. CSV and XLSX checks included headers, counts and formula safety. PDF checks covered response headers and file structure. |
| Power BI inputs | Nine regenerated extracts reconciled. Seven analytical queries ran on SQLite and PostgreSQL. The optional 531,205-row line export passed dimension key checks. |

## Decision support verification

The first workflow expands and closes business insights, changes filters and checks the last day of a 90-day forecast. It expands all 13 features and switches between one day and horizon-wide effects. The UCI run also selects XGBoost for SKU 22423 and the naive rule for 47566. Both datasets exercise a 10% price increase, a 32% demand change, elasticity of 1 and five extra days of lead time, check the resulting 1.2 demand multiplier, and reset the form. The tests check mobile width at 390 pixels. The second workflow verifies the missing-history message on a short upload.

A read-only check on the local UCI snapshot reproduced four 90-day prediction paths. Across all 270 tree-model days the maximum difference between SHAP sums and stored predictions was 0.00006038 units. The other 90 days used the naive rule. The forest test independently enumerates all possible feature orderings for small trees. Separate cases check all three baseline rules and HTTP 409 on mismatched predictions.

The local launcher passed `--check` for the API, database connection, HTML and compiled JS and CSS. The Chrome tests used isolated automated browser sessions. Opening a personal interactive Chrome window from the restricted command environment remains unverified.

## Exact commands

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini current
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe powerbi/check.py
& '.\Start RetailIQ.cmd' --check
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run smoke
```

To repeat the UCI browser checks, including the desktop and mobile screenshots, run the following in PowerShell. The first invocation needs the original workbook or access to the official UCI archive. Both smoke modes use a new temporary SQLite database and random credentials.

```powershell
$env:SMOKE_UCI = "1"
$env:CAPTURE = "1"
npm.cmd --prefix frontend run smoke
Remove-Item Env:SMOKE_UCI, Env:CAPTURE
```

Run `powerbi/check.py --database` against the official snapshot to compare the packaged CSVs with your active database. If working with another source, follow the [local export procedure](../powerbi/README.md) and use `--local --database` to match the active data.

## Browser evidence

The first test signs in, visits all twelve pages, filters sales, reads the order ledger, switches forecast horizon, retrains a model, changes the opening stock, simulates an order, opens cohorts and association rules, acknowledges an alert, asks a sales question, downloads CSV, searches across pages and signs out at a 390-pixel viewport. The second cancels one upload, replaces the disposable database with a two-order CSV, verifies £84 revenue and checks that short history produces no invented forecast. It also checks retained import metadata.

The [screenshots](screenshots) come from an isolated UCI run of the production frontend using the real FastAPI service. No generated credentials appear in the images.

## Scope of the evidence

Docker was absent. Native PostgreSQL testing used version 19.0 while Compose targets version 17. The configuration was parsed, but container builds and the hosted GitHub Actions workflow have not been exercised here. Power BI Desktop was unavailable. The Power Query, DAX, relationships and page layouts require Desktop verification. No PBIX was produced. This verification covers the specified workflows, not concurrent load, penetration testing, every browser or real-world procurement outcomes.
