"""Authentication (Argon2id), bearer tokens and role-based access control."""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..models import AuthToken, User

# Argon2id with per-hash random salt (argon2-cffi default type is ID).
_ph = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)
ROLE_RANK = {"viewer": 0, "planner": 1, "admin": 2}


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return _ph.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < 8 or password.isalpha() or password.isdigit():
        raise HTTPException(400, "Password must be at least 8 characters and mix letters with digits/symbols")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    ttl = config.load_config()["limits"]["token_ttl_hours"]
    db.add(AuthToken(user_id=user.id, token_hash=_token_hash(token),
                     expires_at=datetime.utcnow() + timedelta(hours=ttl)))
    user.last_login = datetime.utcnow()
    db.commit()
    return token


def revoke_token(db: Session, token: str) -> None:
    rec = db.scalar(select(AuthToken).where(AuthToken.token_hash == _token_hash(token)))
    if rec:
        db.delete(rec)
        db.commit()


def _bearer(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return None


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _bearer(request)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    rec = db.scalar(select(AuthToken).where(AuthToken.token_hash == _token_hash(token)))
    if not rec or rec.expires_at < datetime.utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    user = db.get(User, rec.user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account disabled")
    return user


def require(role: str):
    def dep(user: User = Depends(current_user)) -> User:
        if ROLE_RANK.get(user.role, -1) < ROLE_RANK[role]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role '{role}'")
        return user
    return dep


viewer = require("viewer")
planner = require("planner")
admin = require("admin")


class RateLimiter:
    """Sliding-window limiter keyed by an arbitrary string."""

    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()
