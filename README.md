# UniPlan AI – Intelligent University Scheduling & Resource Optimization

**An offline desktop application that computes, validates and explains conflict-free university timetables,
exam plans and replacement sessions with constraint programming (Google OR-Tools CP-SAT).**
It is not a chatbot. It uses no LLM, no cloud API and no GPU, and needs no network access at runtime.

## What it does 
| Module | AI / algorithm |
|---|---|
| **AI Timetable Generator** | Two-stage CP-SAT. Stage 1 allocates teachers (qualification, level, capacity, max groups, balance). Stage 2 assigns time × room with a lexicographic objective: first maximise coverage, then minimise a weighted soft cost (gaps, balance, consecutive sessions, room changes, empty seats, early/late slots, teacher preferences, rest day). The 14 required hard constraints plus unit consistency (H1–H15) are re-verified by an independent validator. The UI shows live solver progress, a baseline comparison and performance metrics, and explains any infeasibility (pigeonhole analysis, per-session blocking reasons, counterfactual re-solves). |
| Manual corrections | Drag and drop, or pick from ranked alternatives. Every move is re-validated against the whole timetable; a collision is rejected (HTTP 409). |
| Resource allocation | Availability matrix for rooms, teachers and groups; 2D occupancy map (green/red/orange/grey) with live updates over SSE; alternative rooms and teachers. |
| Examinations | CP-SAT periods + rooms (seat ratio, one exam per group per day, back-to-back avoidance), then CP-SAT invigilators (fair load, no simultaneous duty), alphabetical seating, attendance sheets with signature columns. |
| Replacement sessions | Exhaustive valid search over date × time × room against the dated occupancy, ranked and explained. Confirmation updates occupancy and the audit history. |
| Ramadan mode | Slots recomputed from configurable hours and durations; minimal-change re-optimisation (teachers preserved, stability objective); both schedules kept. |
| Import / export | XLSX, CSV, DOCX and text-PDF import with FR/EN header detection, a validation preview and editable rows; PDF, XLSX, DOCX and CSV export with institutional headers and footers; printing. |
| Security | Argon2id, RBAC, HMAC-signed SHA-256 manifest (WAL/journal-aware, no false alarms, never silently re-sealed), loopback-only API, Host and Origin checks, rate limits, file-type and formula-injection checks. See [docs/SECURITY.md](docs/SECURITY.md). |

## Measured results
Synthetic department: 17 groups, 491 students, 37 teachers, 74 modules, 23 teaching rooms, 163 weekly
sessions. Measured on a 4-CPU container by `scripts/benchmark.py`; full table in
[docs/BENCHMARK.md](docs/BENCHMARK.md).

| Semester | Time limit | Scheduled | Conflicts | Hard constraints | Soft cost (CP-SAT) | Soft cost (greedy) | Improvement |
|---|---|---|---|---|---|---|---|
| odd | 10 s | 163/163 | 0 | 15/15 | 568 | 926 | −39% |
| odd | 30 s | 163/163 | 0 | 15/15 | 333 | 913 | −64% |
| odd | 60 s | 163/163 | 0 | 15/15 | 285 | 933 | −69% |
| even | 30 s | 121/121 | 0 | 15/15 | 243 | 632 (breaks five-day rule) | −62% |
| even | 60 s | 121/121 | 0 | 15/15 | 205 | 686 | −70% |

Peak process memory is about 0.6–0.8 GB. Exams: 46/46 scheduled, with no group, room or invigilator collision.

## Quick start
Requires Python 3.11+ and Node 18+. The one-time setup downloads open-source packages; after that,
everything runs offline.
```bash
scripts/setup.sh
```
Open http://127.0.0.1:8765 in a browser:
```bash
scripts/start.sh
```
Or run the Electron desktop app:
```bash
scripts/start.sh --desktop
```
The first start creates the database, applies migrations, loads the synthetic dataset and seals the
integrity manifest. Demo logins are `admin` / `Admin@2026`, `planner` / `Planner@2026` and
`viewer` / `Viewer@2026`; change them in *Settings & Security*. Sample import files are in `samples/`.

## Tests and utilities
```bash
cd backend && ../.venv/bin/python -m pytest
```
The suite has 24 tests. They cover teacher, group and room collisions, capacity, qualification, level
authorisation, availability, Friday, the five-day and rest-day rules, infeasibility explanation, exam
and invigilation collisions, replacement availability, import validation and formula injection,
integrity tamper detection without false alarms, RBAC, and Ramadan preservation.

Other utilities:
- `scripts/benchmark.py` – CP-SAT vs. greedy benchmark
- `scripts/verify_integrity.py [file]` – offline integrity check
- `scripts/security_audit.py` – installation audit

## Architecture
`frontend/` (React, TypeScript, Tailwind, Recharts, FullCalendar, Lucide) → `backend/` (FastAPI,
Pydantic, SQLAlchemy, Alembic, SQLite on 127.0.0.1) → `backend/app/optimizer/` (OR-Tools CP-SAT).
`desktop/` holds the Electron shell. Model details are in
[docs/OPTIMIZATION_MODEL.md](docs/OPTIMIZATION_MODEL.md); the 2-minute demo plan is in
[docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md). The workspace is single-department, but every resource
carries a `department_id` and shared-room pools are already modelled.

**Future extensions (not in scope):** OCR for scanned PDFs, 3D building view, multi-department
coordination UI, a packaged installer.
All data is synthetic and anonymised (`.example` e-mail domain).
