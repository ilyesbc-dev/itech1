"""SHA-256 integrity protection for the database, configuration and exports.

Design (avoids false tampering alerts during legitimate SQLite writes):

* The database runs in rollback-journal mode with synchronous=FULL, so after
  every COMMIT the main file contains the complete state.
* Before the first write of a transaction the manifest is marked ``dirty``.
  After COMMIT the database is re-hashed while a SHARED lock is held (no other
  writer can change the file mid-hash) and the manifest is re-sealed ``clean``.
* At startup:
    - clean manifest + matching hash            -> OK
    - clean manifest + mismatching hash          -> TAMPERING (critical), sensitive
                                                   operations are blocked until an
                                                   administrator reviews and re-seals.
    - dirty manifest (crash between write & seal) or a hot journal -> warning
      "unclean shutdown"; also requires explicit administrator acknowledgement.
* The manifest itself is authenticated with HMAC-SHA256 using a local key
  (0600 permissions), so an attacker cannot simply recompute and rewrite it.
* Failed checks are never silently overwritten: only ``reseal(acknowledged=True)``
  by an administrator does that, and it is logged.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from .. import config

log = logging.getLogger("slotify.security")
_lock = threading.RLock()
_state = {"status": "unknown", "issues": [], "checked_at": None, "dirty": False}

MANIFEST_NAME = "manifest.json"
KEY_NAME = "manifest.key"


def _manifest_path() -> Path:
    return config.SECURITY_DIR / MANIFEST_NAME


def _key_path() -> Path:
    return config.SECURITY_DIR / KEY_NAME


def _security_log_path() -> Path:
    return config.SECURITY_DIR / "security.log"


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _key() -> bytes:
    p = _key_path()
    if not p.exists():
        config.SECURITY_DIR.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(secrets.token_bytes(32))
    return p.read_bytes()


def _sign(payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(_key(), body, hashlib.sha256).hexdigest()


def security_event(severity: str, event: str, details: dict | None = None) -> None:
    """Append to the security log file (never includes secrets)."""
    line = json.dumps({"ts": datetime.utcnow().isoformat(timespec="seconds"),
                       "severity": severity, "event": event, "details": details or {}})
    try:
        with open(_security_log_path(), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    getattr(log, "warning" if severity != "info" else "info")("%s %s", event, details or "")


def read_security_log(limit: int = 200) -> list[dict]:
    p = _security_log_path()
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return list(reversed(out))


def load_manifest() -> dict | None:
    p = _manifest_path()
    if not p.exists():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {"_invalid": True}
    sig = doc.pop("signature", "")
    if not hmac.compare_digest(sig, _sign(doc)):
        return {"_invalid": True}
    return doc


def _write_manifest(doc: dict) -> None:
    doc = dict(doc)
    doc["updated_at"] = datetime.utcnow().isoformat(timespec="seconds")
    doc["signature"] = _sign({k: v for k, v in doc.items() if k != "signature"})
    p = _manifest_path()
    tmp = p.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def _empty_manifest() -> dict:
    return {"version": 1, "state": "clean", "files": {}, "exports": {}}


def _sidecars(db: Path) -> dict:
    out = {}
    for suffix in ("-journal", "-wal"):
        p = db.with_name(db.name + suffix)
        if p.exists() and p.stat().st_size > 0:
            out[suffix] = p.stat().st_size
    return out


def _hash_db_consistent(db: Path) -> str:
    """Hash the database while holding a SHARED lock so no writer can commit mid-hash."""
    if not db.exists():
        return ""
    conn = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=15)
    try:
        conn.execute("BEGIN")
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()  # acquire SHARED lock
        return sha256_file(db)
    finally:
        conn.rollback()
        conn.close()


def _tracked_files() -> dict[str, Path]:
    return {"config/slotify.json": config.CONFIG_FILE}


def mark_dirty() -> None:
    """Called before a write transaction reaches disk."""
    with _lock:
        if _state.get("dirty"):
            return
        _state["dirty"] = True
        if _state["status"] in ("tampered", "unclean"):
            return  # never overwrite a failed check
        m = load_manifest()
        if m and not m.get("_invalid"):
            m["state"] = "dirty"
            _write_manifest(m)


def seal_database() -> None:
    """Re-hash the database after a legitimate commit."""
    with _lock:
        if _state["status"] in ("tampered", "unclean"):
            _state["dirty"] = False
            return  # integrity failure pending administrator review
        m = load_manifest()
        if not m or m.get("_invalid"):
            return
        m["files"]["database"] = _hash_db_consistent(config.DB_PATH)
        for name, path in _tracked_files().items():
            if path.exists():
                m["files"][name] = sha256_file(path)
        _drop_stale(m)
        m["state"] = "clean"
        _write_manifest(m)
        _state["dirty"] = False


def seal_database_async() -> None:
    # Commits happen on request threads; sealing synchronously keeps ordering simple
    # and costs only a few milliseconds on a demo-sized database.
    try:
        seal_database()
    except Exception as exc:  # pragma: no cover - defensive
        security_event("warning", "seal_failed", {"error": type(exc).__name__})


def initialize_or_verify() -> dict:
    """Run at startup, before the API accepts requests."""
    with _lock:
        m = load_manifest()
        db = config.DB_PATH
        issues: list[dict] = []
        if m is None:
            m = _empty_manifest()
            _write_manifest(m)
            seal_database_initial(m)
            security_event("info", "manifest_created", {})
            return _set_state("ok", [])
        if m.get("_invalid"):
            issues.append({"file": "manifest", "problem": "Manifest signature invalid or file corrupted"})
            security_event("critical", "manifest_signature_invalid", {})
            return _set_state("tampered", issues)
        side = _sidecars(db)
        if m.get("state") == "dirty" or side:
            issues.append({"file": "database", "problem": "Unclean shutdown: a write was not sealed",
                           "sidecars": side})
            security_event("warning", "unclean_shutdown", {"sidecars": side})
            return _set_state("unclean", issues)
        expected = m.get("files", {})
        actual_db = sha256_file(db) if db.exists() else ""
        if expected.get("database") and expected["database"] != actual_db:
            issues.append({"file": "database", "problem": "SHA-256 mismatch (modified outside Slotify)",
                           "expected": expected["database"][:16], "actual": actual_db[:16]})
        for name, path in _tracked_files().items():
            if name in expected and path.exists() and sha256_file(path) != expected[name]:
                issues.append({"file": name, "problem": "SHA-256 mismatch"})
        if issues:
            security_event("critical", "integrity_violation", {"issues": issues})
            return _set_state("tampered", issues)
        security_event("info", "integrity_verified", {})
        return _set_state("ok", [])


def _drop_stale(m: dict) -> None:
    """Forget entries of files that are no longer tracked (e.g. renamed from the previous product name)."""
    keep = {"database", *_tracked_files()}
    for k in [k for k in m.get("files", {}) if k not in keep]:
        m["files"].pop(k)


def seal_database_initial(m: dict) -> None:
    if config.DB_PATH.exists():
        m["files"]["database"] = _hash_db_consistent(config.DB_PATH)
    for name, path in _tracked_files().items():
        if path.exists():
            m["files"][name] = sha256_file(path)
    _drop_stale(m)
    m["state"] = "clean"
    _write_manifest(m)


def verify_now() -> dict:
    """On-demand verification of the live database (used before sensitive operations)."""
    with _lock:
        if _state["status"] in ("tampered", "unclean"):
            return status()
        m = load_manifest()
        if not m or m.get("_invalid"):
            security_event("critical", "manifest_signature_invalid", {})
            return _set_state("tampered", [{"file": "manifest", "problem": "Manifest invalid"}])
        if m.get("state") == "dirty":  # a commit is in-flight; seal then compare
            return status()
        issues = []
        actual = _hash_db_consistent(config.DB_PATH)
        if m["files"].get("database") and actual != m["files"]["database"]:
            issues.append({"file": "database", "problem": "SHA-256 mismatch (modified outside Slotify)"})
        for name, path in _tracked_files().items():
            if name in m["files"] and path.exists() and sha256_file(path) != m["files"][name]:
                issues.append({"file": name, "problem": "SHA-256 mismatch"})
        if issues:
            security_event("critical", "integrity_violation", {"issues": issues})
            return _set_state("tampered", issues)
        return _set_state("ok", [])


def reseal(username: str, note: str) -> dict:
    """Administrator acknowledges a failed check and accepts the current files."""
    with _lock:
        m = load_manifest()
        if not m or m.get("_invalid"):
            m = _empty_manifest()
        previous = {"status": _state["status"], "issues": _state["issues"]}
        _state["status"] = "ok"
        seal_database_initial(m)
        security_event("warning", "manual_reseal", {"by": username, "note": note[:200], "previous": previous})
        return _set_state("ok", [])


def register_file(kind: str, name: str, digest: str) -> None:
    """Record the hash of an exported/imported document in the manifest."""
    with _lock:
        m = load_manifest()
        if not m or m.get("_invalid"):
            return
        m.setdefault("exports", {})[name] = {"kind": kind, "sha256": digest,
                                             "at": datetime.utcnow().isoformat(timespec="seconds")}
        # keep the manifest compact
        if len(m["exports"]) > 500:
            for k in sorted(m["exports"], key=lambda k: m["exports"][k]["at"])[:-500]:
                m["exports"].pop(k)
        _write_manifest(m)


def verify_document(data: bytes) -> dict:
    digest = sha256_bytes(data)
    m = load_manifest() or {}
    for name, rec in (m.get("exports") or {}).items():
        if rec.get("sha256") == digest:
            return {"known": True, "name": name, "sha256": digest, **rec}
    return {"known": False, "sha256": digest}


def _set_state(status_: str, issues: list) -> dict:
    _state.update(status=status_, issues=issues, checked_at=datetime.utcnow().isoformat(timespec="seconds"))
    return status()


def status() -> dict:
    m = load_manifest() or {}
    return {
        "status": _state["status"],
        "issues": _state["issues"],
        "checked_at": _state["checked_at"],
        "manifest_state": m.get("state"),
        "manifest_updated_at": m.get("updated_at"),
        "database_sha256": (m.get("files") or {}).get("database", ""),
        "tracked_files": sorted((m.get("files") or {}).keys()),
        "registered_documents": len(m.get("exports") or {}),
    }


def is_locked() -> bool:
    return _state["status"] in ("tampered", "unclean")
