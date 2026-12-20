"""Short lived bearer tokens. Role and identity are loaded on every request."""
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import User

router = APIRouter(prefix="/auth", tags=["Accounts"])
hasher = PasswordHasher()
dummy_hash = hasher.hash(os.urandom(24))
bearer = HTTPBearer(auto_error=False)
attempts = defaultdict(deque)
guard = Lock()


def signing_key():
    key = os.environ.get("JWT_SECRET", "")
    if len(key) < 32:
        raise RuntimeError("Set a unique JWT_SECRET (32+ characters) with scripts/configure.py.")
    return key


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=256)


class Profile(BaseModel):
    email: str
    role: Literal["admin", "analyst"]


class Token(Profile):
    access_token: str
    token_type: str = "bearer"


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    error = HTTPException(401, "Please sign in again.", headers={"WWW-Authenticate":"Bearer"})
    if not credentials:
        raise error
    try:
        claims = jwt.decode(credentials.credentials, signing_key(), algorithms=["HS256"],
                            audience="retailiq", options={"require":["sub","exp","iat"]})
        user = db.get(User, int(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise error from None
    if user is None:
        raise error
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


@router.post("/login")
def login(body: Credentials, request: Request, db: Session = Depends(get_db)) -> Token:
    email = body.email.strip().lower()
    origin = request.client.host if request.client else "local"
    with guard:
        recent = attempts[origin]
        now = time.monotonic()
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= 15:
            raise HTTPException(429, "Too many attempts. Try again in a minute.")
        recent.append(now)
    user = db.scalar(select(User).where(User.email == email))
    try:
        hasher.verify(user.password_hash if user else dummy_hash, body.password.get_secret_value())
    except VerificationError:
        raise HTTPException(401, "Incorrect email or password.") from None
    if user is None:
        raise HTTPException(401, "Incorrect email or password.")
    with guard:
        attempts.pop(origin, None)
    issued = datetime.now(timezone.utc)
    token = jwt.encode({"sub":str(user.id), "iat":issued, "exp":issued + timedelta(hours=4),
                        "aud":"retailiq"}, signing_key(), algorithm="HS256")
    return Token(email=user.email, role=user.role, access_token=token)


@router.get("/me")
def profile(user: User = Depends(current_user)) -> Profile:
    return Profile(email=user.email, role=user.role)


def provision(db: Session):
    for role in ("admin", "analyst"):
        email = os.environ[f"{role.upper()}_EMAIL"].lower()
        secret = os.environ[f"{role.upper()}_PASSWORD"]
        if len(secret) < 12:
            raise ValueError("Bootstrap passwords must have at least 12 characters.")
        if not db.scalar(select(User).where(User.email == email)):
            db.add(User(email=email, password_hash=hasher.hash(secret), role=role))
    db.flush()
