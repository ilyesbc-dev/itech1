"""Authentication, users, integrity verification and security audit."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from .. import models as m
from .. import schemas as sc
from .. import serializers as ser
from ..database import get_db
from ..services import integrity
from ..services.audit import audit
from ..services.auth import (admin, current_user, hash_password, issue_token, limiter, revoke_token,
                             validate_password_strength, verify_password, viewer)
from ..services.security_audit import run_audit

router = APIRouter(prefix="/api", tags=["security"])
LOCK_AFTER = 5
LOCK_MINUTES = 10


@router.post("/auth/login")
def login(body: sc.LoginIn, request: Request, db: Session = Depends(get_db)):
    lim = config.load_config()["limits"]["login_attempts_per_minute"]
    ip = request.client.host if request.client else "local"
    if not limiter.allow(f"login:{ip}:{body.username.lower()}", lim):
        integrity.security_event("warning", "login_rate_limited", {"username": body.username[:60]})
        raise HTTPException(429, "Too many login attempts, wait a minute")
    user = db.scalar(select(m.User).where(m.User.username == body.username))
    if user and user.locked_until and user.locked_until > datetime.utcnow():
        raise HTTPException(423, "Account temporarily locked after repeated failures")
    if not user or not user.is_active or not verify_password(user.password_hash, body.password):
        if user:
            user.failed_attempts += 1
            if user.failed_attempts >= LOCK_AFTER:
                user.locked_until = datetime.utcnow() + timedelta(minutes=LOCK_MINUTES)
                user.failed_attempts = 0
            db.commit()
        integrity.security_event("warning", "login_failed", {"username": body.username[:60]})
        raise HTTPException(401, "Invalid username or password")
    user.failed_attempts = 0
    user.locked_until = None
    token = issue_token(db, user)
    integrity.security_event("info", "login", {"username": user.username})
    return {"token": token, "user": ser.user(user)}


@router.post("/auth/logout")
def logout(request: Request, db: Session = Depends(get_db), user=Depends(current_user)):
    token = request.headers.get("authorization", "")[7:]
    revoke_token(db, token)
    return {"ok": True}


@router.get("/auth/me")
def me(user=Depends(current_user)):
    return ser.user(user)


@router.post("/auth/password")
def change_password(body: sc.PasswordIn, db: Session = Depends(get_db), user=Depends(current_user)):
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(403, "Current password incorrect")
    validate_password_strength(body.new_password)
    u = db.get(m.User, user.id)
    u.password_hash = hash_password(body.new_password)
    audit(db, user, "change_password", "user", user.id)
    db.commit()
    integrity.security_event("info", "password_changed", {"username": user.username})
    return {"ok": True}


@router.get("/users")
def list_users(db: Session = Depends(get_db), user=Depends(admin)):
    return [ser.user(u) for u in db.scalars(select(m.User).order_by(m.User.username))]


@router.post("/users")
def create_user(body: sc.UserIn, db: Session = Depends(get_db), user=Depends(admin)):
    if not body.password:
        raise HTTPException(422, "Password required")
    validate_password_strength(body.password)
    if db.scalar(select(m.User).where(m.User.username == body.username)):
        raise HTTPException(409, "Username already exists")
    u = m.User(username=body.username, full_name=body.full_name, role=body.role, is_active=body.is_active,
               password_hash=hash_password(body.password))
    db.add(u)
    audit(db, user, "create", "user", body.username, {"role": body.role})
    db.commit()
    return ser.user(u)


@router.put("/users/{uid}")
def update_user(uid: int, body: sc.UserIn, db: Session = Depends(get_db), user=Depends(admin)):
    u = db.get(m.User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == user.id and (body.role != "admin" or not body.is_active):
        raise HTTPException(409, "You cannot demote or disable your own account")
    u.full_name, u.role, u.is_active = body.full_name, body.role, body.is_active
    if body.password:
        validate_password_strength(body.password)
        u.password_hash = hash_password(body.password)
    audit(db, user, "update", "user", uid, {"role": body.role, "active": body.is_active})
    db.commit()
    return ser.user(u)


@router.get("/security/integrity")
def integrity_status(user=Depends(viewer)):
    return integrity.status()


@router.post("/security/integrity/verify")
def integrity_verify(user=Depends(viewer)):
    return integrity.verify_now()


@router.post("/security/integrity/reseal")
def integrity_reseal(body: sc.ResealIn, user=Depends(admin)):
    return integrity.reseal(user.username, body.note)


@router.post("/security/verify-document")
async def verify_document(file: UploadFile = File(...), user=Depends(viewer)):
    data = await file.read(config.load_config()["limits"]["max_upload_bytes"] + 1)
    if len(data) > config.load_config()["limits"]["max_upload_bytes"]:
        raise HTTPException(413, "File too large")
    return integrity.verify_document(data)


@router.get("/security/events")
def security_events(user=Depends(admin)):
    return integrity.read_security_log(300)


@router.get("/security/audit")
def security_audit(user=Depends(admin)):
    return run_audit()
