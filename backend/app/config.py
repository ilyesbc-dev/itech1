"""Runtime configuration for Slotify.

All paths are local; the application never needs network access.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import sys

FROZEN = bool(getattr(sys, "frozen", False))  # running from the packaged Windows backend (PyInstaller)
BACKEND_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
REPO_DIR = BACKEND_DIR.parent


def _default_data_dir() -> Path:
    if FROZEN:  # installed desktop app: persistent per-user storage, never inside Program Files
        base = os.environ.get("APPDATA") or os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        return Path(base) / "Slotify"
    return REPO_DIR / "data"


DATA_DIR = Path(os.environ.get("SLOTIFY_DATA_DIR") or os.environ.get("UNIPLAN_DATA_DIR") or _default_data_dir()).resolve()
DB_PATH = DATA_DIR / "slotify.db"
LEGACY_DB_PATH = DATA_DIR / "uniplan.db"  # database of the previous product name, migrated in place
CONFIG_DIR = DATA_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "slotify.json"
LEGACY_CONFIG_FILE = CONFIG_DIR / "uniplan.json"
SECURITY_DIR = DATA_DIR / "security"
EXPORT_DIR = DATA_DIR / "exports"
IMPORT_DIR = DATA_DIR / "imports"
BACKUP_DIR = DATA_DIR / "backups"
FRONTEND_DIST = Path(os.environ.get("SLOTIFY_FRONTEND_DIST") or os.environ.get("UNIPLAN_FRONTEND_DIST")
                     or (BACKEND_DIR / "frontend_dist" if FROZEN else REPO_DIR / "frontend" / "dist"))

HOST = "127.0.0.1"  # never bind to a public interface
PORT = int(os.environ.get("SLOTIFY_PORT") or os.environ.get("UNIPLAN_PORT") or "8765")

DEFAULT_CONFIG = {
    "server": {"host": HOST, "port": PORT},
    "limits": {
        "max_upload_bytes": 5 * 1024 * 1024,
        "max_import_rows": 5000,
        "rate_limit_per_minute": 240,
        "login_attempts_per_minute": 5,
        "token_ttl_hours": 12,
    },
    "solver": {"default_time_limit_s": 30, "max_time_limit_s": 600, "max_workers": 8},
}


def ensure_dirs() -> None:
    for d in (DATA_DIR, CONFIG_DIR, SECURITY_DIR, EXPORT_DIR, IMPORT_DIR, BACKUP_DIR):
        d.mkdir(parents=True, exist_ok=True)
    migrate_legacy_names()
    try:
        os.chmod(SECURITY_DIR, 0o700)
        os.chmod(DATA_DIR, 0o700)
    except OSError:
        pass
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")


def migrate_legacy_names() -> None:
    """Keep the data of the previous product name: rename files in place (bytes unchanged, hashes stay valid)."""
    for old, new in ((LEGACY_DB_PATH, DB_PATH), (LEGACY_CONFIG_FILE, CONFIG_FILE)):
        if old.exists() and not new.exists():
            old.replace(new)
            for suffix in ("-journal", "-wal", "-shm"):
                side = old.with_name(old.name + suffix)
                if side.exists():
                    side.replace(new.with_name(new.name + suffix))


def load_config() -> dict:
    ensure_dirs()
    try:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    merged = json.loads(json.dumps(DEFAULT_CONFIG))
    for k, v in cfg.items():
        if isinstance(v, dict) and k in merged:
            merged[k].update(v)
    # Host is never configurable to a public interface.
    merged["server"]["host"] = HOST
    return merged
