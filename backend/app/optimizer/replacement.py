"""Replacement-session optimisation.

Searches every (date, start time, room) in a window around the preferred date,
keeps only candidates satisfying all hard constraints against the real dated
occupancy (weekly timetable for that weekday, other replacements, one-off and
weekly room reservations, teacher/room unavailability, Friday rule) and ranks
them with an explicit, explainable suitability score.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from .problem import blocked, from_min, overlaps, to_min

WEEKDAY_CODE = {5: "SAT", 6: "SUN", 0: "MON", 1: "TUE", 2: "WED", 3: "THU", 4: "FRI"}


def weekday_code(d: date) -> str:
    return WEEKDAY_CODE[d.weekday()]


def active_timetable_for(db: Session, d: date, settings: dict) -> m.Timetable | None:
    ram = settings["timeslots_ramadan"]
    period = settings["institution"].get("current_period", "odd")
    in_ramadan = False
    try:
        in_ramadan = date.fromisoformat(ram["start_date"]) <= d <= date.fromisoformat(ram["end_date"])
    except (KeyError, ValueError, TypeError):
        pass
    modes = ["ramadan", "normal"] if in_ramadan else ["normal"]
    for mode in modes:
        tt = db.scalar(select(m.Timetable).where(m.Timetable.is_active.is_(True), m.Timetable.mode == mode,
                                                 m.Timetable.period == period).order_by(m.Timetable.id.desc()))
        if tt:
            return tt
    return None


def day_occupancy(db: Session, d: date, settings: dict, exclude_replacement: int | None = None) -> dict:
    """Busy intervals per teacher / group / room on a given calendar date."""
    code = weekday_code(d)
    occ = {"teacher": {}, "group": {}, "room": {}, "tt": None, "group_days": {}}

    def add(kind, key, s, e, label):
        occ[kind].setdefault(key, []).append((to_min(s), to_min(e), label))

    tt = active_timetable_for(db, d, settings)
    if tt:
        occ["tt"] = tt
        for s in tt.sessions:
            sl = tt.slots[s.slot]
            gids = [g.id for g in s.groups]
            for g in gids:
                occ["group_days"].setdefault(g, set()).add(s.day)
            if s.day != code:
                continue
            label = f"{s.module.code} {s.session_type}"
            add("teacher", s.teacher_id, sl["start"], sl["end"], label)
            for g in gids:
                add("group", g, sl["start"], sl["end"], label)
            if s.room_id:
                add("room", s.room_id, sl["start"], sl["end"], label)
    for r in db.scalars(select(m.ReplacementSession).where(m.ReplacementSession.date == d,
                                                           m.ReplacementSession.status == "confirmed")):
        if r.id == exclude_replacement:
            continue
        label = f"Replacement {r.module.code}"
        add("teacher", r.teacher_id, r.start, r.end, label)
        add("group", r.group_id, r.start, r.end, label)
    for res in db.scalars(select(m.RoomReservation).where((m.RoomReservation.date == d) |
                                                          (m.RoomReservation.day == code))):
        add("room", res.room_id, res.start, res.end, res.purpose or "Reserved")
    return occ


def _free(intervals, s0, s1) -> bool:
    return not any(overlaps(s0, s1, a, b) for a, b, _ in intervals or [])


def audience(db: Session, module: m.Module, group: m.StudentGroup, session_type: str) -> list[m.StudentGroup]:
    if session_type not in ("COURSE", "ONLINE"):
        return [group]
    return list(db.scalars(select(m.StudentGroup).where(
        m.StudentGroup.program_id == group.program_id, m.StudentGroup.level == group.level,
        m.StudentGroup.section == group.section, m.StudentGroup.academic_year == group.academic_year)))


def search(db: Session, settings: dict, teacher: m.Teacher, module: m.Module, group: m.StudentGroup,
           session_type: str, preferred_date: date, preferred_start: str | None, duration_min: int,
           window_days: int = 7, limit: int = 20, exclude_replacement: int | None = None) -> dict:
    from .problem import DEFAULT_ROOM_TYPE
    errors = []
    qual = next((q for q in teacher.qualifications if q.module_id == module.id), None)
    if not qual or session_type not in (qual.session_types or []):
        errors.append(f"{teacher.full_name} is not qualified for {module.code} {session_type} (H5)")
    if teacher.authorized_levels and module.level not in teacher.authorized_levels:
        errors.append(f"{teacher.full_name} is not authorised for level {module.level} (H6)")
    if group.level != module.level or (module.program_id and module.program_id != group.program_id):
        errors.append(f"Group {group.code} does not follow module {module.code}")
    if errors:
        return {"errors": errors, "alternatives": []}

    groups = audience(db, module, group, session_type)
    size = sum(g.size for g in groups)
    req = (module.room_requirements or {}).get(session_type) or {}
    rtype = None if session_type == "ONLINE" else (req.get("type") or DEFAULT_ROOM_TYPE[session_type])
    equip = set(req.get("equipment") or [])
    dept_id = teacher.department_id
    rooms = []
    if rtype:
        rooms = [r for r in db.scalars(select(m.Room).where(m.Room.type == rtype, m.Room.is_available.is_(True)))
                 if (r.department_id == dept_id or r.is_shared) and r.capacity >= size and equip <= set(r.equipment or [])]
        rooms.sort(key=lambda r: r.capacity)
        if not rooms:
            return {"errors": [f"No {rtype} room with ≥{size} seats and {sorted(equip)} in the resource pool"],
                    "alternatives": []}
    ts = settings["timeslots_normal"]
    opening, closing = to_min(ts["opening"]), to_min(ts["closing"])
    pref_min = to_min(preferred_start) if preferred_start else None
    cands = []
    for delta in range(-window_days, window_days + 1):
        d = preferred_date + timedelta(days=delta)
        if d < date.today():
            continue  # a replacement cannot be scheduled in the past
        code = weekday_code(d)
        if code == "FRI":
            continue  # H8
        occ = day_occupancy(db, d, settings, exclude_replacement)
        tt = occ["tt"]
        slot_list = tt.slots if tt else ts["slots"]
        if tt and tt.mode == "ramadan":
            r = settings["timeslots_ramadan"]
            opening, closing = to_min(r["opening"]), to_min(r["closing"])
        starts = sorted({to_min(s["start"]) for s in slot_list} | ({pref_min} if pref_min is not None else set()))
        for s0 in starts:
            s1 = s0 + duration_min
            if s0 < opening or s1 > closing:
                continue  # H10
            st, en = from_min(s0), from_min(s1)
            if blocked(teacher.unavailability, code, st, en):
                continue  # H13
            if not _free(occ["teacher"].get(teacher.id), s0, s1):
                continue  # H1
            if not all(_free(occ["group"].get(g.id), s0, s1) for g in groups):
                continue  # H2 / H12
            room_opts = [None] if rtype is None else [
                r for r in rooms if _free(occ["room"].get(r.id), s0, s1) and not blocked(r.unavailability, code, st, en)]
            if not room_opts:
                continue  # H3
            room = room_opts[0]  # best fit (smallest adequate room)
            reasons = []
            pen = abs(delta) * 8
            if delta:
                reasons.append(f"{abs(delta)} day(s) from preferred date")
            if pref_min is not None and s0 != pref_min:
                pen += abs(s0 - pref_min) / 30 * 2
                reasons.append(f"{abs(s0 - pref_min)} min from preferred time")
            rest = [g.code for g in groups if occ["group_days"].get(g.id) and code not in occ["group_days"][g.id]]
            if rest:
                pen += 15
                reasons.append(f"falls on rest day of {', '.join(rest)}")
            tload = len(occ["teacher"].get(teacher.id, []))
            pen += 2 * tload
            if tload:
                reasons.append(f"teacher already has {tload} session(s) that day")
            if room is not None:
                pen += (room.capacity - size) / 20
            gl = max((len(occ["group"].get(g.id, [])) for g in groups), default=0)
            if gl >= 3:
                pen += 6
                reasons.append(f"group already has {gl} sessions that day")
            cands.append({"date": d.isoformat(), "weekday": code, "start": st, "end": en,
                          "room_id": room.id if room else None, "room": room.code if room else "Online",
                          "room_capacity": room.capacity if room else None,
                          "other_rooms": [r.code for r in room_opts[1:4]] if room else [],
                          "suitability": round(max(0.0, 100 - pen), 1),
                          "reasons": reasons or ["matches preferred date and time"],
                          "audience": [g.code for g in groups], "audience_size": size})
    cands.sort(key=lambda c: (-c["suitability"], c["date"], c["start"]))
    return {"errors": [], "alternatives": cands[:limit], "evaluated_dates": 2 * window_days + 1,
            "valid_found": len(cands)}
