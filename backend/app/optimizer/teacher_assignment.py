"""Stage 1 – intelligent teacher allocation (CP-SAT).

Assigns one qualified, level-authorised teacher to every teaching unit
(all weekly sessions of a unit are taught by the same teacher) while respecting
weekly teaching capacity, available time and the maximum number of groups.

Objective: balanced workload (relative to each teacher's capacity), fewer
distinct modules per teacher (fewer preparations) and pedagogical continuity
(the lecturer of a module also teaches some of its TD/TP).
Units that cannot be covered are reported, never silently assigned.
"""
from __future__ import annotations

import time

from ortools.sat.python import cp_model

from .problem import Problem

UNASSIGNED_PENALTY = 100_000


def assign_teachers(p: Problem, fixed: dict[str, int] | None = None, time_limit: float = 10.0,
                    workers: int = 4) -> dict:
    fixed = fixed or {}
    t0 = time.perf_counter()
    model = cp_model.CpModel()
    a: dict[tuple[str, int], cp_model.IntVar] = {}
    unassigned: dict[str, cp_model.IntVar] = {}
    for u in p.units.values():
        cands = u.teacher_candidates
        if u.key in fixed and fixed[u.key] in p.teachers:
            cands = [fixed[u.key]]
        for k in cands:
            a[u.key, k] = model.NewBoolVar(f"a_{u.key}_{k}")
        un = model.NewBoolVar(f"un_{u.key}")
        unassigned[u.key] = un
        model.AddExactlyOne([a[u.key, k] for k in cands] + [un])

    n_slots_total = p.n_times
    load = {}
    dev_terms = []
    total_demand = sum(u.n for u in p.units.values())
    total_cap = sum(max(t.capacity_sessions, 0) for t in p.teachers.values()) or 1
    ratio = min(1.0, total_demand / total_cap)
    for k, t in p.teachers.items():
        terms = [u.n * a[u.key, k] for u in p.units.values() if (u.key, k) in a]
        if not terms:
            continue
        avail = n_slots_total - len(t.blocked)
        cap = min(t.capacity_sessions, avail)
        lk = model.NewIntVar(0, max(cap, 0), f"load_{k}")
        model.Add(lk == sum(terms))
        load[k] = lk
        # balanced target proportional to the teacher's capacity (x10 for integer precision)
        target10 = int(round(10 * ratio * t.capacity_sessions))
        dev = model.NewIntVar(0, 10 * n_slots_total, f"dev_{k}")
        model.Add(dev >= 10 * lk - target10)
        model.Add(dev >= target10 - 10 * lk)
        dev_terms.append(dev)
        # maximum number of distinct groups taught in TD/TP
        group_vars = {}
        for u in p.units.values():
            if (u.key, k) in a and u.type in ("TD", "TP"):
                for g in u.group_ids:
                    if g not in group_vars:
                        group_vars[g] = model.NewBoolVar(f"tg_{k}_{g}")
                    model.AddImplication(a[u.key, k], group_vars[g])
        if group_vars and t.max_groups > 0:
            model.Add(sum(group_vars.values()) <= t.max_groups)

    # fewer distinct modules per teacher
    prep_terms = []
    for k in p.teachers:
        mods: dict[int, list] = {}
        for u in p.units.values():
            if (u.key, k) in a:
                mods.setdefault(u.module_id, []).append(a[u.key, k])
        for mid, vs in mods.items():
            tm = model.NewBoolVar(f"tm_{k}_{mid}")
            for v in vs:
                model.AddImplication(v, tm)
            prep_terms.append(tm)

    # continuity: lecturer of a module also teaches some of its TD/TP for that section
    cont_terms = []
    for u in p.units.values():
        if u.type != "COURSE":
            continue
        for k in u.teacher_candidates:
            if (u.key, k) not in a:
                continue
            related = [a[v.key, k] for v in p.units.values()
                       if v.module_id == u.module_id and v.type in ("TD", "TP")
                       and set(v.group_ids) <= set(u.group_ids) and (v.key, k) in a]
            if related:
                miss = model.NewBoolVar(f"cont_{u.key}_{k}")
                # miss >= a_course - sum(related)
                model.Add(miss >= a[u.key, k] - sum(related))
                cont_terms.append(miss)

    model.Minimize(UNASSIGNED_PENALTY * sum(unassigned.values()) + 3 * sum(dev_terms)
                   + 4 * sum(prep_terms) + 6 * sum(cont_terms))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = 7
    st = solver.Solve(model)
    elapsed = time.perf_counter() - t0
    result = {"status": solver.StatusName(st), "time_s": round(elapsed, 3), "assignment": {},
              "unassigned": [], "loads": {}}
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        result["unassigned"] = list(p.units)
        return result
    for (key, k), v in a.items():
        if solver.Value(v):
            result["assignment"][key] = k
    for key, v in unassigned.items():
        if solver.Value(v):
            result["unassigned"].append(key)
    for k, lk in load.items():
        result["loads"][k] = solver.Value(lk)
    result["objective"] = solver.ObjectiveValue()
    return result


def explain_unassigned(p: Problem, key: str, loads: dict[int, int]) -> str:
    u = p.units[key]
    if not u.teacher_candidates:
        quals = [t.name for t in p.teachers.values() if u.type in t.quals.get(u.module_id, set())]
        if quals:
            return (f"No teacher qualified for {u.label} is authorised for level {u.level} "
                    f"(qualified but not authorised: {', '.join(quals[:3])}). "
                    f"Suggestion: authorise one of them for {u.level}.")
        return (f"No teacher is declared qualified for {u.label}. "
                f"Suggestion: add a {u.type} qualification for module {u.module_code}.")
    full = []
    for k in u.teacher_candidates:
        t = p.teachers[k]
        full.append(f"{t.name} ({loads.get(k, 0)}/{t.capacity_sessions} sessions)")
    return (f"All qualified teachers lack capacity for {u.n} more session(s): {', '.join(full)}. "
            f"Suggestion: raise a weekly capacity, the max-groups limit, or qualify another teacher.")
