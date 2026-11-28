"""Examination scheduling (CP-SAT, two stages).

Stage A – periods and rooms
    y[e,p]   exam e held in period p (date x exam slot)
    z[e,p,r] room r used by exam e in period p
  Hard: every exam once; a group sits at most one exam per period and at most
  ``max_per_day`` per day; a room hosts one exam per period; seats allocated
  (room capacity x seat ratio) >= students; rooms available/not reserved;
  no Friday; slot length >= exam duration.
  Soft: avoid exams of a group on consecutive days, use few rooms (fewer
  invigilators), avoid empty seats.

Stage B – invigilators
    v[j,k]   teacher k invigilates room-sitting j
  Hard: required invigilators per room; a teacher is in one room per period;
  teacher availability; at most ``max_invig_per_day`` per day.
  Soft: fair distribution (min max-load + deviation), at least one teacher of
  the module present in each exam.
Students are then seated group by group, alphabetically, room by room.
"""
from __future__ import annotations

import time
from collections import defaultdict
from datetime import date, timedelta

from ortools.sat.python import cp_model
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from .problem import blocked, semester_parity, to_min
from .replacement import weekday_code

EXAM_ROOM_TYPES = ("LECTURE_HALL", "TD_ROOM")


def exam_dates(start: date, end: date, excluded: set[str]) -> list[date]:
    out, d = [], start
    while d <= end:
        if weekday_code(d) != "FRI" and d.isoformat() not in excluded:
            out.append(d)
        d += timedelta(days=1)
    return out


def plan_exams(db: Session, department_id: int, params: dict, exam_settings: dict) -> dict:
    t0 = time.perf_counter()
    period = params["period"]
    year = params["academic_year"]
    start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
    dates = exam_dates(start, end, set(params.get("excluded_dates") or []))
    slots = params.get("slots") or exam_settings["slots"]
    seat_ratio = float(params.get("seat_ratio") or exam_settings["seat_ratio"])
    inv_per_room = int(params.get("invigilators_per_room") or exam_settings["invigilators_per_room"])
    max_per_day = int(params.get("max_exams_per_day") or exam_settings["max_exams_per_day"])
    max_inv_day = int(params.get("max_invigilations_per_day") or 2)
    duration_override = params.get("duration_min")
    time_limit = float(params.get("time_limit") or 20)
    levels = set(params.get("levels") or m.LEVELS)

    gq = select(m.StudentGroup).where(m.StudentGroup.department_id == department_id,
                                      m.StudentGroup.academic_year == year,
                                      m.StudentGroup.level.in_(levels))
    if params.get("group_ids"):
        gq = gq.where(m.StudentGroup.id.in_(params["group_ids"]))
    groups = {g.id: g for g in db.scalars(gq)}
    mq = select(m.Module).where(m.Module.department_id == department_id, m.Module.level.in_(levels))
    if params.get("module_ids"):
        mq = mq.where(m.Module.id.in_(params["module_ids"]))
    exams = []
    for mod in db.scalars(mq.order_by(m.Module.level, m.Module.code)):
        if semester_parity(mod.semester) != period:
            continue
        aud = [g for g in groups.values() if g.level == mod.level and
               (mod.program_id is None or g.program_id == mod.program_id)]
        if not aud:
            continue
        dur = int(duration_override or mod.exam_duration_min or 90)
        exams.append({"module": mod, "groups": aud, "students": sum(g.size for g in aud), "duration": dur})

    rooms = [r for r in db.scalars(select(m.Room).where(m.Room.type.in_(EXAM_ROOM_TYPES),
                                                         m.Room.is_available.is_(True)))
             if r.department_id == department_id or r.is_shared]
    seats = {r.id: max(1, int(r.capacity * seat_ratio)) for r in rooms}
    reservations = list(db.scalars(select(m.RoomReservation)))
    periods = [(d, si) for d in dates for si in range(len(slots))]
    issues = []
    if not periods:
        return {"status": "INFEASIBLE", "issues": [{"message": "No exam dates in the selected range"}]}
    total_seats = sum(seats.values())
    for e in exams:
        if e["students"] > total_seats:
            issues.append({"message": f"{e['module'].code}: {e['students']} students exceed all exam seats "
                                      f"({total_seats})", "suggestion": "Increase seat ratio or add rooms"})

    def room_free(r: m.Room, d: date, s: dict) -> bool:
        code = weekday_code(d)
        if blocked(r.unavailability, code, s["start"], s["end"]):
            return False
        for res in reservations:
            if res.room_id == r.id and (res.date == d or res.day == code):
                if to_min(res.start) < to_min(s["end"]) and to_min(s["start"]) < to_min(res.end):
                    return False
        return True

    model = cp_model.CpModel()
    y, z = {}, {}
    miss = {}
    for ei, e in enumerate(exams):
        opts = []
        for pi, (d, si) in enumerate(periods):
            s = slots[si]
            if to_min(s["end"]) - to_min(s["start"]) < e["duration"]:
                continue
            y[ei, pi] = model.NewBoolVar(f"y{ei}_{pi}")
            opts.append(y[ei, pi])
            cap_terms = []
            for r in rooms:
                if not room_free(r, d, s):
                    continue
                v = model.NewBoolVar(f"z{ei}_{pi}_{r.id}")
                z[ei, pi, r.id] = v
                model.AddImplication(v, y[ei, pi])
                cap_terms.append(seats[r.id] * v)
            if cap_terms:
                model.Add(sum(cap_terms) >= e["students"] * y[ei, pi])
            else:
                model.Add(y[ei, pi] == 0)
        miss[ei] = model.NewBoolVar(f"miss{ei}")
        model.AddExactlyOne(opts + [miss[ei]])
    for pi in range(len(periods)):
        for r in rooms:
            vs = [z[ei, pi, r.id] for ei in range(len(exams)) if (ei, pi, r.id) in z]
            if len(vs) > 1:
                model.AddAtMostOne(vs)
    consec = []
    for g in groups:
        eis = [ei for ei, e in enumerate(exams) if any(x.id == g for x in e["groups"])]
        if not eis:
            continue
        for pi in range(len(periods)):
            vs = [y[ei, pi] for ei in eis if (ei, pi) in y]
            if len(vs) > 1:
                model.AddAtMostOne(vs)
        per_day = []
        for d in dates:
            vs = [y[ei, pi] for ei in eis for pi, (dd, _) in enumerate(periods) if dd == d and (ei, pi) in y]
            if vs:
                model.Add(sum(vs) <= max_per_day)
            dv = model.NewIntVar(0, max_per_day, f"day{g}_{d}")
            model.Add(dv == (sum(vs) if vs else 0))
            per_day.append((d, dv))
        for (d1, v1), (d2, v2) in zip(per_day, per_day[1:]):
            if (d2 - d1).days == 1:
                c = model.NewIntVar(0, max_per_day, f"c{g}_{d1}")
                model.Add(c >= v1 + v2 - 1)
                consec.append(c)
    room_use = list(z.values())
    waste = []
    for ei, e in enumerate(exams):
        for (e2, pi, rid), v in z.items():
            if e2 == ei:
                waste.append(seats[rid] * v)
    # empty seats = allocated seats - students (the student total is a constant, so minimise allocated seats)
    model.Minimize(100_000 * sum(miss.values()) + 40 * sum(consec) + 25 * sum(room_use) + sum(waste))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = 4
    solver.parameters.random_seed = 3
    solver.parameters.max_presolve_iterations = 1
    solver.parameters.cp_model_probing_level = 0
    st = solver.Solve(model)
    stage_a = time.perf_counter() - t0
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": solver.StatusName(st), "issues": issues + [{"message": "No exam schedule found",
                                                                       "suggestion": "Extend the date range or add rooms"}]}
    scheduled = []
    for ei, e in enumerate(exams):
        if solver.Value(miss[ei]):
            issues.append({"message": f"{e['module'].code} could not be scheduled",
                           "suggestion": "Extend the exam period, allow more exams per day or add rooms"})
            continue
        pi = next(pi for pi in range(len(periods)) if (ei, pi) in y and solver.Value(y[ei, pi]))
        rids = [rid for (e2, p2, rid), v in z.items() if e2 == ei and p2 == pi and solver.Value(v)]
        scheduled.append({"exam": ei, "period": pi, "rooms": sorted(rids, key=lambda r: -seats[r])})

    # ---- Stage B: invigilators ----
    t1 = time.perf_counter()
    teachers = list(db.scalars(select(m.Teacher).where(m.Teacher.department_id == department_id)
                               .options(selectinload(m.Teacher.qualifications))))
    sittings = [(i, rid) for i, sc in enumerate(scheduled) for rid in sc["rooms"]]
    mi = cp_model.CpModel()
    v = {}
    for j, (i, rid) in enumerate(sittings):
        sc = scheduled[i]
        d, si = periods[sc["period"]]
        s = slots[si]
        cands = [t for t in teachers if not blocked(t.unavailability, weekday_code(d), s["start"], s["end"])]
        for t in cands:
            v[j, t.id] = mi.NewBoolVar(f"v{j}_{t.id}")
        mi.Add(sum(v[j, t.id] for t in cands) == inv_per_room)
    loads = []
    for t in teachers:
        by_period = defaultdict(list)
        by_day = defaultdict(list)
        for j, (i, rid) in enumerate(sittings):
            if (j, t.id) in v:
                pi = scheduled[i]["period"]
                by_period[pi].append(v[j, t.id])
                by_day[periods[pi][0]].append(v[j, t.id])
        for vs in by_period.values():
            if len(vs) > 1:
                mi.AddAtMostOne(vs)
        for vs in by_day.values():
            mi.Add(sum(vs) <= max_inv_day)
        allv = [v[j, t.id] for j in range(len(sittings)) if (j, t.id) in v]
        if allv:
            lv = mi.NewIntVar(0, len(sittings), f"load{t.id}")
            mi.Add(lv == sum(allv))
            loads.append(lv)
    mx = mi.NewIntVar(0, len(sittings), "maxload")
    for lv in loads:
        mi.Add(mx >= lv)
    module_present = []
    for i, sc in enumerate(scheduled):
        mod = exams[sc["exam"]]["module"]
        qualified = {q.teacher_id for q in mod.qualifications}
        vs = [v[j, k] for j, (ii, _) in enumerate(sittings) if ii == i for k in qualified if (j, k) in v]
        if vs:
            pres = mi.NewBoolVar(f"pres{i}")
            mi.AddMaxEquality(pres, vs)
            module_present.append(pres)
    avg = (len(sittings) * inv_per_room) // max(len(teachers), 1)
    devs = []
    for lv in loads:
        dv = mi.NewIntVar(0, len(sittings), "dev")
        mi.Add(dv >= lv - avg)
        mi.Add(dv >= avg - lv)
        devs.append(dv)
    mi.Minimize(50 * mx + 5 * sum(devs) - 10 * sum(module_present))
    si_ = cp_model.CpSolver()
    si_.parameters.max_time_in_seconds = max(5.0, time_limit / 2)
    si_.parameters.num_workers = 4
    st2 = si_.Solve(mi)
    invig = defaultdict(list)
    if st2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for (j, k), var in v.items():
            if si_.Value(var):
                invig[j].append(k)
    else:
        issues.append({"message": "Not enough available invigilators",
                       "suggestion": "Reduce invigilators per room or raise the per-day limit"})

    # ---- seating: groups together, alphabetical, largest rooms first ----
    result_exams = []
    for i, sc in enumerate(scheduled):
        e = exams[sc["exam"]]
        d, si = periods[sc["period"]]
        students = []
        for g in sorted(e["groups"], key=lambda g: g.code):
            for s in sorted(g.students, key=lambda s: (s.last_name, s.first_name)):
                students.append((g.id, s.id))
        alloc = []
        pos = 0
        for rid in sc["rooms"]:
            chunk = students[pos:pos + seats[rid]]
            pos += len(chunk)
            by_group = defaultdict(list)
            for gid, sid in chunk:
                by_group[gid].append(sid)
            for gid, sids in by_group.items():
                alloc.append({"room_id": rid, "group_id": gid, "student_ids": sids})
        inv = []
        for j, (ii, rid) in enumerate(sittings):
            if ii == i:
                for n, k in enumerate(invig.get(j, [])):
                    inv.append({"room_id": rid, "teacher_id": k, "role": "chief" if n == 0 else "invigilator"})
        start_t = slots[si]["start"]
        end_min = to_min(start_t) + e["duration"]
        result_exams.append({"module_id": e["module"].id, "date": d, "start": start_t,
                             "end": f"{end_min // 60:02d}:{end_min % 60:02d}", "allocations": alloc,
                             "invigilations": inv, "students": e["students"],
                             "unseated": max(0, len(students) - pos)})
    status = "OPTIMAL" if st == cp_model.OPTIMAL and st2 == cp_model.OPTIMAL else "FEASIBLE"
    if len(scheduled) < len(exams):
        status = "PARTIAL"
    load_counts = defaultdict(int)
    for ks in invig.values():
        for k in ks:
            load_counts[k] += 1
    return {
        "status": status, "issues": issues, "exams": result_exams,
        "stats": {"exams_total": len(exams), "exams_scheduled": len(scheduled), "dates": len(dates),
                  "periods": len(periods), "rooms_pool": len(rooms), "room_sittings": len(sittings),
                  "invigilations": sum(len(x) for x in invig.values()),
                  "consecutive_day_pairs": int(sum(solver.Value(c) for c in consec)),
                  "max_invigilator_load": max(load_counts.values(), default=0),
                  "invigilators_used": len(load_counts),
                  "stage_a_s": round(stage_a, 3), "stage_b_s": round(time.perf_counter() - t1, 3),
                  "status_a": solver.StatusName(st), "status_b": si_.StatusName(st2),
                  "variables": len(model.Proto().variables) + len(mi.Proto().variables)},
    }


def validate_plan(db: Session, plan: m.ExamPlan) -> dict:
    """Independent check of a stored exam plan."""
    problems = defaultdict(list)
    group_slots = defaultdict(list)
    room_slots = defaultdict(list)
    inv_slots = defaultdict(list)
    for ex in plan.exams:
        key = (ex.date, ex.start)
        if weekday_code(ex.date) == "FRI":
            problems["friday"].append(f"{ex.module.code} on Friday")
        seats_used = defaultdict(int)
        groups = set()
        for a in ex.allocations:
            groups.add(a.group_id)
            seats_used[a.room_id] += a.n_students
        for gid in groups:
            group_slots[gid, ex.date].append((ex.start, ex.end, ex.module.code))
        for rid, n in seats_used.items():
            room_slots[rid, key].append(ex.module.code)
            room = db.get(m.Room, rid)
            cap = int(room.capacity * float((plan.params or {}).get("seat_ratio", 0.5)))
            if n > cap:
                problems["capacity"].append(f"{room.code}: {n} students > {cap} exam seats")
        for inv in ex.invigilations:
            inv_slots[inv.teacher_id, ex.date].append((ex.start, ex.end))
        expected = sum(g.size for g in db.scalars(select(m.StudentGroup).where(m.StudentGroup.id.in_(groups))))
        seated = sum(seats_used.values())
        if seated < expected:
            problems["seating"].append(f"{ex.module.code}: {expected - seated} students without a seat")

    def overl(items):
        items = sorted(items)
        return any(to_min(b[0]) < to_min(a[1]) for a, b in zip(items, items[1:]))

    for (gid, d), items in group_slots.items():
        if overl([(s, e) for s, e, _ in items]):
            problems["group_overlap"].append(f"group #{gid} has overlapping exams on {d}")
    for (rid, key), mods in room_slots.items():
        if len(mods) > 1:
            problems["room_overlap"].append(f"room #{rid} hosts {', '.join(mods)} at {key[0]} {key[1]}")
    for (tid, d), items in inv_slots.items():
        if overl(items) or len(items) != len(set(items)):
            problems["invigilator_overlap"].append(f"teacher #{tid} has simultaneous invigilations on {d}")
    checks = [{"code": k, "passed": not problems.get(k), "violations": len(problems.get(k, [])),
               "examples": problems.get(k, [])[:10]}
              for k in ("group_overlap", "room_overlap", "invigilator_overlap", "capacity", "seating", "friday")]
    return {"passed": all(c["passed"] for c in checks), "checks": checks}
