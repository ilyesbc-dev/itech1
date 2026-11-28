"""Reproducible benchmark: CP-SAT optimiser vs. greedy baseline on the synthetic department.

Every number is measured on the machine running this script; results are written to
docs/BENCHMARK.md and docs/benchmark.json.  Usage:
    .venv/bin/python scripts/benchmark.py [--limits 10 30 60] [--periods odd even]
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")  # Windows consoles (cp1252) cannot print every symbol



def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limits", nargs="+", type=float, default=[10, 30, 60])
    ap.add_argument("--periods", nargs="+", default=["odd", "even"])
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 2))
    args = ap.parse_args()
    data = Path(tempfile.mkdtemp(prefix="uniplan_bench_"))
    os.environ["SLOTIFY_DATA_DIR"] = str(data)
    import pandas as pd
    import psutil
    from app import database
    from app.main import run_migrations
    from app.seed import seed
    from app.services import integrity
    from app import models as m
    from app.optimizer.engine import generate

    database.init_engine()
    run_migrations()
    integrity.initialize_or_verify()
    with database.SessionLocal() as db:
        seed(db, with_users=False)
    proc = psutil.Process()
    rows = []
    for period in args.periods:
        for limit in args.limits:
            with database.SessionLocal() as db:
                rss0 = proc.memory_info().rss
                t0 = time.perf_counter()
                tid = generate(db, {"period": period, "time_limit": limit, "workers": args.workers,
                                    "activate": False, "counterfactual": False})
                wall = time.perf_counter() - t0
                tt = db.get(m.Timetable, tid)
                s = tt.stats
                n_rooms = db.query(m.Room).filter(m.Room.type.in_(m.TEACHING_ROOM_TYPES)).filter(
                    (m.Room.department_id == tt.department_id) | m.Room.is_shared.is_(True)).count()
                slots = len(tt.days) * len(tt.slots)
                opt_util = 100 * sum(1 for x in tt.sessions if x.room_id) / (n_rooms * slots)
                base = s["baseline"]
                rows.append({
                    "period": period, "time_limit_s": limit, "status": s["status"],
                    "required": s["required_sessions"], "scheduled": s["scheduled_sessions"],
                    "baseline_scheduled": base["scheduled"],
                    "conflicts": s["validation"]["conflicts"] if s["validation"] else None,
                    "hard_ok": s["validation"]["hard_constraints_ok"] if s["validation"] else False,
                    "baseline_hard_ok": base["hard_constraints_ok"],
                    "objective": s["evaluation"]["weighted_objective"] if s["evaluation"] else None,
                    "baseline_objective": base["evaluation"]["weighted_objective"],
                    "best_bound": s["best_bound"],
                    "room_utilisation_pct": round(opt_util, 1),
                    "cpsat_wall_s": s["solver"]["wall_time_s"], "pipeline_s": round(wall, 2),
                    "baseline_s": base["time_s"], "variables": s["solver"]["variables"],
                    "peak_rss_mb": round(max(proc.memory_info().rss, rss0) / 2**20, 1),
                    "process_peak_rss_mb": s["solver"]["peak_rss_mb"],
                })
                print(json.dumps(rows[-1]))
    df = pd.DataFrame(rows)
    df["improvement_pct"] = (100 * (1 - df["objective"] / df["baseline_objective"])).round(1)
    env = {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count(),
           "ram_gb": round(psutil.virtual_memory().total / 2**30, 1), "workers": args.workers,
           "date": time.strftime("%Y-%m-%d %H:%M")}
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    (out / "benchmark.json").write_text(json.dumps({"environment": env, "runs": df.to_dict("records")}, indent=2))
    cols = ["period", "time_limit_s", "status", "scheduled", "required", "conflicts", "hard_ok", "objective",
            "baseline_objective", "improvement_pct", "baseline_hard_ok", "best_bound", "room_utilisation_pct",
            "cpsat_wall_s", "pipeline_s", "process_peak_rss_mb"]
    lines = ["# Slotify – benchmark", "",
             "Measured by `scripts/benchmark.py` on the synthetic department (17 groups, 37 teachers, 74 modules, "
             "23 teaching rooms). Nothing in this file is estimated.", "",
             "Environment: " + ", ".join(f"{k}={v}" for k, v in env.items()), "",
             "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df[cols].to_dict("records"):
        lines.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    lines += ["", "* `objective` / `baseline_objective`: weighted soft-constraint cost from the same independent "
              "evaluator (lower is better).", "* `baseline`: first-fit greedy heuristic (most-constrained first).",
              "* `best_bound`: CP-SAT lower bound on the soft objective; `pipeline_s` includes data loading, teacher "
              "allocation, baseline, validation and storage.",
              "* `process_peak_rss_mb`: peak resident memory of the whole Python process (ru_maxrss)."]
    (out / "BENCHMARK.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()
