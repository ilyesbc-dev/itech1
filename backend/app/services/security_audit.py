"""Security audit helper: checks the local installation against the security baseline.

Used by the Settings & Security page and by ``scripts/security_audit.py``.
"""
from __future__ import annotations

import ast
import os
import re
import sqlite3
import stat
from importlib import metadata
from pathlib import Path

from .. import config
from . import integrity

DEFAULT_CREDENTIALS = {"admin": "Admin@2026", "planner": "Planner@2026", "viewer": "Viewer@2026"}
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__"}
FORBIDDEN_ATTRS = {("os", "system"), ("os", "popen"), ("subprocess", "call"), ("subprocess", "Popen"),
                   ("subprocess", "run"), ("pickle", "loads"), ("yaml", "load")}


CHECK_IDS = {
    "API bound to loopback": "loopback", "SQLite integrity_check": "sqlite_integrity", "Foreign key consistency": "fk",
    "Journal mode compatible with integrity sealing": "journal", "SHA-256 integrity manifest": "manifest",
    "Security directory not world-accessible": "perm_security", "Data directory not world-accessible": "perm_data",
    "Manifest key permissions 0600": "key_perm", "No eval/exec/shell/unsafe deserialisation in source": "source_scan",
    "Demo passwords changed": "demo_pw", "All dependencies pinned": "deps_pinned", "Installed versions match pins": "deps_match",
    ".gitignore excludes data, venv and databases": "gitignore", "Database readable": "db_readable",
    "User table readable": "users_readable", "Security directory exists": "dir_security", "Data directory exists": "dir_data",
}


def _check(name: str, ok: bool, detail: str, severity: str = "high") -> dict:
    return {"check": name, "id": CHECK_IDS.get(name, re.sub(r"[^a-z0-9]+", "_", name.lower())), "passed": bool(ok),
            "detail": detail, "severity": "ok" if ok else severity}


def scan_source(root: Path) -> list[str]:
    findings = []
    for py in root.rglob("*.py"):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                f = node.func
                if isinstance(f, ast.Name) and f.id in FORBIDDEN_CALLS:
                    findings.append(f"{py.relative_to(root.parent)}:{node.lineno} {f.id}()")
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and (f.value.id, f.attr) in FORBIDDEN_ATTRS:
                    findings.append(f"{py.relative_to(root.parent)}:{node.lineno} {f.value.id}.{f.attr}()")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "execute":
                if node.args and isinstance(node.args[0], ast.JoinedStr):
                    findings.append(f"{py.relative_to(root.parent)}:{node.lineno} f-string SQL")
    return findings


def run_audit() -> dict:
    cfg = config.load_config()
    checks = []
    checks.append(_check("API bound to loopback", cfg["server"]["host"] == "127.0.0.1",
                         f"host={cfg['server']['host']}"))
    try:
        conn = sqlite3.connect(Path(config.DB_PATH).resolve().as_uri() + "?mode=ro", uri=True)
        fk_list = conn.execute("PRAGMA foreign_key_check").fetchall()
        integrity_ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
        conn.close()
        checks.append(_check("SQLite integrity_check", integrity_ok == "ok", integrity_ok))
        checks.append(_check("Foreign key consistency", not fk_list, f"{len(fk_list)} dangling references"))
        checks.append(_check("Journal mode compatible with integrity sealing", journal in ("delete", "truncate"),
                             f"journal_mode={journal}", "medium"))
    except sqlite3.Error as exc:
        checks.append(_check("Database readable", False, type(exc).__name__))
    st = integrity.status()
    checks.append(_check("SHA-256 integrity manifest", st["status"] == "ok", f"status={st['status']}", "critical"))
    posix = os.name == "posix"  # Windows uses ACLs: Unix permission bits are not meaningful there
    for path, label in (((config.SECURITY_DIR, "Security directory"), (config.DATA_DIR, "Data directory")) if posix else ()):
        try:
            mode = stat.S_IMODE(os.stat(path).st_mode)
            checks.append(_check(f"{label} not world-accessible", not (mode & 0o007), oct(mode), "medium"))
        except OSError:
            checks.append(_check(f"{label} exists", False, str(path)))
    key = config.SECURITY_DIR / integrity.KEY_NAME
    if key.exists() and posix:
        mode = stat.S_IMODE(os.stat(key).st_mode)
        checks.append(_check("Manifest key permissions 0600", mode & 0o077 == 0, oct(mode)))
    findings = scan_source(config.BACKEND_DIR / "app")
    checks.append(_check("No eval/exec/shell/unsafe deserialisation in source", not findings,
                         "; ".join(findings[:5]) or "0 findings"))
    try:
        from sqlalchemy import select

        from ..database import SessionLocal
        from ..models import User
        from .auth import verify_password
        with SessionLocal() as db:
            weak = [u.username for u in db.scalars(select(User)) if u.username in DEFAULT_CREDENTIALS
                    and verify_password(u.password_hash, DEFAULT_CREDENTIALS[u.username])]
        checks.append(_check("Demo passwords changed", not weak,
                             f"still default: {', '.join(weak)}" if weak else "no default credentials", "medium"))
    except Exception as exc:  # pragma: no cover
        checks.append(_check("User table readable", False, type(exc).__name__))
    req = config.BACKEND_DIR / "requirements.txt"
    deps = []
    if req.exists():
        for line in req.read_text().splitlines():
            m_ = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;]+)", line.strip())
            if m_:
                name, want = m_.groups()
                try:
                    have = metadata.version(name)
                except metadata.PackageNotFoundError:
                    have = None
                deps.append({"package": name, "pinned": want, "installed": have, "match": have == want})
        unpinned = [l for l in req.read_text().splitlines() if l.strip() and not l.startswith("#") and "==" not in l]
        checks.append(_check("All dependencies pinned", not unpinned, f"{len(unpinned)} unpinned", "medium"))
        checks.append(_check("Installed versions match pins", all(d["match"] for d in deps),
                             f"{sum(not d['match'] for d in deps)} mismatches", "low"))
    gi = config.REPO_DIR / ".gitignore"
    needed = ["data/", ".venv", "*.db"]
    gi_text = gi.read_text() if gi.exists() else ""
    checks.append(_check(".gitignore excludes data, venv and databases", all(n in gi_text for n in needed),
                         ", ".join(n for n in needed if n not in gi_text) or "ok", "low"))
    score = round(100 * sum(c["passed"] for c in checks) / max(len(checks), 1))
    return {"score": score, "checks": checks, "dependencies": deps}
