"""Security audit helper (CLI): prints the same checks as Settings & Security."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")  # Windows consoles (cp1252) cannot print every symbol


from app import database  # noqa: E402
from app.services import integrity  # noqa: E402
from app.services.security_audit import run_audit  # noqa: E402

database.init_engine()
integrity.verify_now() if (integrity.load_manifest() or {}).get("files") else None
rep = run_audit()
for c in rep["checks"]:
    print(f"{'PASS' if c['passed'] else 'FAIL':4}  [{c['severity']:8}] {c['check']} – {c['detail']}")
print(f"\nScore: {rep['score']}%")
for d in rep["dependencies"]:
    print(f"  {d['package']}=={d['pinned']} (installed {d['installed']}){'' if d['match'] else '  <-- mismatch'}")
sys.exit(0 if rep["score"] >= 80 else 1)
