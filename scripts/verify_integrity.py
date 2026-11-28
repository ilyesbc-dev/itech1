"""Offline integrity verification utility (read-only; run while the app is stopped).

    .venv/bin/python scripts/verify_integrity.py            # check database + config against the manifest
    .venv/bin/python scripts/verify_integrity.py FILE...    # check exported documents

Exit code 0 = OK, 1 = mismatch / tampering, 2 = manifest missing or invalid.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")  # Windows consoles (cp1252) cannot print every symbol


from app import config  # noqa: E402
from app.services import integrity  # noqa: E402


def main() -> int:
    m = integrity.load_manifest()
    if m is None:
        print("✖ No manifest found in", config.SECURITY_DIR)
        return 2
    if m.get("_invalid"):
        print("✖ Manifest HMAC signature invalid – the manifest itself was modified")
        return 2
    if len(sys.argv) > 1:
        rc = 0
        for f in sys.argv[1:]:
            r = integrity.verify_document(Path(f).read_bytes())
            print(("✔ authentic   " if r["known"] else "✖ unknown     ") + f"{f}  sha256={r['sha256'][:16]}…"
                  + (f"  ({r['name']})" if r["known"] else ""))
            rc |= 0 if r["known"] else 1
        return rc
    rc = 0
    print(f"Manifest state: {m.get('state')} · updated {m.get('updated_at')}")
    for name, expected in sorted(m.get("files", {}).items()):
        path = config.DB_PATH if name == "database" else config.DATA_DIR / name
        if not path.exists():
            print(f"✖ {name}: missing")
            rc = 1
            continue
        actual = integrity.sha256_file(path)
        ok = actual == expected
        rc |= 0 if ok else 1
        print(f"{'✔' if ok else '✖'} {name}: {actual[:16]}… {'matches' if ok else 'MISMATCH (expected ' + expected[:16] + '…)'}")
    for suffix in ("-journal", "-wal"):
        side = config.DB_PATH.with_name(config.DB_PATH.name + suffix)
        if side.exists() and side.stat().st_size:
            print(f"⚠ {side.name} present ({side.stat().st_size} bytes): unclean shutdown – start the app to recover")
    if m.get("state") == "dirty":
        print("⚠ Manifest marked dirty: a write was not sealed (unclean shutdown, not necessarily tampering)")
    print(f"{len(m.get('exports', {}))} registered exported/imported documents")
    print("RESULT:", "OK" if rc == 0 else "INTEGRITY FAILURE")
    return rc


if __name__ == "__main__":
    sys.exit(main())
