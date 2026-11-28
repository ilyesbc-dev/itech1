"""Slotify – local API server (bound to 127.0.0.1 only)."""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import config, database
from .services import integrity
from .services.auth import limiter

log = logging.getLogger("slotify")
VERSION = "2.0.0"


def run_migrations() -> None:
    """Apply pending Alembic migrations; the existing database is backed up first and never recreated."""
    import sqlite3
    from datetime import datetime as _dt

    from alembic import command
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine

    cfg = Config(str(config.BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(config.BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{config.DB_PATH}")
    head = ScriptDirectory.from_config(cfg).get_current_head()
    if config.DB_PATH.exists() and config.DB_PATH.stat().st_size > 0:
        eng = create_engine(f"sqlite:///{config.DB_PATH}")
        with eng.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
        eng.dispose()
        if current != head:
            config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            target = config.BACKUP_DIR / f"slotify-before-{head}-{_dt.now():%Y%m%d-%H%M%S}.db"
            src = sqlite3.connect(str(config.DB_PATH))
            dst = sqlite3.connect(str(target))
            with dst:
                src.backup(dst)  # consistent online copy
            src.close()
            dst.close()
            log.info("Database backed up to %s before migrating %s -> %s", target.name, current, head)
    command.upgrade(cfg, "head")


def startup() -> dict:
    config.ensure_dirs()
    fresh = not config.DB_PATH.exists()
    manifest_exists = (config.SECURITY_DIR / integrity.MANIFEST_NAME).exists()
    database.init_engine()
    if manifest_exists and not fresh:
        state = integrity.initialize_or_verify()  # verify BEFORE anything writes to the database
        if integrity.is_locked():
            log.error("Integrity check failed (%s): sensitive operations are blocked", state["status"])
            return state
    run_migrations()
    if os.environ.get("UNIPLAN_NO_SEED") != "1":
        from .seed import seed
        with database.SessionLocal() as db:
            seed(db)
    if not manifest_exists or fresh:
        if (config.SECURITY_DIR / integrity.MANIFEST_NAME).exists() and fresh:
            (config.SECURITY_DIR / integrity.MANIFEST_NAME).unlink()  # stale manifest of a deleted database
            integrity.security_event("warning", "manifest_reset_for_new_database", {})
        return integrity.initialize_or_verify()
    integrity.seal_database()
    return integrity.status()


@asynccontextmanager
async def lifespan(app: FastAPI):
    startup()
    yield
    integrity.seal_database()


app = FastAPI(title="Slotify", version=VERSION, lifespan=lifespan,
              docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "testserver"}
OPEN_PATHS_WHEN_LOCKED = ("/api/auth/", "/api/security/")


def _origin_ok(origin: str) -> bool:
    return origin in ("null",) or any(origin.startswith(f"http://{h}:") or origin == f"http://{h}"
                                      for h in ("127.0.0.1", "localhost"))


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ALLOWED_HOSTS:  # DNS-rebinding protection
        return JSONResponse({"detail": "Invalid host"}, status_code=400)
    limits = config.load_config()["limits"]
    method = request.method.upper()
    path = request.url.path
    if method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and not _origin_ok(origin):
            integrity.security_event("warning", "cross_origin_blocked", {"origin": origin[:100]})
            return JSONResponse({"detail": "Cross-origin request blocked"}, status_code=403)
        ip = request.client.host if request.client else "local"
        if not limiter.allow(f"w:{ip}", limits["rate_limit_per_minute"]):
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        try:
            if int(request.headers.get("content-length") or 0) > limits["max_upload_bytes"] + 1_000_000:
                return JSONResponse({"detail": "Request too large"}, status_code=413)
        except ValueError:
            return JSONResponse({"detail": "Invalid content-length"}, status_code=400)
        if integrity.is_locked() and not path.startswith(OPEN_PATHS_WHEN_LOCKED):
            return JSONResponse({"detail": "Integrity alert: modifications are blocked until an administrator "
                                           "reviews the report in Settings & Security"}, status_code=423)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if not path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "font-src 'self' data:; connect-src 'self'; frame-src 'self' blob:; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": "Invalid input", "errors": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)  # details stay in the local log only
    return JSONResponse({"detail": "Internal error"}, status_code=500)


from .routers import academic, assistant, files, operations, sections, security, timetable  # noqa: E402

for r in (academic.router, timetable.router, operations.router, files.router, security.router, sections.router,
          assistant.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    st = integrity.status()
    return {"app": "slotify", "status": "ok", "version": VERSION, "integrity": st["status"],
            "db_version": database.db_version(), "offline": True}


@app.get("/api/events")
async def events(request: Request):
    """Server-sent events: notifies the UI after every committed database change (no data payload)."""
    async def stream():
        last = -1
        while True:
            if await request.is_disconnected():
                break
            v = database.db_version()
            if v != last:
                last = v
                yield f"event: db\ndata: {v}\n\n"
            else:
                yield ": keep-alive\n\n"
            await asyncio.sleep(1.5)
    return StreamingResponse(stream(), media_type="text/event-stream")


dist = Path(config.FRONTEND_DIST)
if dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        target = (dist / full_path).resolve()
        if full_path and target.is_file() and dist.resolve() in target.parents:
            return FileResponse(target)
        # never cache the page shell: after an update the browser must load the new version
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


def main() -> None:
    import uvicorn
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = config.load_config()
    uvicorn.run(app, host=config.HOST, port=cfg["server"]["port"], log_level="info", access_log=False)


if __name__ == "__main__":
    main()
