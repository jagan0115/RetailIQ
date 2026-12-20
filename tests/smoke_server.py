"""Launch the real API on an isolated database. Never modify a user's working data."""
from pathlib import Path
import os
import sys
import secrets
import socket
import threading
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
import uvicorn
from fastapi.staticfiles import StaticFiles


def serve(root, tmp):
    sys.path.insert(0, str(root / "backend"))
    os.environ.update(
        DATABASE_URL="sqlite:///" + str(tmp / "smoke.db"),
        MODEL_DIR=str(tmp / "models"),
        ADMIN_EMAIL="admin@retailiq.local", ANALYST_EMAIL="analyst@retailiq.local",
        ADMIN_PASSWORD=os.environ["SMOKE_PASSWORD"], ANALYST_PASSWORD=secrets.token_hex(18),
        JWT_SECRET=secrets.token_hex(32), PYTHON_DOTENV_DISABLED="1",
    )
    from app.main import app
    from app.db import SessionLocal, engine
    from app.datasets import load
    from app.auth import provision

    command.upgrade(Config(str(root / "backend/alembic.ini")), "head")
    with SessionLocal.begin() as db:
        provision(db)
        load(db, "uci" if os.getenv("SMOKE_UCI") == "1" else "demo")
    # Serve the compiled client and the real API from a free loopback port.
    # The owning Playwright process closes its input pipe on teardown.
    app.mount("/", StaticFiles(directory=root / "frontend/dist", html=True))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    def stop_on_close():
        sys.stdin.read()
        server.should_exit = True

    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            print(f"SMOKE_URL=http://127.0.0.1:{sock.getsockname()[1]}", flush=True)
            threading.Thread(target=stop_on_close, daemon=True).start()
            server.run(sockets=[sock])
    finally:
        engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        serve(Path(__file__).resolve().parents[1], Path(folder))
