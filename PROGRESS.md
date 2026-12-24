# RetailIQ build checklist

## Decision support update

- [x] Filter-aware revenue, unit sales, retention and repeat buyer explanations
- [x] Read-only comparisons for prices, demand and supplier delays
- [x] SHAP contributions for tree forecasts and direct baseline explanations
- [x] Verify numerical accuracy, API, client, both database engines and browser flows
- [x] Refresh [learning notes](docs/DECISION_SUPPORT.md), test evidence and local source archive

- [x] Inspect Windows, initialize isolated Python environment and Git
- [x] Plan architecture and interfaces
- [x] Validate UCI and demo ingestion, implement migrations and provenance
- [x] Compute sales analytics, reporting SQL and filters
- [x] Train, evaluate and persist time-series models and other analyses
- [x] Connect authenticated REST APIs, exports and the React application
- [x] Provide Power BI assets, deployment and Windows setup
- [x] Run database, API, model, frontend and browser checks
- [x] Review docs, measurements and release contents

The FastAPI service owns an active dataset in SQLite or PostgreSQL. Each import replaces facts and derived snapshots in one transaction, preserving its metadata. SQL powers the sales screens, and derived model snapshots support interactive analysis. Vite proxies /api locally. Docker uses nginx with the same paths. Files under models/ and data/raw/ are local runtime data.

## Verification checkpoint

The real UCI snapshot has 531,205 cleaned lines and four trained series. Both Chrome workflows passed with the compiled client on the UCI and simulated datasets. All 36 Pytest cases, ten component tests, SQLite and temporary PostgreSQL runs, and seven BI queries passed. Windows launchers were exercised in a separate demo install. The working SQLite database and model artifacts remain local. Full details and rerun commands are in [the verification record](docs/VERIFICATION.md).

## Local Windows launcher

- [x] Added `Start RetailIQ.cmd` and `scripts/launch.py` to serve the built dashboard and existing API on loopback. Tested `--check` with port 8765 available and with the port occupied. Both runs returned HTTP 200 for the API health check, HTML, JavaScript and CSS. Browser selection and fallback were tested using mocks.
- [ ] Verify the sign-in page in the user's Windows session. The in-app browser timed out when contacting a server inside the isolated command session. Start the launcher from File Explorer and keep its window open.

## External checks

- [ ] On a machine with Docker, exercise the actual Compose stack including PostgreSQL 17 and nginx.
- [ ] In Power BI Desktop, load the supplied extracts and validate DAX, M, relationships and report pages.
- [ ] If published by the owner, review the hosted CI run. No external publication has been performed.
