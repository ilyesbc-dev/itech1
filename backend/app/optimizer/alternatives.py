"""Alternative suggestions for one session of an existing timetable.

Used when an administrator wants to move a session manually or when a
resource becomes unavailable. Every candidate (time, room) or teacher is
checked against all hard constraints of the *whole* timetable, then ranked by
the change in the weighted soft objective (exact re-evaluation, not a heuristic).
"""
from __future__ import annotations

from collections import Counter

from .evaluate import Placement, evaluate, validate
from .problem import Problem

HARD_CODES = ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H9", "H10", "H12", "H13", "H14", "H15")


def violation_profile(p: Problem, placements: list[Placement]) -> Counter:
    rep = validate(p, placements)
    return Counter({c["code"]: c["violations"] for c in rep["checks"] if c["code"] in HARD_CODES})


def introduces_violations(before: Counter, after: Counter) -> list[str]:
    return [code for code in HARD_CODES if after.get(code, 0) > before.get(code, 0)]


def _busy(p: Problem, placements: list[Placement], skip: set[int]):
    bt, bg, br = set(), set(), set()
    for i, pl in enumerate(placements):
        if i in skip:
            continue
        bt.add((pl.teacher_id, pl.t))
        if pl.room_id is not None:
            br.add((pl.room_id, pl.t))
        for g in p.units[pl.unit_key].group_ids:
            bg.add((g, pl.t))
    return bt, bg, br


def _days_ok(p: Problem, placements: list[Placement], groups: list[int]) -> bool:
    S = len(p.slots)
    for g in groups:
        if p.group_demand(g) < p.study_days_required:
            continue
        days = {pl.t // S for pl in placements if g in p.units[pl.unit_key].group_ids}
        if len(days) != p.study_days_required:
            return False
        if p.rest_policy == "fixed" and any(p.days[d] in p.preferred_rest_days for d in days):
            return False
    return True


def move_options(p: Problem, placements: list[Placement], index: int, weights: dict,
                 slot_penalty: list[int] | None, limit: int = 25) -> list[dict]:
    target = placements[index]
    u = p.units[target.unit_key]
    tch = p.teachers.get(target.teacher_id)
    base = evaluate(p, placements, weights, slot_penalty)["weighted_objective"]
    bt, bg, br = _busy(p, placements, {index})
    rooms = [None] if u.online else u.room_candidates
    out = []
    for t in range(p.n_times):
        if tch is None or t in tch.blocked or (target.teacher_id, t) in bt:
            continue
        if any((g, t) in bg for g in u.group_ids):
            continue
        for r in rooms:
            if r is not None and ((r, t) in br or t in p.rooms[r].blocked):
                continue
            if t == target.t and r == target.room_id:
                continue
            cand = list(placements)
            cand[index] = Placement(target.unit_key, target.occurrence, target.teacher_id, r, t, target.session_id)
            if not _days_ok(p, cand, u.group_ids):
                continue
            score = evaluate(p, cand, weights, slot_penalty)["weighted_objective"]
            d, s = p.day_slot(t)
            out.append({"day": p.days[d], "slot": s, "time": f"{p.slots[s].start}-{p.slots[s].end}",
                        "room_id": r, "room": p.rooms[r].code if r is not None else "Online",
                        "capacity": p.rooms[r].capacity if r is not None else None,
                        "delta_objective": score - base, "objective": score,
                        "same_time": t == target.t})
    out.sort(key=lambda o: (o["delta_objective"], not o["same_time"], o["capacity"] or 0))
    return out[:limit]


def teacher_options(p: Problem, placements: list[Placement], index: int) -> list[dict]:
    """Qualified teachers who could take over the whole unit (all weekly occurrences)."""
    target = placements[index]
    u = p.units[target.unit_key]
    unit_idx = [i for i, pl in enumerate(placements) if pl.unit_key == u.key]
    bt, _, _ = _busy(p, placements, set(unit_idx))
    load = Counter(pl.teacher_id for i, pl in enumerate(placements) if i not in unit_idx)
    out = []
    for k in u.teacher_candidates:
        if k == target.teacher_id:
            continue
        t = p.teachers[k]
        times = [placements[i].t for i in unit_idx]
        if any(tt in t.blocked or (k, tt) in bt for tt in times):
            continue
        if load[k] + len(unit_idx) > t.capacity_sessions:
            continue
        out.append({"teacher_id": k, "teacher": t.name, "load_after": load[k] + len(unit_idx),
                    "capacity": t.capacity_sessions, "avoid_hits": sum(1 for tt in times if tt in t.avoid)})
    out.sort(key=lambda o: (o["avoid_hits"], o["load_after"] / max(o["capacity"], 1)))
    return out
