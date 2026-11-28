"""Simple baseline scheduler used for benchmarking the CP-SAT optimiser.

First-fit greedy: sessions are taken most-constrained first and placed in the
first (time, room) that keeps teacher/group/room conflicts at zero. It knows
nothing about soft constraints and only tries (without guarantee) to keep each
group to five study days. Its output is evaluated with exactly the same
evaluator and validator as the optimised timetable.
"""
from __future__ import annotations

import time

from .evaluate import Placement
from .problem import Problem


def greedy_schedule(p: Problem, teacher_of: dict[str, int]) -> tuple[list[Placement], float]:
    t0 = time.perf_counter()
    S = len(p.slots)
    busy_t: set[tuple[int, int]] = set()
    busy_g: set[tuple[int, int]] = set()
    busy_r: set[tuple[int, int]] = set()
    days_of: dict[int, set[int]] = {g: set() for g in p.groups}
    out: list[Placement] = []
    sessions = []
    for u in p.units.values():
        if u.key not in teacher_of:
            continue
        options = len(u.room_candidates) if not u.online else 10
        for i in range(u.n):
            sessions.append((options, -u.size, u.key, i))
    sessions.sort()
    for _, _, key, occ in sessions:
        u = p.units[key]
        k = teacher_of[key]
        tch = p.teachers[k]
        placed = False
        # spread a group's sessions over its least-loaded days (simple load balancing)
        load = [sum(1 for (g, tt) in busy_g if g in u.group_ids and tt // S == d) for d in range(len(p.days))]
        order = sorted(range(p.n_times), key=lambda t: (load[t // S], t))
        for t in order:
            d, _s = divmod(t, S)
            if t in tch.blocked or (k, t) in busy_t:
                continue
            if any((g, t) in busy_g for g in u.group_ids):
                continue
            if p.rest_policy != "free" and p.days[d] in p.preferred_rest_days:
                continue  # naive rule: never use the rest day
            if any(len(days_of[g] | {d}) > p.study_days_required for g in u.group_ids):
                continue
            room = None
            if not u.online:
                room = next((r for r in u.room_candidates
                             if (r, t) not in busy_r and t not in p.rooms[r].blocked), None)
                if room is None:
                    continue
                busy_r.add((room, t))
            busy_t.add((k, t))
            for g in u.group_ids:
                busy_g.add((g, t))
                days_of[g].add(d)
            out.append(Placement(key, occ, k, room, t))
            placed = True
            break
        if not placed:
            continue
    return out, time.perf_counter() - t0
