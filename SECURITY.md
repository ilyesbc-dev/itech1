# UniPlan AI – security documentation

## Threat model
UniPlan AI is a single-machine desktop application. The main risks it addresses are:
- tampering with the database or exported schedules outside the application;
- other local processes or malicious web pages calling the local API (CSRF, DNS rebinding);
- malicious import files (formula injection, zip bombs, disguised types);
- weak credentials and privilege misuse.

## Controls

| Area | Control | Where |
|---|---|---|
| Runtime | API bound to `127.0.0.1` only (not configurable); Host-header allow-list (DNS-rebinding defence); Origin check on every state-changing request; sliding-window rate limit; request-size limit; strict CSP and security headers; generic 500 responses (details stay in the local log) | `app/main.py` |
| Authentication | Argon2id (per-hash random salt, m=64 MiB, t=3); random 256-bit bearer tokens stored only as SHA-256; expiry; lockout after 5 failures; login rate limit; RBAC with admin, planner and viewer roles; self-demotion blocked | `services/auth.py`, `routers/security.py` |
| SQLite | `PRAGMA foreign_keys=ON`, `secure_delete=ON`, `trusted_schema=OFF`, extension loading disabled, `synchronous=FULL`; ORM and parameterised SQL only; transactions with rollback on error; data directory `0700`, key `0600` | `app/database.py` |
| Input | Pydantic schemas with `extra="forbid"`, ranges, enums and patterns; markup and control characters rejected (XSS defence in depth; React also escapes output) | `app/schemas.py` |
| Files | Extension whitelist + magic bytes + Office container check (`xl/` or `word/`), macro rejection, zip-bomb guard (50 MB), 5 MB upload limit, 5000-row limit, 100-page PDF limit; formula/DDE injection rejected on import and neutralised on export (`'` prefix); preview before saving; no overwrite without explicit authorisation | `services/importer.py`, `services/exporter.py` |
| Code | No `eval`, `exec` or shell commands; the Electron shell spawns a fixed executable with a fixed argument list and `shell:false`; renderer has `contextIsolation`, `sandbox`, no Node, no external navigation, all permissions denied | `services/security_audit.py` (scanner), `desktop/main.js` |

## SHA-256 integrity design (`services/integrity.py`)
- The manifest (`data/security/manifest.json`) stores the SHA-256 of the database, the configuration file
  and every exported or imported document. It is authenticated with **HMAC-SHA256** using a local random
  key (`manifest.key`, permissions `0600`), so an attacker cannot recompute and rewrite it.
- **No false alarms on legitimate writes:**
  1. SQLite runs in rollback-journal mode, so after `COMMIT` the main file holds the complete state.
  2. Before the first write of a transaction, the manifest is marked `dirty`.
  3. After `COMMIT`, the database is hashed while a SHARED lock is held, so no writer can change it
     mid-hash, and the manifest is re-sealed `clean`.
- **At startup, before any write:**
  - clean manifest and matching hash → OK;
  - mismatch → `tampered` (critical);
  - `dirty` manifest or a hot `-journal`/`-wal` file → `unclean` (warning).
  
  In both failure states, every state-changing endpoint returns **423**, and exports are blocked.
- A failed check is **never overwritten silently**. Only an administrator can re-seal, after typing a
  justification and an explicit confirmation sentence; the action is logged.
- Security events are logged to `data/security/security.log`, without secrets or passwords.
- Offline verification: `scripts/verify_integrity.py` checks the database and configuration, or
  `scripts/verify_integrity.py export.pdf` checks a document. The in-app equivalent is
  *Settings & Security → Verify a document*.

## Deliverables
- `.gitignore` excludes runtime data, keys, databases and environments.
- Integrity verification utility: `scripts/verify_integrity.py`.
- Security audit helper: `scripts/security_audit.py` (the same checks appear in the UI). It covers
  loopback binding, SQLite `integrity_check` and FK consistency, manifest status, directory and key
  permissions, a source scan for unsafe calls, changed demo passwords, pinned and matching dependencies,
  and `.gitignore`.
- Dependency checklist: `docs/DEPENDENCIES.md`.

## Operational notes
- **Change the demo passwords** before any real use. The audit reports them while they are unchanged.
- Back up `data/` (database **and** `security/`) together: restoring a database without its manifest
  correctly raises an integrity alert.
