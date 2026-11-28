"""Orchestrates the full optimisation pipeline and persists results.

    data (SQLite) -> Problem -> stage 1 teacher allocation (CP-SAT)
                  -> pre-solve feasibility analysis
                  -> baseline greedy (benchmark + warm start)
                  -> stage 2 timetable optimisation (CP-SAT)
                  -> independent validation + evaluation
                  -> explanation of anything left unscheduled
                  -> stored timetable version
"""
from __future__ import annotations

import os
import threading
import time
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..services.settings_defaults import DEFAULTS
from .baseline import greedy_schedule
from .diagnostics import explain_session, precheck
from .evaluate import Placement, evaluate, validate
from .problem import Problem, build_problem, get_setting, to_min
from .teacher_assignment import assign_teachers
from .timetable_solver import SolveConfig, solve_timetable


def settings(db: Session) -> dict:
    out = {}
    for k, v in DEFAULTS.items():
        val = get_setting(db, k, v)
        if isinstance(v, dict) and isinstance(val, dict):
            merged = dict(v)
            merged.update(val)
            val = merged
        out[k] = val
    return out


def default_workers() -> int:
    return max(1, min(8, os.cpu_count() or 2))


def problem_for_timetable(db: Session, tt: m.Timetable) -> Problem:
    st = settings(db)
    params = (tt.stats or {}).get("params", {})
    ts = st["timeslots_ramadan" if tt.mode == "ramadan" else "timeslots_normal"]
    return build_problem(
        db, tt.department_id, tt.period, tt.academic_year, tt.slots, tt.days,
        ts["opening"], ts["closing"], params.get("rest_policy", st["rest_day"]["policy"]),
        params.get("preferred_rest_days", st["rest_day"]["preferred"]),
        params.get("max_daily_sessions", st["limits"]["max_daily_sessions"]),
        capacity_slot_minutes=params.get("capacity_slot_minutes"),
    )


def placements_of(p: Problem, tt: m.Timetable, sessions=None) -> list[Placement]:
    S = len(p.slots)
    out = []
    for s in (sessions if sessions is not None else tt.sessions):
        if s.day not in p.days:
            d = len(p.days)  # e.g. FRI -> out of range, flagged by the validator
        else:
            d = p.days.index(s.day)
        out.append(Placement(s.unit_key, s.occurrence, s.teacher_id, s.room_id, d * S + s.slot, s.id))
    return out


def _map_reference(ref_tt: m.Timetable, p: Problem, free_groups: set[int] | None = None
                   ) -> dict[tuple[str, int], tuple[int, int | None]]:
    """Map a reference timetable onto the new time grid (same day, nearest slot by start time).
    Sessions of ``free_groups`` are left out, so only they are re-optimised (localised regeneration)."""
    S = len(p.slots)
    out = {}
    for s in ref_tt.sessions:
        if free_groups and any(g.id in free_groups for g in s.groups):
            continue
        if s.day not in p.days or s.slot >= len(ref_tt.slots):
            continue
        d = p.days.index(s.day)
        if len(p.slots) >= len(ref_tt.slots):
            si = s.slot
        else:
            start = to_min(ref_tt.slots[s.slot]["start"])
            si = min(range(S), key=lambda j: abs(to_min(p.slots[j].start) - start))
        out[(s.unit_key, s.occurrence)] = (d * S + si, s.room_id)
    return out


def generate(db: Session, params: dict, progress=None, stop_event: threading.Event | None = None) -> int:
    t_total = time.perf_counter()
    st = settings(db)
    mode = params.get("mode", "normal")
    ts = st["timeslots_ramadan" if mode == "ramadan" else "timeslots_normal"]
    inst = st["institution"]
    period = params.get("period") or inst.get("current_period", "odd")
    year = params.get("academic_year") or inst["academic_year"]
    weights = {**st["weights"], **(params.get("weights") or {})}
    rest_policy = params.get("rest_policy") or st["rest_day"]["policy"]
    rest_days = params.get("preferred_rest_days") or st["rest_day"]["preferred"]
    workers = int(params.get("workers") or default_workers())
    time_limit = float(params.get("time_limit") or 30)
    dept = db.scalar(select(m.Department).order_by(m.Department.id))
    ref_tt = db.get(m.Timetable, params["reference_timetable_id"]) if params.get("reference_timetable_id") else None
    normal_minutes = to_min(st["timeslots_normal"]["slots"][0]["end"]) - to_min(st["timeslots_normal"]["slots"][0]["start"])

    def report(phase, **kw):
        if progress:
            progress({"phase": phase, **kw})

    report("loading", message="Loading department data")
    p = build_problem(db, dept.id, period, year, ts["slots"], ts["days"], ts["opening"], ts["closing"],
                      rest_policy, rest_days, st["limits"]["max_daily_sessions"],
                      capacity_slot_minutes=normal_minutes)

    report("teachers", message="Stage 1: optimising teacher allocation (CP-SAT)")
    if ref_tt is not None:
        fixed = {s.unit_key: s.teacher_id for s in ref_tt.sessions}
        if params.get("free_group_ids"):
            fg = set(params["free_group_ids"])
            fixed = {k: v for k, v in fixed.items()
                     if not any(g in fg for g in (p.units[k].group_ids if k in p.units else []))}
        missing = [k for k in p.units if k not in fixed]
        assignment = assign_teachers(p, fixed=fixed, time_limit=10, workers=workers)
        assignment["preserved_from_reference"] = len(p.units) - len(missing)
    else:
        assignment = assign_teachers(p, time_limit=min(15.0, max(3.0, time_limit / 4)), workers=workers)
    teacher_of = assignment["assignment"]
    issues = precheck(p, assignment)

    report("baseline", message="Building greedy baseline for benchmarking")
    base_pl, base_time = greedy_schedule(p, teacher_of)
    free_groups = set(params.get("free_group_ids") or [])
    reference = _map_reference(ref_tt, p, free_groups) if ref_tt is not None else None
    base_eval = evaluate(p, base_pl, weights, ts.get("slot_penalty"), reference,
                         st["limits"]["comfortable_daily_sessions"], st["limits"]["max_consecutive"])
    base_val = validate(p, base_pl)

    hint = None
    if reference:
        hint = [Placement(k, o, teacher_of.get(k, -1), r, t) for (k, o), (t, r) in reference.items()]
    elif params.get("warm_start", True):
        hint = base_pl

    report("solving", message="Stage 2: CP-SAT timetable optimisation", time_limit=time_limit)
    cfg = SolveConfig(weights=weights, time_limit=time_limit, workers=workers,
                      slot_penalty=ts.get("slot_penalty"),
                      comfortable_daily=st["limits"]["comfortable_daily_sessions"],
                      max_consecutive=st["limits"]["max_consecutive"],
                      strict=bool(params.get("strict")), reference=reference, hint=hint,
                      progress=(lambda pt:
                                report("solving", **{k: v for k, v in pt.items() if k != "phase"},
                                       search_phase=pt["phase"])),
                      stop_event=stop_event)
    res = solve_timetable(p, teacher_of, cfg)
    placements = res["placements"]

    report("validating", message="Independent validation of all hard constraints")
    val = validate(p, placements) if placements else None
    ev = evaluate(p, placements, weights, ts.get("slot_penalty"), reference,
                  st["limits"]["comfortable_daily_sessions"], st["limits"]["max_consecutive"]) if placements else None

    unscheduled = []
    for key in assignment["unassigned"]:
        u = p.units[key]
        unscheduled.append({"unit_key": key, "module_id": u.module_id, "type": u.type, "count": u.n,
                            "reason": next((i["message"] for i in issues if i["entity"] == u.label), "No teacher")})
    for key, occ in res["unscheduled"]:
        u = p.units[key]
        unscheduled.append({"unit_key": key, "module_id": u.module_id, "type": u.type, "count": 1,
                            "reason": explain_session(p, key, teacher_of[key], placements)})

    counterfactual = []
    if unscheduled and params.get("counterfactual", True) and not (stop_event and stop_event.is_set()):
        report("diagnosing", message="Counterfactual analysis of blocking constraints")
        for fam, label in (("teacher_availability", "Teacher availability"),
                           ("five_day", "Five-day / rest-day rule"),
                           ("room_capacity", "Room capacity")):
            c2 = SolveConfig(weights={}, time_limit=min(8.0, time_limit / 3), workers=workers,
                             relax={fam}, hint=placements)
            r2 = solve_timetable(p, teacher_of, c2)
            gain = len(r2["placements"]) - len(placements)
            counterfactual.append({"family": fam, "label": label, "status": r2["status"],
                                   "additional_sessions": max(0, gain),
                                   "verdict": "blocking" if gain > 0 else "not blocking"})

    days_cnt = {d: 0 for d in p.days}
    for pl in placements:
        days_cnt[p.days[p.day_slot(pl.t)[0]]] += 1

    status = res["status"] if placements else ("INFEASIBLE" if res["status"] in ("INFEASIBLE", "MODEL_INVALID")
                                                else "NO_SOLUTION")
    if placements and assignment["unassigned"]:
        status = "PARTIAL"
    stats = {
        "params": {"period": period, "mode": mode, "time_limit": time_limit, "workers": workers,
                   "rest_policy": rest_policy, "preferred_rest_days": rest_days, "strict": bool(params.get("strict")),
                   "max_daily_sessions": st["limits"]["max_daily_sessions"],
                   "capacity_slot_minutes": normal_minutes,
                   "reference_timetable_id": ref_tt.id if ref_tt else None},
        "status": status,
        "proven_optimal": res["proven_optimal"],
        "required_sessions": sum(u.n for u in p.units.values()),
        "scheduled_sessions": len(placements),
        "unscheduled_sessions": sum(x["count"] for x in unscheduled),
        "objective": res["objective"], "soft_objective": res["soft_objective"], "best_bound": res["best_bound"],
        "gap_pct": (round(100 * max(0.0, res["objective"] - res["best_bound"]) / max(abs(res["objective"]), 1), 2)
                    if res["objective"] is not None and res["best_bound"] is not None else None),
        "terms": res["terms"],
        "evaluation": ev, "validation": val,
        "solver": {"wall_time_s": res["wall_time_s"], "build_time_s": res["build_time_s"], **res["search"],
                   **res["model_size"], "peak_rss_mb": res["peak_rss_mb"]},
        "teacher_stage": {k: assignment[k] for k in ("status", "time_s", "objective") if k in assignment}
        | {"units": len(p.units), "assigned": len(teacher_of), "unassigned": len(assignment["unassigned"]),
           "preserved_from_reference": assignment.get("preserved_from_reference")},
        "trace": res["trace"],
        "baseline": {"algorithm": "first-fit greedy (most-constrained first)", "time_s": round(base_time, 4),
                     "scheduled": len(base_pl), "evaluation": base_eval,
                     "conflicts": base_val["conflicts"], "hard_constraints_ok": base_val["hard_constraints_ok"],
                     "failed_checks": [c["code"] for c in base_val["checks"] if not c["passed"]]},
        "issues": issues,
        "unscheduled": unscheduled,
        "counterfactual": counterfactual,
        "daily_distribution": days_cnt,
        "total_time_s": round(time.perf_counter() - t_total, 3),
        "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
    }
    name = params.get("name") or f"{'Ramadan' if mode == 'ramadan' else 'Timetable'} {period.upper()} {datetime.now():%Y-%m-%d %H:%M}"
    tt = m.Timetable(department_id=dept.id, name=name[:160], period=period, academic_year=year, mode=mode,
                     status=status, slots=[{"start": s.start, "end": s.end} for s in p.slots], days=p.days,
                     weights=weights, stats=stats, source_timetable_id=ref_tt.id if ref_tt else None)
    db.add(tt)
    db.flush()
    S = len(p.slots)
    for pl in placements:
        u = p.units[pl.unit_key]
        d, s = divmod(pl.t, S)
        ss = m.ScheduledSession(timetable_id=tt.id, module_id=u.module_id, teacher_id=pl.teacher_id,
                                room_id=pl.room_id, session_type=u.type, unit_key=u.key, occurrence=pl.occurrence,
                                day=p.days[d], slot=s, origin="optimizer")
        db.add(ss)
        db.flush()
        for g in u.group_ids:
            db.add(m.ScheduledSessionGroup(session_id=ss.id, group_id=g))
    for x in unscheduled:
        db.add(m.UnscheduledSession(timetable_id=tt.id, unit_key=x["unit_key"], module_id=x["module_id"],
                                    session_type=x["type"], reason=x["reason"][:2000]))
    should_activate = params.get("activate", True) and placements and val and val["hard_constraints_ok"]
    if should_activate:
        for other in db.scalars(select(m.Timetable).where(m.Timetable.mode == mode,
                                                          m.Timetable.period == period,
                                                          m.Timetable.is_active.is_(True))):
            other.is_active = False
        tt.is_active = True
    db.add(m.AuditLog(username=params.get("username", "system"), action="generate", entity="timetable",
                      entity_id=str(tt.id), details={"status": status, "scheduled": len(placements),
                                                     "time_s": stats["total_time_s"]}))
    db.commit()
    report("done", message="Finished", timetable_id=tt.id, status=status)
    return tt.id


class Job:
    def __init__(self, params: dict):
        self.id = uuid.uuid4().hex[:12]
        self.params = params
        self.state = "queued"
        self.phase = "queued"
        self.message = ""
        self.trace: list[dict] = []
        self.timetable_id: int | None = None
        self.error: str | None = None
        self.started = time.time()
        self.stop_event = threading.Event()

    def as_dict(self) -> dict:
        return {"id": self.id, "state": self.state, "phase": self.phase, "message": self.message,
                "trace": self.trace[-200:], "timetable_id": self.timetable_id, "error": self.error,
                "elapsed_s": round(time.time() - self.started, 1),
                "time_limit": self.params.get("time_limit")}


class JobManager:
    def __init__(self):
        self.jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._running = threading.Semaphore(1)  # one heavy optimisation at a time on a laptop

    def submit(self, params: dict, session_factory) -> Job:
        job = Job(params)
        with self._lock:
            self.jobs[job.id] = job
            if len(self.jobs) > 50:
                for k in list(self.jobs)[:-50]:
                    self.jobs.pop(k)

        def run():
            with self._running:
                job.state = "running"
                db = session_factory()
                try:
                    def prog(ev):
                        job.phase = ev.get("phase", job.phase)
                        if "message" in ev:
                            job.message = ev["message"]
                        if "objective" in ev:
                            job.trace.append({k: ev.get(k) for k in ("t", "search_phase", "objective", "bound", "scheduled",
                                                                   "soft_objective")})
                    job.timetable_id = generate(db, params, prog, job.stop_event)
                    job.state = "done"
                except Exception as exc:  # report, never crash the server
                    db.rollback()
                    job.state = "error"
                    job.error = f"{type(exc).__name__}: {exc}"[:500]
                finally:
                    db.close()

        threading.Thread(target=run, daemon=True, name=f"solve-{job.id}").start()
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)


jobs = JobManager()
