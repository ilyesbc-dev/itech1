"""Entry point of the packaged Slotify backend (PyInstaller)."""
import multiprocessing
import os
import sys


def _redirect_streams() -> None:
    """A windowed Windows executable has no console: stdout/stderr are None, which breaks logging.
    Send them to a log file in the user's data folder instead."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    from app import config
    log_dir = config.DATA_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    f = open(log_dir / "server.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115 (kept open for the process lifetime)
    sys.stdout = sys.stdout or f
    sys.stderr = sys.stderr or f


if __name__ == "__main__":
    multiprocessing.freeze_support()  # required for frozen Windows builds
    _redirect_streams()
    if "--selftest" in sys.argv:  # used by the build pipeline: import everything heavy, then exit 0
        import ortools.sat.python.cp_model  # noqa: F401
        import app.main  # noqa: F401
        print("SELFTEST_OK")
        sys.exit(0)
    os.environ.setdefault("SLOTIFY_PACKAGED", "1")
    from app.main import main
    main()
