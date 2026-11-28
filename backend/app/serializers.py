"""ORM -> JSON helpers (explicit field lists; never leaks password hashes)."""
from __future__ import annotations

from . import models as m


def program(p: m.Program) -> dict:
    return {"id": p.id, "code": p.code, "name": p.name, "cycle": p.cycle, "levels": p.levels,
            "department_id": p.department_id}


def group(g: m.StudentGroup) -> dict:
    return {"id": g.id, "program_id": g.program_id, "program": g.program.code if g.program else None,
            "level": g.level, "semester": g.semester, "section": g.section, "cohort": g.section, "code": g.code,
            "size": g.size, "capacity": g.capacity, "academic_year": g.academic_year, "label": group_label(g)}


def group_label(g: m.StudentGroup) -> str:
    """Promotion · group (lecture cohort) · section (TD/TP unit), e.g. L1-MI G1-A."""
    prog = g.program.code if g.program else ""
    return f"{g.level}-{prog} G{g.section}-{g.code}"


def student(s: m.Student) -> dict:
    return {"id": s.id, "group_id": s.group_id, "matricule": s.matricule, "first_name": s.first_name,
            "last_name": s.last_name}


def teacher(t: m.Teacher) -> dict:
    return {"id": t.id, "first_name": t.first_name, "last_name": t.last_name, "full_name": t.full_name,
            "email": t.email, "phone": t.phone, "grade": t.grade, "specialty": t.specialty,
            "authorized_levels": t.authorized_levels, "max_groups": t.max_groups, "weekly_hours": t.weekly_hours,
            "unavailability": t.unavailability or {}, "avoid": t.avoid or {}, "office_id": t.office_id,
            "qualifications": [{"module_id": q.module_id, "session_types": q.session_types,
                                "module_code": q.module.code if q.module else None} for q in t.qualifications]}


def module(mod: m.Module) -> dict:
    return {"id": mod.id, "program_id": mod.program_id, "program": mod.program.code if mod.program else "Common",
            "code": mod.code, "name": mod.name, "level": mod.level, "semester": mod.semester,
            "n_course": mod.n_course, "n_td": mod.n_td, "n_tp": mod.n_tp, "n_online": mod.n_online,
            "weekly_hours": round(1.5 * (mod.n_course + mod.n_td + mod.n_tp + mod.n_online), 1),
            "room_requirements": mod.room_requirements or {}, "coefficient": mod.coefficient,
            "exam_duration_min": mod.exam_duration_min,
            "teachers": [{"teacher_id": q.teacher_id, "session_types": q.session_types,
                          "name": q.teacher.full_name if q.teacher else None} for q in mod.qualifications]}


def room(r: m.Room) -> dict:
    return {"id": r.id, "department_id": r.department_id, "code": r.code, "name": r.name, "type": r.type,
            "capacity": r.capacity, "equipment": r.equipment or [], "building": r.building, "floor": r.floor,
            "is_available": r.is_available, "is_shared": r.is_shared, "unavailability": r.unavailability or {}}


def reservation(x: m.RoomReservation) -> dict:
    return {"id": x.id, "room_id": x.room_id, "date": x.date.isoformat() if x.date else None, "day": x.day,
            "start": x.start, "end": x.end, "purpose": x.purpose, "replacement_id": x.replacement_id}


def timetable_summary(t: m.Timetable) -> dict:
    s = t.stats or {}
    return {"id": t.id, "name": t.name, "period": t.period, "mode": t.mode, "status": t.status,
            "academic_year": t.academic_year, "is_active": t.is_active, "created_at": t.created_at.isoformat(),
            "source_timetable_id": t.source_timetable_id,
            "scheduled": s.get("scheduled_sessions"), "required": s.get("required_sessions"),
            "objective": (s.get("evaluation") or {}).get("weighted_objective"),
            "time_s": s.get("total_time_s"), "slots": t.slots, "days": t.days}


def session(s: m.ScheduledSession) -> dict:
    return {"id": s.id, "module_id": s.module_id, "module_code": s.module.code, "module_name": s.module.name,
            "teacher_id": s.teacher_id, "teacher": s.teacher.full_name, "room_id": s.room_id,
            "room": s.room.code if s.room else "Online", "type": s.session_type, "day": s.day, "slot": s.slot,
            "unit_key": s.unit_key, "occurrence": s.occurrence, "origin": s.origin,
            "level": s.module.level,
            "groups": [{"id": g.id, "label": group_label(g), "size": g.size}
                       for g in s.groups]}


def user(u: m.User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role, "is_active": u.is_active,
            "last_login": u.last_login.isoformat() if u.last_login else None}
