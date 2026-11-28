"""Solver-independent representation of a timetabling instance.

The optimisation engine never touches the ORM: ``build_problem`` converts real
database records into plain dataclasses, which keeps the CP-SAT model testable
with synthetic data and makes every decision traceable to its inputs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models as m

DEFAULT_ROOM_TYPE = {"COURSE": "LECTURE_HALL", "TD": "TD_ROOM", "TP": "TP_ROOM", "ONLINE": None}
SHARED_TYPES = {"COURSE", "ONLINE"}  # attended by a whole section; TD/TP are per group


def to_min(hhmm: str) -> int:
    h, mm = hhmm.split(":")
    return int(h) * 60 + int(mm)


def from_min(v: int) -> str:
    return f"{v // 60:02d}:{v % 60:02d}"


def overlaps(a0: int, a1: int, b0: int, b1: int) -> bool:
    return a0 < b1 and b0 < a1


def blocked(intervals: dict | None, day: str, start: str, end: str) -> bool:
    """True if [start, end) on ``day`` overlaps one of the unavailability intervals."""
    if not intervals:
        return False
    s0, s1 = to_min(start), to_min(end)
    for iv in intervals.get(day, []) or []:
        try:
            if overlaps(s0, s1, to_min(iv[0]), to_min(iv[1])):
                return True
        except (IndexError, ValueError, AttributeError):
            continue
    return False


def semester_parity(sem: str) -> str:
    try:
        return "odd" if int(sem.strip().upper().lstrip("S")) % 2 == 1 else "even"
    except ValueError:
        return "odd"


@dataclass
class SlotD:
    index: int
    start: str
    end: str

    @property
    def minutes(self) -> int:
        return to_min(self.end) - to_min(self.start)


@dataclass
class RoomD:
    id: int
    code: str
    type: str
    capacity: int
    equipment: set[str]
    department_id: int
    is_shared: bool
    blocked: set[int] = field(default_factory=set)  # time indices


@dataclass
class TeacherD:
    id: int
    name: str
    department_id: int
    levels: set[str]
    quals: dict[int, set[str]]
    capacity_sessions: int
    max_groups: int
    blocked: set[int] = field(default_factory=set)
    avoid: set[int] = field(default_factory=set)


@dataclass
class GroupD:
    id: int
    name: str
    size: int
    level: str
    program_id: int
    section: str


@dataclass
class UnitD:
    """A teaching requirement: ``n`` weekly sessions of one type of one module for one audience."""
    key: str
    module_id: int
    module_code: str
    module_name: str
    type: str
    level: str
    group_ids: list[int]
    size: int
    n: int
    room_type: str | None
    equipment: set[str]
    teacher_candidates: list[int] = field(default_factory=list)
    room_candidates: list[int] = field(default_factory=list)

    @property
    def online(self) -> bool:
        return self.type == "ONLINE"

    @property
    def label(self) -> str:
        return f"{self.module_code} {self.type}"


@dataclass
class Problem:
    department_id: int
    days: list[str]
    slots: list[SlotD]
    opening: str
    closing: str
    rooms: dict[int, RoomD]
    teachers: dict[int, TeacherD]
    groups: dict[int, GroupD]
    units: dict[str, UnitD]
    study_days_required: int = 5
    rest_policy: str = "prefer"  # prefer | fixed | free
    preferred_rest_days: list[str] = field(default_factory=lambda: ["SAT"])
    max_daily_sessions: int = 4
    issues: list[dict] = field(default_factory=list)  # data problems found while building

    @property
    def n_times(self) -> int:
        return len(self.days) * len(self.slots)

    def t(self, day_idx: int, slot_idx: int) -> int:
        return day_idx * len(self.slots) + slot_idx

    def day_slot(self, t: int) -> tuple[int, int]:
        return divmod(t, len(self.slots))

    def time_label(self, t: int) -> str:
        d, s = self.day_slot(t)
        return f"{self.days[d]} {self.slots[s].start}-{self.slots[s].end}"

    def contiguous_blocks(self) -> list[list[int]]:
        """Slot indices grouped into blocks without breaks (consecutive teaching)."""
        blocks: list[list[int]] = []
        for s in self.slots:
            # a short break (<= 20 min) does not interrupt a run of consecutive sessions
            if blocks and to_min(s.start) - to_min(self.slots[blocks[-1][-1]].end) <= 20:
                blocks[-1].append(s.index)
            else:
                blocks.append([s.index])
        return blocks

    def units_of_group(self, gid: int) -> list[UnitD]:
        return [u for u in self.units.values() if gid in u.group_ids]

    def group_demand(self, gid: int) -> int:
        return sum(u.n for u in self.units_of_group(gid))


def get_setting(db: Session, key: str, default):
    rec = db.get(m.Setting, key)
    return rec.value if rec is not None and rec.value is not None else default


def time_settings(db: Session, mode: str = "normal") -> dict:
    key = "timeslots_ramadan" if mode == "ramadan" else "timeslots_normal"
    from ..services.settings_defaults import DEFAULTS
    ts = get_setting(db, key, DEFAULTS[key])
    return ts


def build_problem(db: Session, department_id: int, period: str, academic_year: str,
                  slots: list[dict], days: list[str], opening: str, closing: str,
                  rest_policy: str = "prefer", preferred_rest_days: list[str] | None = None,
                  max_daily_sessions: int | None = None,
                  capacity_slot_minutes: int | None = None,
                  levels: list[str] | None = None) -> Problem:
    days = [d for d in days if d != "FRI"]  # Friday is never a study day
    slot_objs = [SlotD(i, s["start"], s["end"]) for i, s in enumerate(slots)]
    times = [(di, s) for di in range(len(days)) for s in slot_objs]

    def tidx(di: int, si: int) -> int:
        return di * len(slot_objs) + si

    issues: list[dict] = []
    reservations = db.scalars(select(m.RoomReservation).where(m.RoomReservation.day.is_not(None))).all()

    rooms: dict[int, RoomD] = {}
    for r in db.scalars(select(m.Room)).all():
        if r.type not in m.TEACHING_ROOM_TYPES:
            continue
        if not (r.department_id == department_id or r.is_shared):
            continue  # outside the authorised resource pool
        rd = RoomD(r.id, r.code, r.type, r.capacity, set(r.equipment or []), r.department_id, r.is_shared)
        for di, s in times:
            if not r.is_available or blocked(r.unavailability, days[di], s.start, s.end):
                rd.blocked.add(tidx(di, s.index))
        for res in reservations:
            if res.room_id == r.id and res.day in days:
                di = days.index(res.day)
                for s in slot_objs:
                    if overlaps(to_min(s.start), to_min(s.end), to_min(res.start), to_min(res.end)):
                        rd.blocked.add(tidx(di, s.index))
        rooms[r.id] = rd

    cap_minutes = capacity_slot_minutes or (slot_objs[0].minutes if slot_objs else 90)
    teachers: dict[int, TeacherD] = {}
    q = select(m.Teacher).where(m.Teacher.department_id == department_id).options(
        selectinload(m.Teacher.qualifications))
    for tch in db.scalars(q).all():
        td = TeacherD(
            id=tch.id, name=tch.full_name, department_id=tch.department_id,
            levels=set(tch.authorized_levels or []),
            quals={qq.module_id: set(qq.session_types or []) for qq in tch.qualifications},
            capacity_sessions=int(math.floor((tch.weekly_hours or 0) * 60 / max(cap_minutes, 1) + 1e-6)),
            max_groups=tch.max_groups or 0,
        )
        for di, s in times:
            if blocked(tch.unavailability, days[di], s.start, s.end):
                td.blocked.add(tidx(di, s.index))
            if blocked(tch.avoid, days[di], s.start, s.end):
                td.avoid.add(tidx(di, s.index))
        teachers[tch.id] = td

    gq = select(m.StudentGroup).where(m.StudentGroup.department_id == department_id,
                                      m.StudentGroup.academic_year == academic_year)
    if levels:
        gq = gq.where(m.StudentGroup.level.in_(levels))
    groups_orm = db.scalars(gq.order_by(m.StudentGroup.level, m.StudentGroup.program_id,
                                        m.StudentGroup.code)).all()
    groups = {g.id: GroupD(g.id, f"{g.level}-{g.program.code} G{g.section}-{g.code}", g.size, g.level, g.program_id, g.section)
              for g in groups_orm}

    modules = db.scalars(select(m.Module).where(m.Module.department_id == department_id)
                         .order_by(m.Module.level, m.Module.code)).all()
    units: dict[str, UnitD] = {}
    for mod in modules:
        if semester_parity(mod.semester) != period:
            continue
        audience = [g for g in groups.values() if g.level == mod.level and
                    (mod.program_id is None or g.program_id == mod.program_id)]
        if not audience:
            continue
        reqs = mod.room_requirements or {}
        counts = {"COURSE": mod.n_course, "TD": mod.n_td, "TP": mod.n_tp, "ONLINE": mod.n_online}
        for stype, n in counts.items():
            if not n or n <= 0:
                continue
            req = reqs.get(stype) or {}
            room_type = None if stype == "ONLINE" else (req.get("type") or DEFAULT_ROOM_TYPE[stype])
            equip = set(req.get("equipment") or [])
            if stype in SHARED_TYPES:
                sections: dict[tuple, list[GroupD]] = {}
                for g in audience:
                    sections.setdefault((g.program_id, g.section), []).append(g)
                buckets = [(f"P{pid}-{sec}", gs) for (pid, sec), gs in sorted(sections.items())]
            else:
                buckets = [(f"G{g.id}", [g]) for g in audience]
            for aud_key, gs in buckets:
                key = f"M{mod.id}-{stype}-{aud_key}"
                units[key] = UnitD(
                    key=key, module_id=mod.id, module_code=mod.code, module_name=mod.name, type=stype,
                    level=mod.level, group_ids=[g.id for g in gs], size=sum(g.size for g in gs), n=n,
                    room_type=room_type, equipment=equip)

    for u in units.values():
        u.teacher_candidates = [
            t.id for t in teachers.values()
            if u.type in t.quals.get(u.module_id, set()) and (not t.levels or u.level in t.levels)
        ]
        if not u.online:
            u.room_candidates = sorted(
                (r.id for r in rooms.values()
                 if r.type == u.room_type and r.capacity >= u.size and u.equipment <= r.equipment),
                key=lambda rid: rooms[rid].capacity)

    for s in slot_objs:
        if to_min(s.start) < to_min(opening) or to_min(s.end) > to_min(closing):
            issues.append({"code": "H10", "severity": "error",
                           "message": f"Slot {s.start}-{s.end} lies outside opening hours {opening}-{closing}"})

    return Problem(
        department_id=department_id, days=days, slots=slot_objs, opening=opening, closing=closing,
        rooms=rooms, teachers=teachers, groups=groups, units=units,
        rest_policy=rest_policy, preferred_rest_days=preferred_rest_days or ["SAT"],
        max_daily_sessions=max_daily_sessions or len(slot_objs), issues=issues,
    )
