"""File-backed, isolated sessions so individual FastAPI requests can commit safely."""
import os
from secrets import token_hex

os.environ["JWT_SECRET"] = token_hex(32)
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app import forecast
from app.auth import hasher
from app.db import get_db
from app.demo import generate_demo
from app.ingest import ingest
from app.main import app
from app.models import Base, User


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(forecast, "MODEL_DIR", tmp_path / "models")
    engine = create_engine(f"sqlite:///{tmp_path/'test.db'}", connect_args={"check_same_thread":False})
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


@pytest.fixture(scope="session")
def demo_frame():
    return generate_demo()


@pytest.fixture()
def demo_db(db, demo_frame):
    ingest(db, demo_frame.copy(), source="pytest", kind="demo")
    db.commit()
    return db


@pytest.fixture()
def http(demo_db):
    def override():
        with Session(demo_db.get_bind(), expire_on_commit=False) as db:
            yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def signed(http, db, role):
    pwd = token_hex(18)
    email = f"{role}@example.test"
    db.add(User(email=email, role=role, password_hash=hasher.hash(pwd)))
    db.commit()
    auth = http.post("/api/auth/login",json={"email":email,"password":pwd})
    assert auth.status_code == 200, auth.text
    http.headers["Authorization"] = "Bearer " + auth.json()["access_token"]
    return http


@pytest.fixture()
def client(http, demo_db):
    return signed(http, demo_db, "admin")


@pytest.fixture()
def analyst_client(http, demo_db):
    return signed(http, demo_db, "analyst")
