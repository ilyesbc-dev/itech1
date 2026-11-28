# PyInstaller recipe for the Slotify local server (one-folder build: a single process, easy to stop cleanly).
# Build:  pyinstaller slotify-backend.spec --noconfirm   (run from backend/, after `npm run build` in frontend/)
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

here = Path(SPECPATH)
datas = [(str(here / "alembic.ini"), "."), (str(here / "migrations"), "migrations"),
         (str(here / "requirements.txt"), "."), (str(here.parent / "frontend" / "dist"), "frontend_dist")]
binaries, hiddenimports = [], []
for pkg in ("ortools", "numpy", "pandas", "reportlab", "docx", "openpyxl", "argon2", "pypdf", "odf", "xlrd", "email_validator"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
hiddenimports += collect_submodules("app") + collect_submodules("uvicorn") + collect_submodules("alembic")
hiddenimports += ["sqlalchemy.dialects.sqlite", "multipart", "python_multipart", "pandas", "psutil", "pytesseract", "PIL"]

a = Analysis([str(here / "slotify_server.py")], pathex=[str(here)], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=["tkinter", "matplotlib", "IPython", "pytest"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="slotify-backend", console=False,
          icon=str(here.parent / "desktop" / "build" / "icon.ico") if (here.parent / "desktop" / "build" / "icon.ico").exists() else None)
coll = COLLECT(exe, a.binaries, a.datas, name="slotify-backend")
