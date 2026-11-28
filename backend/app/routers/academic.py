"""Academic structure, teachers, groups, students, modules, rooms and reservations."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from .. import schemas as sc
from .. import serializers as ser
from ..database import get_db
from ..optimizer.engine import settings as load_settings
from ..services.audit import audit
from ..services.auth import admin, planner, viewer
from ..services.settings_defaults import DEFAULTS, WEIGHT_INFO, compute_slots

router = APIRouter(prefix="/api", tags=["academic"])


def dept_id(db: Session) -> int:
    d = db.scalar(select(m.Department).order_by(m.Department.id))
    if not d:
        raise HTTPException(500, "No department configured")
    return d.id


def _commit(db: Session, what: str):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        msg = str(exc.orig)
        if "UNIQUE" in msg:
            raise HTTPException(409, f"{what}: a record with the same identifier already exists")
        if "FOREIGN KEY" in msg:
            raise HTTPException(409, f"{what}: record is referenced by other data (e.g. a timetable) "
                                     "or references a missing record")
        raise HTTPException(409, f"{what}: integrity error")


def _get(db: Session, model, id_: int, name: str):
    obj = db.get(model, id_)
    if obj is None:
        raise HTTPException(404, f"{name} not found")
    return obj


# ---------------- reference data ----------------
@router.get("/meta")
def meta(db: Session = Depends(get_db), user=Depends(viewer)):
    d = db.scalar(select(m.Department).order_by(m.Department.id))
    return {"levels": m.LEVELS, "level_semesters": m.LEVEL_SEMESTERS, "session_types": m.SESSION_TYPES,
            "room_types": m.ROOM_TYPES, "teaching_room_types": m.TEACHING_ROOM_TYPES, "grades": m.GRADES,
            "days": m.STUDY_DAYS, "equipment": ["projector", "computers", "interactive_board", "lab_equipment",
                                                "network_equipment", "sound_system"],
            "weight_info": WEIGHT_INFO, "office_max_teachers": m.OFFICE_MAX_TEACHERS,
            "department": {"id": d.id, "code": d.code, "name": d.name, "faculty": d.faculty,
                           "university": d.university} if d else None}


@router.get("/settings")
def get_settings(db: Session = Depends(get_db), user=Depends(viewer)):
    return load_settings(db)


@router.put("/settings/{key}")
def put_setting(key: str, value: dict, db: Session = Depends(get_db), user=Depends(admin)):
    if key not in DEFAULTS:
        raise HTTPException(404, "Unknown setting")
    current = load_settings(db)[key]
    merged = {**current, **value} if isinstance(current, dict) else value
    if key in ("timeslots_normal", "timeslots_ramadan"):
        _validate_timeslots(merged)
    if key == "weights":
        for k, v in merged.items():
            if k not in DEFAULTS["weights"] or not isinstance(v, int) or not 0 <= v <= 1000:
                raise HTTPException(422, f"Invalid weight {k}")
    if key == "institution":
        for k, v in merged.items():
            if isinstance(v, str) and not sc.SAFE_TEXT.match(v):
                raise HTTPException(422, f"Invalid characters in {k}")
        if merged.get("current_period") not in ("odd", "even"):
            raise HTTPException(422, "current_period must be odd or even")
    db.merge(m.Setting(key=key, value=merged))
    audit(db, user, "update", "setting", key, {"keys": sorted(value.keys())})
    db.commit()
    return merged


def _validate_timeslots(ts: dict):
    import re
    days = ts.get("days") or []
    if "FRI" in days:
        raise HTTPException(422, "Friday is always a holiday and cannot be a study day")
    if any(d not in m.STUDY_DAYS for d in days) or len(days) < 5:
        raise HTTPException(422, "At least five valid study days are required")
    slots = ts.get("slots") or []
    if not 1 <= len(slots) <= 12:
        raise HTTPException(422, "Between 1 and 12 slots are required")
    prev = None
    for s in slots:
        if not (re.match(sc.HHMM.pattern, s.get("start", "")) and re.match(sc.HHMM.pattern, s.get("end", ""))):
            raise HTTPException(422, "Slots must use HH:MM")
        if s["start"] >= s["end"] or (prev and s["start"] < prev):
            raise HTTPException(422, "Slots must be increasing and non-overlapping")
        if s["start"] < ts["opening"] or s["end"] > ts["closing"]:
            raise HTTPException(422, f"Slot {s['start']}-{s['end']} outside opening hours")
        prev = s["end"]


@router.post("/settings/compute-slots")
def preview_slots(body: dict, user=Depends(viewer)):
    try:
        return compute_slots(body["opening"], body["closing"], int(body["session_minutes"]),
                             int(body.get("break_minutes", 0)), body.get("lunch_start"), body.get("lunch_end"))
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, f"Invalid parameters: {exc}")


# ---------------- programs ----------------
@router.get("/programs")
def list_programs(db: Session = Depends(get_db), user=Depends(viewer)):
    return [ser.program(p) for p in db.scalars(select(m.Program).where(m.Program.department_id == dept_id(db))
                                                 .order_by(m.Program.cycle.desc(), m.Program.code))]


@router.post("/programs")
def create_program(body: sc.ProgramIn, db: Session = Depends(get_db), user=Depends(planner)):
    _check_levels(body.cycle, body.levels)
    p = m.Program(department_id=dept_id(db), **body.model_dump())
    db.add(p)
    _commit(db, "Program")
    audit(db, user, "create", "program", p.id, {"code": p.code}, commit=True)
    return ser.program(p)


def _check_levels(cycle: str, levels: list[str]):
    allowed = {"LICENCE": {"L1", "L2", "L3"}, "MASTER": {"M1", "M2"}}[cycle]
    if not set(levels) <= allowed:
        raise HTTPException(422, f"{cycle} programs only contain levels {sorted(allowed)}")


@router.put("/programs/{pid}")
def update_program(pid: int, body: sc.ProgramIn, db: Session = Depends(get_db), user=Depends(planner)):
    p = _get(db, m.Program, pid, "Program")
    _check_levels(body.cycle, body.levels)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    _commit(db, "Program")
    audit(db, user, "update", "program", pid, {}, commit=True)
    return ser.program(p)


@router.delete("/programs/{pid}")
def delete_program(pid: int, db: Session = Depends(get_db), user=Depends(admin)):
    db.delete(_get(db, m.Program, pid, "Program"))
    _commit(db, "Program")
    audit(db, user, "delete", "program", pid, {}, commit=True)
    return {"ok": True}


# ---------------- groups & students ----------------
@router.get("/groups")
def list_groups(db: Session = Depends(get_db), user=Depends(viewer)):
    q = select(m.StudentGroup).where(m.StudentGroup.department_id == dept_id(db)).options(
        selectinload(m.StudentGroup.program)).order_by(m.StudentGroup.level, m.StudentGroup.program_id,
                                                       m.StudentGroup.code)
    counts = dict(db.execute(select(m.Student.group_id, func.count()).group_by(m.Student.group_id)).all())
    return [ser.group(g) | {"enrolled": counts.get(g.id, 0)} for g in db.scalars(q)]


def _check_group(db: Session, body: sc.GroupIn):
    prog = _get(db, m.Program, body.program_id, "Program")
    if body.level not in (prog.levels or []):
        raise HTTPException(422, f"Program {prog.code} does not offer level {body.level}")
    if body.semester not in m.LEVEL_SEMESTERS[body.level]:
        raise HTTPException(422, f"Level {body.level} has semesters {m.LEVEL_SEMESTERS[body.level]}")


@router.post("/groups")
def create_group(body: sc.GroupIn, db: Session = Depends(get_db), user=Depends(planner)):
    _check_group(db, body)
    g = m.StudentGroup(department_id=dept_id(db), **body.model_dump())
    db.add(g)
    _commit(db, "Group")
    audit(db, user, "create", "group", g.id, {"code": g.code}, commit=True)
    return ser.group(g)


@router.put("/groups/{gid}")
def update_group(gid: int, body: sc.GroupIn, db: Session = Depends(get_db), user=Depends(planner)):
    g = _get(db, m.StudentGroup, gid, "Group")
    _check_group(db, body)
    for k, v in body.model_dump().items():
        setattr(g, k, v)
    _commit(db, "Group")
    audit(db, user, "update", "group", gid, {}, commit=True)
    return ser.group(g)


@router.delete("/groups/{gid}")
def delete_group(gid: int, db: Session = Depends(get_db), user=Depends(admin)):
    db.delete(_get(db, m.StudentGroup, gid, "Group"))
    _commit(db, "Group")
    audit(db, user, "delete", "group", gid, {}, commit=True)
    return {"ok": True}


@router.get("/groups/{gid}/students")
def list_students(gid: int, db: Session = Depends(get_db), user=Depends(viewer)):
    _get(db, m.StudentGroup, gid, "Group")
    return [ser.student(s) for s in db.scalars(select(m.Student).where(m.Student.group_id == gid)
                                                 .order_by(m.Student.last_name, m.Student.first_name))]


@router.post("/students")
def create_student(body: sc.StudentIn, db: Session = Depends(get_db), user=Depends(planner)):
    _get(db, m.StudentGroup, body.group_id, "Group")
    s = m.Student(**body.model_dump())
    db.add(s)
    db.flush()
    from ..services.sections import sync_sizes
    sync_sizes(db, {s.group_id})
    _commit(db, "Student")
    return ser.student(s)


@router.delete("/students/{sid}")
def delete_student(sid: int, db: Session = Depends(get_db), user=Depends(planner)):
    st = _get(db, m.Student, sid, "Student")
    gid = st.group_id
    db.delete(st)
    db.flush()
    from ..services.sections import sync_sizes
    sync_sizes(db, {gid})
    _commit(db, "Student")
    return {"ok": True}


# ---------------- teachers ----------------
def _teacher_q():
    return select(m.Teacher).options(selectinload(m.Teacher.qualifications).selectinload(m.TeacherQualification.module))


@router.get("/teachers")
def list_teachers(db: Session = Depends(get_db), user=Depends(viewer)):
    return [ser.teacher(t) for t in db.scalars(_teacher_q().where(m.Teacher.department_id == dept_id(db))
                                                 .order_by(m.Teacher.last_name))]


def _check_office(db: Session, office_id: int | None, teacher_id: int | None):
    if office_id is None:
        return
    office = _get(db, m.Room, office_id, "Office")
    if office.type != "TEACHER_OFFICE":
        raise HTTPException(422, f"{office.code} is not a teacher office")
    n = db.scalar(select(func.count()).select_from(m.Teacher).where(
        m.Teacher.office_id == office_id, m.Teacher.id != (teacher_id or -1)))
    if n >= m.OFFICE_MAX_TEACHERS:
        raise HTTPException(409, f"Office {office.code} already hosts {m.OFFICE_MAX_TEACHERS} teachers (maximum)")


def _set_quals(db: Session, t: m.Teacher, quals: list[sc.Qualification]):
    t.qualifications.clear()
    db.flush()
    for q in quals:
        mod = _get(db, m.Module, q.module_id, "Module")
        if t.authorized_levels and mod.level not in t.authorized_levels:
            raise HTTPException(422, f"Cannot qualify for {mod.code}: level {mod.level} not authorised")
        t.qualifications.append(m.TeacherQualification(module_id=q.module_id, session_types=list(q.session_types)))


@router.post("/teachers")
def create_teacher(body: sc.TeacherIn, db: Session = Depends(get_db), user=Depends(planner)):
    _check_office(db, body.office_id, None)
    data = body.model_dump(exclude={"qualifications"})
    t = m.Teacher(department_id=dept_id(db), **data)
    db.add(t)
    db.flush()
    if body.qualifications:
        _set_quals(db, t, body.qualifications)
    _commit(db, "Teacher")
    audit(db, user, "create", "teacher", t.id, {"name": t.full_name}, commit=True)
    return ser.teacher(db.scalar(_teacher_q().where(m.Teacher.id == t.id)))


@router.put("/teachers/{tid}")
def update_teacher(tid: int, body: sc.TeacherIn, db: Session = Depends(get_db), user=Depends(planner)):
    t = db.scalar(_teacher_q().where(m.Teacher.id == tid))
    if not t:
        raise HTTPException(404, "Teacher not found")
    _check_office(db, body.office_id, tid)
    for k, v in body.model_dump(exclude={"qualifications"}).items():
        setattr(t, k, v)
    if body.qualifications is not None:
        _set_quals(db, t, body.qualifications)
    _commit(db, "Teacher")
    audit(db, user, "update", "teacher", tid, {}, commit=True)
    return ser.teacher(db.scalar(_teacher_q().where(m.Teacher.id == tid)))


@router.delete("/teachers/{tid}")
def delete_teacher(tid: int, db: Session = Depends(get_db), user=Depends(admin)):
    db.delete(_get(db, m.Teacher, tid, "Teacher"))
    _commit(db, "Teacher")
    audit(db, user, "delete", "teacher", tid, {}, commit=True)
    return {"ok": True}


# ---------------- modules ----------------
def _module_q():
    return select(m.Module).options(selectinload(m.Module.program),
                                    selectinload(m.Module.qualifications).selectinload(m.TeacherQualification.teacher))


@router.get("/modules")
def list_modules(level: str | None = None, db: Session = Depends(get_db), user=Depends(viewer)):
    q = _module_q().where(m.Module.department_id == dept_id(db))
    if level:
        q = q.where(m.Module.level == level)
    return [ser.module(x) for x in db.scalars(q.order_by(m.Module.level, m.Module.semester, m.Module.code))]


def _module_data(db: Session, body: sc.ModuleIn) -> dict:
    if body.semester not in m.LEVEL_SEMESTERS[body.level]:
        raise HTTPException(422, f"Level {body.level} has semesters {m.LEVEL_SEMESTERS[body.level]}")
    if body.program_id is not None:
        prog = _get(db, m.Program, body.program_id, "Program")
        if body.level not in prog.levels:
            raise HTTPException(422, f"Program {prog.code} does not offer {body.level}")
    if body.n_course + body.n_td + body.n_tp + body.n_online == 0:
        raise HTTPException(422, "A module needs at least one weekly session")
    data = body.model_dump(exclude={"teachers"})
    data["room_requirements"] = {k: v for k, v in data["room_requirements"].items()}
    return data


def _set_module_teachers(db: Session, mod: m.Module, teachers: list[dict]):
    mod.qualifications.clear()
    db.flush()
    for t in teachers:
        tid = int(t["teacher_id"])
        types = [x for x in t.get("session_types", []) if x in m.SESSION_TYPES]
        teacher = _get(db, m.Teacher, tid, "Teacher")
        if not types:
            raise HTTPException(422, "Each qualified teacher needs at least one session type")
        if teacher.authorized_levels and mod.level not in teacher.authorized_levels:
            raise HTTPException(422, f"{teacher.full_name} is not authorised for {mod.level}")
        mod.qualifications.append(m.TeacherQualification(teacher_id=tid, session_types=types))


@router.post("/modules")
def create_module(body: sc.ModuleIn, db: Session = Depends(get_db), user=Depends(planner)):
    mod = m.Module(department_id=dept_id(db), **_module_data(db, body))
    db.add(mod)
    db.flush()
    if body.teachers is not None:
        _set_module_teachers(db, mod, body.teachers)
    _commit(db, "Module")
    audit(db, user, "create", "module", mod.id, {"code": mod.code}, commit=True)
    return ser.module(db.scalar(_module_q().where(m.Module.id == mod.id)))


@router.put("/modules/{mid}")
def update_module(mid: int, body: sc.ModuleIn, db: Session = Depends(get_db), user=Depends(planner)):
    mod = db.scalar(_module_q().where(m.Module.id == mid))
    if not mod:
        raise HTTPException(404, "Module not found")
    for k, v in _module_data(db, body).items():
        setattr(mod, k, v)
    if body.teachers is not None:
        _set_module_teachers(db, mod, body.teachers)
    _commit(db, "Module")
    audit(db, user, "update", "module", mid, {}, commit=True)
    return ser.module(db.scalar(_module_q().where(m.Module.id == mid)))


@router.delete("/modules/{mid}")
def delete_module(mid: int, db: Session = Depends(get_db), user=Depends(admin)):
    db.delete(_get(db, m.Module, mid, "Module"))
    _commit(db, "Module")
    audit(db, user, "delete", "module", mid, {}, commit=True)
    return {"ok": True}


# ---------------- rooms ----------------
@router.get("/rooms")
def list_rooms(db: Session = Depends(get_db), user=Depends(viewer)):
    d = dept_id(db)
    occupants: dict[int, list[str]] = {}
    for t in db.scalars(select(m.Teacher).where(m.Teacher.office_id.is_not(None))):
        occupants.setdefault(t.office_id, []).append(t.full_name)
    rooms = db.scalars(select(m.Room).order_by(m.Room.type, m.Room.code)).all()
    return [ser.room(r) | {"in_pool": r.department_id == d or r.is_shared,
                           "own": r.department_id == d, "occupants": occupants.get(r.id, [])} for r in rooms]


@router.post("/rooms")
def create_room(body: sc.RoomIn, db: Session = Depends(get_db), user=Depends(planner)):
    if body.type == "TEACHER_OFFICE" and body.capacity > m.OFFICE_MAX_TEACHERS:
        raise HTTPException(422, f"A teacher office accommodates at most {m.OFFICE_MAX_TEACHERS} teachers")
    r = m.Room(department_id=dept_id(db), **body.model_dump())
    db.add(r)
    _commit(db, "Room")
    audit(db, user, "create", "room", r.id, {"code": r.code}, commit=True)
    return ser.room(r)


@router.put("/rooms/{rid}")
def update_room(rid: int, body: sc.RoomIn, db: Session = Depends(get_db), user=Depends(planner)):
    r = _get(db, m.Room, rid, "Room")
    if body.type == "TEACHER_OFFICE" and body.capacity > m.OFFICE_MAX_TEACHERS:
        raise HTTPException(422, f"A teacher office accommodates at most {m.OFFICE_MAX_TEACHERS} teachers")
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    _commit(db, "Room")
    audit(db, user, "update", "room", rid, {}, commit=True)
    return ser.room(r)


@router.delete("/rooms/{rid}")
def delete_room(rid: int, db: Session = Depends(get_db), user=Depends(admin)):
    db.delete(_get(db, m.Room, rid, "Room"))
    _commit(db, "Room")
    audit(db, user, "delete", "room", rid, {}, commit=True)
    return {"ok": True}


@router.get("/reservations")
def list_reservations(room_id: int | None = Query(None), db: Session = Depends(get_db), user=Depends(viewer)):
    q = select(m.RoomReservation).order_by(m.RoomReservation.id.desc())
    if room_id:
        q = q.where(m.RoomReservation.room_id == room_id)
    return [ser.reservation(x) for x in db.scalars(q)]


@router.post("/reservations")
def create_reservation(body: sc.ReservationIn, db: Session = Depends(get_db), user=Depends(planner)):
    from ..optimizer.problem import overlaps, to_min
    room = _get(db, m.Room, body.room_id, "Room")
    if (body.date is None) == (body.day is None):
        raise HTTPException(422, "Give either a date (one-off) or a weekday (weekly)")
    if body.day and body.day not in m.STUDY_DAYS:
        raise HTTPException(422, "Invalid weekday")
    if body.start >= body.end:
        raise HTTPException(422, "start must be before end")
    from ..optimizer.replacement import weekday_code
    day = body.day or weekday_code(body.date)
    for x in db.scalars(select(m.RoomReservation).where(m.RoomReservation.room_id == room.id)):
        same = (x.day == day) or (body.date is not None and x.date == body.date) or \
               (body.day is not None and x.date is not None and weekday_code(x.date) == body.day)
        if same and overlaps(to_min(x.start), to_min(x.end), to_min(body.start), to_min(body.end)):
            raise HTTPException(409, f"Overlaps an existing reservation of {room.code} ({x.start}-{x.end})")
    # never silently overlap the active weekly timetable
    for tt in db.scalars(select(m.Timetable).where(m.Timetable.is_active.is_(True))):
        for s in tt.sessions:
            if s.room_id == room.id and s.day == day:
                sl = tt.slots[s.slot]
                if overlaps(to_min(sl["start"]), to_min(sl["end"]), to_min(body.start), to_min(body.end)):
                    raise HTTPException(409, f"{room.code} hosts {s.module.code} {s.session_type} at "
                                             f"{sl['start']} in the active timetable '{tt.name}'")
    x = m.RoomReservation(**body.model_dump())
    db.add(x)
    _commit(db, "Reservation")
    audit(db, user, "create", "reservation", x.id, {"room": room.code}, commit=True)
    return ser.reservation(x)


@router.delete("/reservations/{xid}")
def delete_reservation(xid: int, db: Session = Depends(get_db), user=Depends(planner)):
    db.delete(_get(db, m.RoomReservation, xid, "Reservation"))
    _commit(db, "Reservation")
    return {"ok": True}
