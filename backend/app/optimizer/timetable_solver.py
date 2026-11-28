"""Stage 2 – CP-SAT timetable optimisation.

Decision variables
    x[s, t, r] = 1  if session s is held at time t (day x slot) in room r
                    (online sessions have no room dimension).
Teachers come from stage 1 (teacher_assignment), so every variable already
respects qualification, level authorisation and teacher availability; rooms are
pre-filtered by type, capacity, equipment, availability and resource pool.

Hard constraints (never traded for soft-constraint gains)
    * each session scheduled exactly once (strict) / at most once with a
      lexicographically dominant penalty (partial mode, reported as PARTIAL)
    * room, group and teacher no-overlap at every time
    * exactly five study days (one rest day) per group, optional fixed rest day
    * maximum daily sessions per group
Soft constraints: weighted sum of the terms in settings_defaults.WEIGHT_INFO.
"""
from __future__ import annotations

import math
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable

from ortools.sat.python import cp_model

from .evaluate import Placement, slot_penalties
from .problem import Problem

UNSCHEDULED_PENALTY = 100_000


def peak_rss_mb() -> float:
    """Peak resident memory of this process (portable: Linux/macOS via resource, Windows via psutil)."""
    try:
        import resource  # Unix only
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        import sys
        return round(rss / (1024 * 1024) if sys.platform == "darwin" else rss / 1024, 1)
    except ImportError:
        import psutil
        mi = psutil.Process().memory_info()
        return round(getattr(mi, "peak_wset", mi.rss) / 2**20, 1)


@dataclass
class SolveConfig:
    weights: dict
    time_limit: float = 30.0
    workers: int = 4
    slot_penalty: list[int] | None = None
    comfortable_daily: int = 3
    max_consecutive: int = 3
    strict: bool = False
    seed: int = 11
    reference: dict[tuple[str, int], tuple[int, int | None]] | None = None
    hint: list[Placement] | None = None
    relax: set[str] = field(default_factory=set)  # counterfactual diagnosis only
    progress: Callable[[dict], None] | None = None
    stop_event: threading.Event | None = None


class _Progress(cp_model.CpSolverSolutionCallback):
    """Streams every improving solution (time, objective, bound) to the UI and
    supports cancellation. In phase 1 it stops as soon as nothing is missing."""

    def __init__(self, cfg: SolveConfig, t0: float, n_sessions: int, x_vars, phase: str, trace: list,
                 stop_when_complete: bool = False):
        super().__init__()
        self.cfg, self.t0, self.n, self.phase = cfg, t0, n_sessions, phase
        self.trace = trace
        self._vars = x_vars
        self.stop_when_complete = stop_when_complete

    def on_solution_callback(self):
        scheduled = sum(self.Value(v) for v in self._vars)
        obj = self.ObjectiveValue()
        point = {"t": round(time.perf_counter() - self.t0, 3), "phase": self.phase, "scheduled": scheduled,
                 "objective": obj, "bound": self.BestObjectiveBound(),
                 "soft_objective": obj if self.phase == "optimisation" else None}
        self.trace.append(point)
        if self.cfg.progress:
            self.cfg.progress(point)
        if self.cfg.stop_event is not None and self.cfg.stop_event.is_set():
            self.StopSearch()
        elif self.stop_when_complete and scheduled == self.n:
            self.StopSearch()  # zero missing sessions is provably optimal for phase 1


def solve_timetable(p: Problem, teacher_of: dict[str, int], cfg: SolveConfig) -> dict:
    t_build = time.perf_counter()
    S, D, T = len(p.slots), len(p.days), p.n_times
    W = {k: int(v) for k, v in cfg.weights.items()}
    pen = slot_penalties(p, cfg.slot_penalty)
    model = cp_model.CpModel()
    zero = model.NewConstant(0)

    sessions = [(u.key, i) for u in p.units.values() if u.key in teacher_of for i in range(u.n)]
    rest_fixed = {p.days.index(d) for d in p.preferred_rest_days if d in p.days} if p.rest_policy == "fixed" else set()

    x: dict[tuple[int, int, int | None], cp_model.IntVar] = {}
    by_session: dict[int, list] = defaultdict(list)
    by_room_t: dict[tuple[int, int], list] = defaultdict(list)
    by_group_t: dict[tuple[int, int], list] = defaultdict(list)
    by_teacher_t: dict[tuple[int, int], list] = defaultdict(list)
    by_group_day_room: dict[tuple[int, int, int], list] = defaultdict(list)
    linear_terms: dict[str, list] = defaultdict(list)

    for si, (key, occ) in enumerate(sessions):
        u = p.units[key]
        k = teacher_of[key]
        tch = p.teachers[k]
        if u.online:
            rooms = [None]
        elif "room_capacity" in cfg.relax:
            rooms = [r.id for r in p.rooms.values() if r.type == u.room_type and u.equipment <= r.equipment]
        else:
            rooms = u.room_candidates
        ref = cfg.reference.get((key, occ)) if cfg.reference else None
        for t in range(T):
            d, s = divmod(t, S)
            if d in rest_fixed and "five_day" not in cfg.relax:
                continue
            if t in tch.blocked and "teacher_availability" not in cfg.relax:
                continue
            for r in rooms:
                if r is not None and t in p.rooms[r].blocked:
                    continue
                v = model.NewBoolVar(f"x{si}_{t}_{r}")
                x[si, t, r] = v
                by_session[si].append(v)
                by_teacher_t[k, t].append(v)
                for g in u.group_ids:
                    by_group_t[g, t].append(v)
                    if r is not None:
                        by_group_day_room[g, d, r].append(v)
                if r is not None:
                    by_room_t[r, t].append(v)
                    waste = max(0, p.rooms[r].capacity - u.size) // 10
                    if waste:
                        linear_terms["unused_capacity"].append(waste * v)
                if pen[s]:
                    linear_terms["time_preference"].append(pen[s] * v)
                if t in tch.avoid:
                    linear_terms["teacher_preferences"].append(v)
                if ref is not None:
                    diff = int(ref[0] != t) + int(ref[1] != r)
                    if diff:
                        linear_terms["stability"].append(diff * v)

    all_x = []
    missing = []
    for si in range(len(sessions)):
        vs = by_session.get(si, [])
        if cfg.strict:
            if vs:
                model.AddExactlyOne(vs)
            else:
                model.AddBoolOr([])  # no feasible (time, room): the strict model is infeasible
        else:
            miss = model.NewBoolVar(f"miss{si}")
            model.AddExactlyOne(vs + [miss])
            missing.append(miss)
        all_x.extend(vs)
    for vs in by_room_t.values():
        if len(vs) > 1:
            model.AddAtMostOne(vs)

    G: dict[tuple[int, int], object] = {}
    for g in p.groups:
        for t in range(T):
            vs = by_group_t.get((g, t))
            if vs:
                b = model.NewBoolVar(f"G{g}_{t}")
                model.Add(b == sum(vs))  # also enforces group no-overlap
                G[g, t] = b
            else:
                G[g, t] = zero
    TT: dict[tuple[int, int], object] = {}
    for k in p.teachers:
        for t in range(T):
            vs = by_teacher_t.get((k, t))
            if vs:
                b = model.NewBoolVar(f"T{k}_{t}")
                model.Add(b == sum(vs))  # teacher no-overlap
                TT[k, t] = b
            else:
                TT[k, t] = zero

    aux_terms: dict[str, list] = defaultdict(list)
    blocks = p.contiguous_blocks()

    def gaps_of(vec, tag):
        out = []
        if S < 3:
            return out
        pre = [None] * S
        suf = [None] * S
        pre[0] = zero
        for j in range(1, S):
            b = model.NewBoolVar(f"pre{tag}_{j}")
            model.AddMaxEquality(b, [pre[j - 1], vec[j - 1]])
            pre[j] = b
        suf[S - 1] = zero
        for j in range(S - 2, -1, -1):
            b = model.NewBoolVar(f"suf{tag}_{j}")
            model.AddMaxEquality(b, [suf[j + 1], vec[j + 1]])
            suf[j] = b
        for j in range(1, S - 1):
            gp = model.NewBoolVar(f"gap{tag}_{j}")
            model.Add(gp >= pre[j] + suf[j] - vec[j] - 1)
            out.append(gp)
        return out

    studies: dict[tuple[int, int], object] = {}
    for g, grp in p.groups.items():
        demand = sum(u.n for u in p.units_of_group(g) if u.key in teacher_of)
        if demand == 0:
            continue
        target = math.ceil(p.group_demand(g) / max(p.study_days_required, 1))
        for d in range(D):
            vec = [G[g, p.t(d, s)] for s in range(S)]
            st = model.NewBoolVar(f"study{g}_{d}")
            model.AddMaxEquality(st, vec)
            studies[g, d] = st
            load = sum(vec)
            if p.max_daily_sessions < S:
                model.Add(load <= p.max_daily_sessions)
            if W.get("student_gaps"):
                aux_terms["student_gaps"].extend(gaps_of(vec, f"g{g}_{d}"))
            if W.get("daily_balance"):
                ov = model.NewIntVar(0, S, f"bal{g}_{d}")
                model.Add(ov >= load - target)
                aux_terms["daily_balance"].append(ov)
            if W.get("heavy_days") and cfg.comfortable_daily < S:
                hv = model.NewIntVar(0, S, f"heavy{g}_{d}")
                model.Add(hv >= load - cfg.comfortable_daily)
                aux_terms["heavy_days"].append(hv)
            if W.get("consecutive"):
                L = cfg.max_consecutive
                for b in blocks:
                    for i in range(0, len(b) - L):
                        cv = model.NewIntVar(0, S, f"cons{g}_{d}_{i}")
                        model.Add(cv >= sum(vec[j] for j in b[i:i + L + 1]) - L)
                        aux_terms["consecutive"].append(cv)
            if W.get("room_changes"):
                used = []
                for r in p.rooms:
                    vs = by_group_day_room.get((g, d, r))
                    if vs:
                        ub = model.NewBoolVar(f"used{g}_{d}_{r}")
                        model.AddMaxEquality(ub, vs)
                        used.append(ub)
                if len(used) > 1:
                    has = model.NewBoolVar(f"hasroom{g}_{d}")
                    model.AddMaxEquality(has, used)
                    ch = model.NewIntVar(0, S, f"rch{g}_{d}")
                    model.Add(ch == sum(used) - has)
                    aux_terms["room_changes"].append(ch)
            if p.rest_policy == "prefer" and W.get("rest_day") and p.days[d] in p.preferred_rest_days:
                aux_terms["rest_day"].append(st)
        days_vars = [studies[g, d] for d in range(D)]
        if "five_day" not in cfg.relax:
            if demand >= p.study_days_required:
                model.Add(sum(days_vars) == p.study_days_required)
            else:
                model.Add(sum(days_vars) <= p.study_days_required)
    if W.get("teacher_gaps"):
        for k in p.teachers:
            for d in range(D):
                vec = [TT[k, p.t(d, s)] for s in range(S)]
                if all(v is zero for v in vec):
                    continue
                aux_terms["teacher_gaps"].extend(gaps_of(vec, f"t{k}_{d}"))

    term_exprs = {}
    for name in set(linear_terms) | set(aux_terms):
        expr = sum(linear_terms.get(name, [])) + sum(aux_terms.get(name, []))
        term_exprs[name] = expr
    soft = sum(W.get(name, 0) * expr for name, expr in term_exprs.items() if W.get(name, 0))
    n = len(sessions)

    def new_solver(limit: float) -> cp_model.CpSolver:
        sv = cp_model.CpSolver()
        sv.parameters.max_time_in_seconds = max(0.5, float(limit))
        sv.parameters.num_workers = int(cfg.workers)
        sv.parameters.random_seed = cfg.seed
        # Measured on the demo instance: light presolve reaches full coverage ~3x faster
        # (see tests/benchmark notes); the search itself is unchanged.
        sv.parameters.max_presolve_iterations = 1
        sv.parameters.cp_model_probing_level = 0
        return sv

    build_time = time.perf_counter() - t_build
    proto = model.Proto()
    model_size = {"variables": len(proto.variables), "constraints": len(proto.constraints),
                  "decision_variables": len(x), "sessions": n}
    trace: list[dict] = []
    t0 = time.perf_counter()

    # ---- Phase 1: maximise the number of scheduled sessions (lexicographic priority) ----
    if missing:
        model.Minimize(sum(missing))
    if cfg.hint:
        idx = {s_: i for i, s_ in enumerate(sessions)}
        for pl in cfg.hint:
            si = idx.get((pl.unit_key, pl.occurrence))
            if si is not None and (si, pl.t, pl.room_id) in x:
                model.AddHint(x[si, pl.t, pl.room_id], 1)
    phase1_budget = cfg.time_limit * 0.75  # phase 1 stops as soon as every session is placed
    sv1 = new_solver(phase1_budget)
    cb1 = _Progress(cfg, t0, n, all_x, "feasibility", trace, stop_when_complete=True)
    st1 = sv1.Solve(model, cb1)
    search = {"conflicts": sv1.NumConflicts(), "branches": sv1.NumBranches(), "workers": cfg.workers,
              "time_limit_s": cfg.time_limit, "phase1_s": round(time.perf_counter() - t0, 3)}

    def collect(sv) -> list[Placement]:
        out = []
        for (si, t, r), v in x.items():
            if sv.BooleanValue(v):
                key, occ = sessions[si]
                out.append(Placement(key, occ, teacher_of[key], r, t))
        return out

    if st1 not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": sv1.StatusName(st1), "proven_optimal": False, "placements": [],
                "unscheduled": list(sessions), "objective": None, "soft_objective": None, "best_bound": None,
                "terms": {}, "wall_time_s": round(time.perf_counter() - t0, 3), "build_time_s": round(build_time, 3),
                "search": search, "model_size": model_size, "trace": trace,
                "peak_rss_mb": peak_rss_mb()}
    placements = collect(sv1)
    best_missing = n - len(placements)

    # ---- Phase 2: minimise the weighted soft objective, keeping phase-1 coverage ----
    status_final, sv_final = st1, sv1
    remaining = cfg.time_limit - (time.perf_counter() - t0)
    if W and remaining > 0.5 and not (cfg.stop_event and cfg.stop_event.is_set()):
        if missing:
            model.Add(sum(missing) <= best_missing)
        model.ClearHints()
        for (si, t, r), v in x.items():
            model.AddHint(v, sv1.BooleanValue(v))
        model.ClearObjective()
        model.Minimize(soft)
        sv2 = new_solver(remaining)
        cb2 = _Progress(cfg, t0, n, all_x, "optimisation", trace)
        st2 = sv2.Solve(model, cb2)
        search["conflicts"] += sv2.NumConflicts()
        search["branches"] += sv2.NumBranches()
        if st2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            status_final, sv_final = st2, sv2
            placements = collect(sv2)
    wall = time.perf_counter() - t0
    terms = {}
    for name, expr in term_exprs.items():
        terms[name] = int(sv_final.Value(expr)) if not isinstance(expr, int) else expr
    soft_value = sum(W.get(k, 0) * v for k, v in terms.items())
    status_name = sv_final.StatusName(status_final)
    if len(placements) < n:
        status_name = "PARTIAL"
    scheduled_keys = {(pl.unit_key, pl.occurrence) for pl in placements}
    optimised = sv_final is not sv1
    return {
        "status": status_name,
        "proven_optimal": optimised and status_final == cp_model.OPTIMAL,
        "placements": placements,
        "unscheduled": [s_ for s_ in sessions if s_ not in scheduled_keys],
        "objective": soft_value,
        "soft_objective": soft_value,
        "best_bound": sv_final.BestObjectiveBound() if optimised else None,
        "terms": terms,
        "wall_time_s": round(wall, 3),
        "build_time_s": round(build_time, 3),
        "search": search,
        "model_size": model_size,
        "trace": trace,
        "peak_rss_mb": peak_rss_mb(),
    }
