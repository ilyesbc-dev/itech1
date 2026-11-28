"""Feasibility analysis and explanation of scheduling failures.

Three layers:
1. Pre-solve capacity analysis (pigeonhole bounds) – catches impossible data
   before any search: missing qualified teachers, missing rooms, overloaded
   groups/teachers/room types.
2. Per-session explanation – for each unscheduled session, which resource
   blocks every candidate time.
3. Counterfactual re-solves – the model is re-solved with one family of hard
   constraints relaxed to measure which family actually causes infeasibility
   (used only for diagnosis; the relaxed solution is never stored).
"""
from __future__ import annotations

from collections import defaultdict

from .evaluate import Placement
from .problem import Problem
from .teacher_assignment import explain_unassigned


def _issue(code, severity, entity, message, suggestion=""):
    return {"code": code, "severity": severity, "entity": entity, "message": message, "suggestion": suggestion}


def precheck(p: Problem, assignment: dict) -> list[dict]:
    out: list[dict] = list(p.issues)
    S = len(p.slots)
    teacher_of = assignment["assignment"]
    for key in assignment.get("unassigned", []):
        u = p.units[key]
        out.append(_issue("H5", "error", f"{u.label}", explain_unassigned(p, key, assignment.get("loads", {}))))
    for u in p.units.values():
        if u.online:
            continue
        if not u.room_candidates:
            same_type = [r for r in p.rooms.values() if r.type == u.room_type]
            if not same_type:
                msg = f"No room of type {u.room_type} exists in the department pool"
                sug = f"Add a {u.room_type} room or change the module's required room type"
            else:
                maxcap = max(r.capacity for r in same_type)
                with_eq = [r for r in same_type if u.equipment <= r.equipment]
                if not with_eq:
                    msg = f"No {u.room_type} has the equipment {sorted(u.equipment)}"
                    sug = "Equip a room or relax the module equipment requirement"
                else:
                    msg = f"Audience of {u.size} students exceeds the largest {u.room_type} ({maxcap} seats)"
                    sug = "Split the section, use a larger hall, or mark a bigger room as shared"
            out.append(_issue("H4/H7", "error", u.label, msg, sug))
    for g, grp in p.groups.items():
        dem = p.group_demand(g)
        if dem == 0:
            continue
        cap = p.study_days_required * min(S, p.max_daily_sessions)
        if dem > cap:
            out.append(_issue("H9", "error", grp.name,
                              f"{dem} weekly sessions exceed {cap} available slots over 5 study days",
                              "Reduce weekly sessions or add a time slot"))
        if dem < p.study_days_required:
            out.append(_issue("H9", "warning", grp.name,
                              f"Only {dem} weekly sessions: cannot occupy five study days",
                              "Add sessions (e.g. an online session) or relax the five-day rule"))
    load: dict[int, int] = defaultdict(int)
    for key, k in teacher_of.items():
        load[k] += p.units[key].n
    for k, n in load.items():
        t = p.teachers[k]
        avail = p.n_times - len(t.blocked)
        if n > avail:
            out.append(_issue("H13", "error", t.name, f"Assigned {n} sessions but only {avail} available slots",
                              "Extend the teacher's availability or reassign units"))
    demand_by_type: dict[str, int] = defaultdict(int)
    for u in p.units.values():
        if not u.online and u.key in teacher_of:
            demand_by_type[u.room_type] += u.n
    for rtype, dem in demand_by_type.items():
        supply = sum(p.n_times - len(r.blocked) for r in p.rooms.values() if r.type == rtype)
        if dem > supply:
            out.append(_issue("H3", "error", rtype, f"{dem} sessions need {rtype} but only {supply} room-slots exist",
                              f"Add {rtype} rooms or reduce sessions requiring them"))
        elif supply and dem / supply > 0.85:
            out.append(_issue("H3", "warning", rtype, f"{rtype} rooms {dem}/{supply} slots used ({dem / supply:.0%})",
                              "Very tight – consider adding rooms of this type"))
    return out


def explain_session(p: Problem, key: str, teacher_id: int, placements: list[Placement]) -> str:
    u = p.units[key]
    tch = p.teachers[teacher_id]
    busy_t = {pl.t for pl in placements if pl.teacher_id == teacher_id}
    busy_g = {pl.t for pl in placements for g in p.units[pl.unit_key].group_ids if g in u.group_ids}
    busy_r = defaultdict(set)
    for pl in placements:
        if pl.room_id is not None:
            busy_r[pl.room_id].add(pl.t)
    reasons = defaultdict(int)
    for t in range(p.n_times):
        if t in tch.blocked:
            reasons["teacher unavailable"] += 1
        elif t in busy_t:
            reasons["teacher busy"] += 1
        elif t in busy_g:
            reasons["group busy"] += 1
        elif not u.online and not any(t not in busy_r[r] and t not in p.rooms[r].blocked for r in u.room_candidates):
            reasons["no suitable room free"] += 1
        else:
            reasons["would break five-day / daily-load rule"] += 1
    parts = ", ".join(f"{k}: {v}" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]))
    main = max(reasons, key=reasons.get) if reasons else "unknown"
    sug = {
        "teacher unavailable": f"extend {tch.name}'s availability or assign another qualified teacher",
        "teacher busy": f"{tch.name} is saturated – move one of their units to a colleague",
        "group busy": "the group's week is saturated – reduce its weekly sessions",
        "no suitable room free": f"add/free a {u.room_type} with ≥{u.size} seats",
        "would break five-day / daily-load rule": "relax the rest-day policy or the daily session limit",
    }.get(main, "")
    return f"Blocked across {p.n_times} time slots ({parts}). Suggestion: {sug}."
