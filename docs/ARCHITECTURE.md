# Architecture and operating boundaries

RetailIQ runs one FastAPI process against one SQL database. This keeps the application practical on a student laptop. Fitting and import share a process lock. Reads use synchronous SQLAlchemy sessions on the FastAPI thread pool. More API workers would each get their own lock, so scale writes through a database lock or job worker first.

```mermaid
flowchart LR
    A[React and Recharts] --> B{Local Vite or nginx}
    B -->|/api| C[FastAPI]
    C --> D[Argon2 and JWT]
    C --> E[SQLAlchemy services]
    E --> F[(SQLite or PostgreSQL)]
    G[UCI / CSV / XLSX / demo] --> H[Validate and normalize]
    H --> E
    E --> I[Forecast and insight jobs]
    I --> F
    I --> J[Versioned joblib files]
    F --> K[Reporting views]
    K --> L[CSV extracts and Power BI]
    E --> M[CSV, Excel and PDF]
```

## Code tour

| Responsibility | Entry points | Design choice |
| --- | --- | --- |
| Presentation | [main.tsx](../frontend/src/main.tsx), [ui.tsx](../frontend/src/ui.tsx), [style.css](../frontend/src/style.css) | Hash routes, keyboard search, local appearance settings and accessible dialogs. Shared tables scroll horizontally at narrow widths. |
| Requests | [api.ts](../frontend/src/api.ts) | A shared fetch function injects the bearer token and reacts to expiration. React Query caches a path plus its complete filter string. |
| HTTP | [main.py](../backend/app/main.py), [auth.py](../backend/app/auth.py) | Pydantic checks inputs, the user dependency resolves current privileges, and exception handlers hide internal exceptions. |
| Persistence | [db.py](../backend/app/db.py), [migrations](../backend/alembic/versions) | PostgreSQL via psycopg or SQLite with foreign keys. SQLAlchemy creates parameterized queries. Alembic owns schema changes. |
| Imports | [datasets.py](../backend/app/datasets.py), [ingest.py](../backend/app/ingest.py) | Validate before replacement. The importer stages normalized facts, simulated inventory, insights and eligible forecasts in one transaction. |
| Analysis | [sales.py](../backend/app/sales.py), [intelligence.py](../backend/app/intelligence.py), [forecast.py](../backend/app/forecast.py), [inventory.py](../backend/app/inventory.py) | Sales respond to filters. Costly clustering, pair mining and forecasting are persisted on refresh. Inventory scenarios are calculated on request. |
| Delivery | [assistant.py](../backend/app/assistant.py), [reports.py](../backend/app/reports.py), [Power BI](../powerbi/README.md) | The local assistant invokes predefined queries. The report service reads selected records. Power BI reads refreshed extracts. |

## What happens on a request

1. The browser posts login credentials. Argon2id verifies the password hash. The server issues a four-hour signed token containing a user ID and audience. The frontend stores the token for the tab session.
2. A sales request includes ISO dates and optional country and product. Filtering happens before aggregation. The query groups lines by invoice so two matching items do not count as two customers or orders.
3. The service computes an equal-length prior period and calendar buckets. Daily comparison points shift by the window length before grouping. The first and last buckets can be partial. Growth is unavailable if history is incomplete or the denominator is zero.
4. The UI formats the returned metrics. PDF and spreadsheet exports repeat the same invoice query. For sales exports, one row represents one day. Totals such as distinct customers and repeat rate must be recalculated at the desired grain.
5. A training request writes the experiment, scores, forecast rows and relative artifact name, then commits. Predictions are read from stored points. A training artifact never needs to be deserialized for a dashboard read.

## Snapshot lifecycle

- A successful replacement retains users and import metadata. The active facts, inventory, alerts, acknowledgements, experiments, forecast points and prediction logs are replaced. This is a single-store analysis workspace.
- The SQL transaction protects against partially published imports. Files have a separate lifecycle. Artifacts use random version IDs and atomic file replacement. An aborted job can leave an unreferenced file. Keep versioned backups of the database and models together. Review unused files against `forecast_runs.artifact` before manual removal.
- UCI downloads are checksum-pinned. User file names become metadata only. Temporary server-chosen paths separate the upload from the live database. Reader limits cap size, decompression, rows and columns. Input is UTF-8 CSV or the first XLSX worksheet.
- Inventory scenarios are ephemeral. An alert acknowledgement is persisted with user ID and time. Forecast reads log predictions when the write lock is free. The assistant answers from registered functions and never executes user-provided SQL.

## Deployment boundaries

The supplied setup supports a trusted local workspace. Before exposing it outside that setting, add TLS termination, managed secrets, session revocation, shared login throttling, durable background jobs, centralized audit logging, backups with restore tests, and a retention policy. Separate tenants would need dataset ownership and row-level controls. The current role system grants all logged-in users visibility into the same active dataset. See [deployment](DEPLOYMENT.md) and [schema](../database/SCHEMA.md).
