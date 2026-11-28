"""Independent schedule evaluation and hard-constraint validation.

This module deliberately shares no code with the CP-SAT model: every solution
(optimised, baseline greedy, manually corrected) is re-checked here from first
principles, so the reported validation is a genuine verification.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from .problem import Problem, to_min


@dataclass(frozen=True)
class Placement:
    unit_key: str
    occurrence: int
    teacher_id: int
    room_id: int | None
    t: int  # time index = day_idx * n_slots + slot_idx
    session_id: int | None = None


def slot_penalties(p: Problem, configured: list[int] | None) -> list[int]:
    n = len(p.slots)
    if configured and len(configured) == n:
        return [int(x) for x in configured]
    # sensible default: first slot mildly, last slot more strongly penalised
    pen = [0] * n
    if n >= 3:
        pen[0], pen[-1] = 1, 2
    return pen


def _occupancy(p: Problem, placements: list[Placement]):
    g_occ: dict[int, dict[int, list[Placement]]] = defaultdict(lambda: defaultdict(list))
    t_occ: dict[int, dict[int, list[Placement]]] = defaultdict(lambda: defaultdict(list))
    r_occ: dict[int, dict[int, list[Placement]]] = defaultdict(lambda: defaultdict(list))
    for pl in placements:
        u = p.units.get(pl.unit_key)
        if not u:
            continue
        for g in u.group_ids:
            g_occ[g][pl.t].append(pl)
        t_occ[pl.teacher_id][pl.t].append(pl)
        if pl.room_id is not None:
            r_occ[pl.room_id][pl.t].append(pl)
    return g_occ, t_occ, r_occ


def _gaps(vec: list[int]) -> int:
    gaps = 0
    for j in range(1, len(vec) - 1):
        if not vec[j] and any(vec[:j]) and any(vec[j + 1:]):
            gaps += 1
    return gaps


def evaluate(p: Problem, placements: list[Placement], weights: dict, slot_penalty: list[int] | None = None,
             reference: dict[tuple[str, int], tuple[int, int | None]] | None = None,
             comfortable: int = 3, max_consecutive: int = 3) -> dict:
    """Compute every soft-constraint term exactly as defined in the CP-SAT objective."""
    S, D = len(p.slots), len(p.days)
    pen = slot_penalties(p, slot_penalty)
    g_occ, t_occ, _ = _occupancy(p, placements)
    terms = defaultdict(int)
    blocks = p.contiguous_blocks()

    for g in p.groups:
        demand = p.group_demand(g)
        target = math.ceil(demand / max(p.study_days_required, 1)) if demand else 0
        for d in range(D):
            vec = [1 if g_occ[g].get(p.t(d, s)) else 0 for s in range(S)]
            load = sum(vec)
            terms["student_gaps"] += _gaps(vec)
            terms["daily_balance"] += max(0, load - target)
            terms["heavy_days"] += max(0, load - comfortable)
            for b in blocks:
                for i in range(0, len(b) - max_consecutive):
                    window = b[i:i + max_consecutive + 1]
                    terms["consecutive"] += max(0, sum(vec[j] for j in window) - max_consecutive)
            rooms = {pl.room_id for s in range(S) for pl in g_occ[g].get(p.t(d, s), []) if pl.room_id is not None}
            if rooms:
                terms["room_changes"] += len(rooms) - 1
            if p.rest_policy == "prefer" and p.days[d] in p.preferred_rest_days and load > 0:
                terms["rest_day"] += 1
    for k in p.teachers:
        for d in range(D):
            vec = [1 if t_occ[k].get(p.t(d, s)) else 0 for s in range(S)]
            terms["teacher_gaps"] += _gaps(vec)
    for pl in placements:
        u = p.units.get(pl.unit_key)
        if not u:
            continue
        _, s = p.day_slot(pl.t)
        terms["time_preference"] += pen[s]
        if pl.t in p.teachers.get(pl.teacher_id, _EmptyT).avoid:
            terms["teacher_preferences"] += 1
        if pl.room_id is not None and pl.room_id in p.rooms:
            terms["unused_capacity"] += max(0, p.rooms[pl.room_id].capacity - u.size) // 10
        if reference is not None:
            ref = reference.get((pl.unit_key, pl.occurrence))
            if ref is not None:
                terms["stability"] += int(ref[0] != pl.t) + int(ref[1] != pl.room_id)
    weighted = sum(int(weights.get(k, 0)) * v for k, v in terms.items())
    required = sum(u.n for u in p.units.values())
    return {
        "terms": dict(terms),
        "weighted_objective": weighted,
        "scheduled": len(placements),
        "required": required,
        "unscheduled": max(0, required - len(placements)),
    }


class _EmptyT:
    avoid: set = set()
    blocked: set = set()


CHECKS = [
    ("H1", "No teacher teaches two sessions simultaneously"),
    ("H2", "No student group attends two sessions simultaneously"),
    ("H3", "No room hosts two sessions simultaneously"),
    ("H4", "Room capacity accommodates the audience"),
    ("H5", "Teachers only teach declared qualified modules / session types"),
    ("H6", "Teacher academic-level authorisations respected"),
    ("H7", "Required room type and equipment matched"),
    ("H8", "No academic session on Friday"),
    ("H9", "Every group studies exactly five days with one rest day"),
    ("H10", "Sessions within daily opening and closing hours"),
    ("H11", "Weekly module session requirements fulfilled"),
    ("H12", "No overlap between course, TD, TP and online sessions of a group"),
    ("H13", "Teacher and room availability respected"),
    ("H14", "All resources belong to the department's authorised pool"),
    ("H15", "Each teaching unit keeps one teacher; weekly capacity respected"),
]


def validate(p: Problem, placements: list[Placement], max_examples: int = 25) -> dict:
    v: dict[str, list[str]] = {code: [] for code, _ in CHECKS}
    g_occ, t_occ, r_occ = _occupancy(p, placements)
    S = len(p.slots)

    def add(code: str, msg: str):
        if len(v[code]) < max_examples:
            v[code].append(msg)
        counts[code] += 1

    counts: dict[str, int] = defaultdict(int)

    for k, by_t in t_occ.items():
        for t, pls in by_t.items():
            if len(pls) > 1:
                name = p.teachers[k].name if k in p.teachers else f"teacher #{k}"
                add("H1", f"{name} has {len(pls)} sessions at {p.time_label(t)}: "
                          + ", ".join(p.units[x.unit_key].label for x in pls if x.unit_key in p.units))
    for g, by_t in g_occ.items():
        for t, pls in by_t.items():
            if len(pls) > 1:
                types = {p.units[x.unit_key].type for x in pls}
                gname = p.groups[g].name if g in p.groups else f"group #{g}"
                add("H2", f"{gname} has {len(pls)} sessions at {p.time_label(t)}")
                if len(types) > 1:
                    add("H12", f"{gname}: {'/'.join(sorted(types))} overlap at {p.time_label(t)}")
    for r, by_t in r_occ.items():
        for t, pls in by_t.items():
            if len(pls) > 1:
                code = p.rooms[r].code if r in p.rooms else f"room #{r}"
                add("H3", f"Room {code} double-booked at {p.time_label(t)}")

    unit_teachers: dict[str, set[int]] = defaultdict(set)
    unit_count: dict[str, int] = defaultdict(int)
    teacher_load: dict[int, int] = defaultdict(int)
    for pl in placements:
        u = p.units.get(pl.unit_key)
        if not u:
            add("H11", f"Session {pl.unit_key} no longer matches any module requirement")
            continue
        unit_teachers[u.key].add(pl.teacher_id)
        unit_count[u.key] += 1
        teacher_load[pl.teacher_id] += 1
        d, s = p.day_slot(pl.t)
        if not (0 <= d < len(p.days)) or not (0 <= s < S):
            add("H10", f"{u.label}: invalid time index {pl.t}")
            continue
        day = p.days[d]
        if day == "FRI":
            add("H8", f"{u.label} scheduled on Friday")
        sl = p.slots[s]
        if to_min(sl.start) < to_min(p.opening) or to_min(sl.end) > to_min(p.closing):
            add("H10", f"{u.label} at {sl.start}-{sl.end} outside {p.opening}-{p.closing}")
        t = p.teachers.get(pl.teacher_id)
        if t is None:
            add("H14", f"{u.label}: teacher #{pl.teacher_id} is not in the department pool")
        else:
            if u.type not in t.quals.get(u.module_id, set()):
                add("H5", f"{t.name} is not qualified for {u.label}")
            if t.levels and u.level not in t.levels:
                add("H6", f"{t.name} is not authorised for level {u.level} ({u.label})")
            if pl.t in t.blocked:
                add("H13", f"{t.name} unavailable at {p.time_label(pl.t)} ({u.label})")
        if u.online:
            if pl.room_id is not None:
                add("H7", f"{u.label} is online but has a room")
        else:
            r = p.rooms.get(pl.room_id) if pl.room_id is not None else None
            if pl.room_id is None:
                add("H7", f"{u.label} has no room")
            elif r is None:
                add("H14", f"{u.label}: room #{pl.room_id} outside the authorised resource pool")
            else:
                if r.capacity < u.size:
                    add("H4", f"{r.code} ({r.capacity} seats) too small for {u.label} ({u.size} students)")
                if r.type != u.room_type:
                    add("H7", f"{u.label} needs {u.room_type}, got {r.code} ({r.type})")
                missing = u.equipment - r.equipment
                if missing:
                    add("H7", f"{r.code} lacks {', '.join(sorted(missing))} for {u.label}")
                if pl.t in r.blocked:
                    add("H13", f"Room {r.code} unavailable/reserved at {p.time_label(pl.t)}")

    for key, u in p.units.items():
        c = unit_count.get(key, 0)
        if c != u.n:
            add("H11", f"{u.label} for {', '.join(p.groups[g].name for g in u.group_ids[:3])}: "
                       f"{c}/{u.n} weekly sessions scheduled")
        if len(unit_teachers.get(key, ())) > 1:
            add("H15", f"{u.label} is split between {len(unit_teachers[key])} teachers")
    for k, n in teacher_load.items():
        t = p.teachers.get(k)
        if t and n > t.capacity_sessions:
            add("H15", f"{t.name} teaches {n} sessions (capacity {t.capacity_sessions})")

    for g, grp in p.groups.items():
        if p.group_demand(g) < p.study_days_required:
            continue  # reported by the pre-solve analysis (cannot fill five days)
        days_used = {p.day_slot(t)[0] for t in g_occ.get(g, {})}
        if len(days_used) != p.study_days_required:
            add("H9", f"{grp.name} studies {len(days_used)} day(s) instead of {p.study_days_required}")
        if p.rest_policy == "fixed":
            for d in days_used:
                if p.days[d] in p.preferred_rest_days:
                    add("H9", f"{grp.name} studies on its fixed rest day {p.days[d]}")

    checks = []
    for code, name in CHECKS:
        checks.append({"code": code, "name": name, "passed": counts.get(code, 0) == 0,
                       "violations": counts.get(code, 0), "examples": v[code]})
    hard_ok = all(c["passed"] for c in checks if c["code"] != "H11")
    return {"passed": all(c["passed"] for c in checks), "hard_constraints_ok": hard_ok,
            "conflicts": sum(counts.get(c, 0) for c in ("H1", "H2", "H3")),
            "total_violations": sum(counts.values()), "checks": checks}
