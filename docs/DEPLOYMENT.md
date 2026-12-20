# Running RetailIQ

These paths all start in the project root. Local development defaults to SQLite. Docker uses its own PostgreSQL volume. They do not share data.

## Windows with VS Code

Use 64-bit Python 3.13, Node.js 24 with npm, and PowerShell 5.1 or newer. Check `python --version` and `node --version` in the integrated terminal. If importing XGBoost on a fresh Windows install gives a missing runtime DLL error, see the [XGBoost Windows prerequisite](https://xgboost.readthedocs.io/en/stable/install.html).

1. Open the RetailIQ folder in VS Code. Run setup once in PowerShell.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Source uci
   ```

   Use `-Source demo` instead for deterministic simulated transactions with no dataset download. Both modes need package registry access or cached dependencies during installation. Setup creates a project-local virtual environment, installs the pinned Python and npm packages, creates local credentials, migrates the schema and fits the initial models. Rerunning setup preserves an existing snapshot. If the official download failed, rerun with `-Source demo`.

2. Start the API in the first terminal.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\backend.ps1
   ```

3. Start Vite in a second terminal, leaving the first running.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\frontend.ps1
   ```

4. Visit [the web application](http://127.0.0.1:5173). Use the email and password next to `ADMIN_` or `ANALYST_` in your local `.env` file. Open it privately and keep it out of screen recordings. Use the admin role for imports and retraining. The [health check](http://127.0.0.1:8000/api/health) verifies a database connection. [Interactive API docs](http://127.0.0.1:8000/api/docs) provide endpoint schemas.

Press Ctrl+C in each terminal to stop. These commands run the included local scripts under a per-process execution policy. They do not change the machine-wide setting. The scripts call `.venv\Scripts\python.exe` directly, so virtual environment activation is optional. For editor tooling, select that interpreter in VS Code.

### Updating or changing the local dataset

An administrator can change the dataset from Datasets. To perform the same operation from the terminal, first stop the API and back up the database and artifacts. **Replacement discards the active transaction snapshot and its derived records, including acknowledgements and training history.** Historical import metadata and users are preserved.

```powershell
$env:PYTHONPATH = "backend"
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m app.seed --source uci --replace
```

Omit `--replace` to seed only when empty. Supplying `-Replace` to setup has the same replacement effect. The UCI loader verifies the cached workbook before reuse. A source change does not relabel synthetic supply chain records as observed.

## Existing PostgreSQL instance

Create an empty database and a dedicated owner who can create tables and views there. Put a SQLAlchemy connection URL in the root `.env` as shown in [.env.example](../.env.example). URL-encode reserved characters in the password. If PostgreSQL is remote, follow its operator's TLS requirements. Never commit the filled file. Run setup and start the same two local services. Setting a URL selects the new database. SQLite data is not copied. An unreachable configured database causes a connection error so you can fix it without accidentally starting a different dataset.

Useful migration checks from the root include

```powershell
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini current
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini check
```

## Docker Compose with PostgreSQL

Use Docker Desktop in Linux container mode with Compose v2. The Docker build uses the [CPU distribution of XGBoost](https://pypi.org/project/xgboost-cpu/3.2.0/) at the same version as the Python lock. The standard target is Linux x86-64.

```powershell
python scripts/configure.py
docker compose config --quiet
docker compose up --build -d
docker compose ps -a
```

The generator leaves any existing `.env` intact. If you previously copied the example file by hand, supply all the blank settings with unique random values. Use a JWT key of at least 32 characters and distinct accounts with passwords of at least 12 characters. Compose defaults to demo data on the first launch. To start with UCI, put `SEED_SOURCE=uci` in `.env` before the first launch.

Open [the nginx application](http://127.0.0.1:8080/) or [the API docs](http://127.0.0.1:8080/api/docs). No database or backend port is exposed to the host.

| Service | Responsibility |
| --- | --- |
| db | PostgreSQL 17 with a named data volume. The initial SQL gives the app role ownership of the retailiq database and removes password login for the cluster administrator. Use the local socket inside the container for cluster administration. |
| bootstrap | Runs migrations and seeds an empty database after the DB accepts TCP connections. An exit code of zero is expected. This is the only application service that receives bootstrap login passwords. |
| backend | Runs one FastAPI worker with read-only code, temporary upload space, and persistent model and data volumes. |
| frontend | Serves the compiled React application and proxies /api/ to the backend. Only host loopback port 8080 is published. |

Inspect startup and stop the stack while retaining the named volumes.

```powershell
docker compose logs --tail 80 bootstrap backend frontend
docker compose exec db psql -U retailiq -d retailiq -c "SELECT count(*) FROM transactions"
docker compose down
```

Avoid removing volumes unless intentionally retiring the database and model files. Changing bootstrap passwords in the environment after first launch does not change existing password hashes or PostgreSQL roles. A dataset replacement can be done from the admin UI. Keep the API stopped when manually migrating or seeding an existing database.

## Verification and operational boundaries

- The [checks workflow](../.github/workflows/checks.yml) runs SQLite setup, Pytest, component tests and a production frontend build on Windows, then independently exercises the Compose stack on Linux. A workflow file is not evidence of a completed hosted run.
- Database backups and model artifacts belong together. For local SQLite, stop both processes before copying `data/retailiq.db`, `models/` and the private configuration to protected storage. With PostgreSQL, take a database dump and a matching model volume backup. Test restoration before relying on backups.
- One application process serializes imports and retraining. Both are synchronous. The web proxy allows long requests and limits request bodies to 81 MiB including multipart framing. The service enforces an 80 MiB file limit. For larger operations, move training and ingestion to coordinated jobs before increasing worker count.
- The local stack is designed for development and portfolio demonstrations. Before exposing it publicly, provide TLS, private ingress controls, managed secrets and rotation, a more restricted runtime-only database role, centralized monitoring and rate limits, controlled exports, and a tested recovery procedure. Review uploads for confidential data. No external deployment is required here.
