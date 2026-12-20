# RetailIQ build checklist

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

The real UCI snapshot has 531,205 cleaned lines and four trained series. Both Chrome workflows passed with the compiled client on the UCI and simulated datasets. The 26 Pytest cases, six component tests, SQLite and temporary PostgreSQL runs, and seven BI queries passed. Windows launchers were exercised in a separate demo install. The working SQLite database and model artifacts remain local. Full details and rerun commands are in [the verification record](docs/VERIFICATION.md).

## External checks

- [ ] On a machine with Docker, exercise the actual Compose stack including PostgreSQL 17 and nginx.
- [ ] In Power BI Desktop, load the supplied extracts and validate DAX, M, relationships and report pages.
- [ ] If published by the owner, review the hosted CI run. No external publication has been performed.
