"""Examination planning, replacement sessions and the optimisation dashboard."""
from __future__ import annotations

from ..serializers import group_label

from collections import Counter, defaultdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from .. import schemas as sc
from .. import serializers as ser
from ..database import get_db
from ..optimizer import replacement as rep
from ..optimizer.engine import settings as load_settings
from ..optimizer.exam_solver import plan_exams, validate_plan
from ..optimizer.problem import from_min, to_min
from ..services.audit import audit
from ..services.auth import planner, viewer
from .academic import dept_id

router = APIRouter(prefix="/api", tags=["operations"])


# ---------------- examinations ----------------
def _plan_q():
    return select(m.ExamPlan).options(
        selectinload(m.ExamPlan.exams).selectinload(m.ExamSession.module),
        selectinload(m.ExamPlan.exams).selectinload(m.ExamSession.allocations).selectinload(m.ExamRoomAllocation.room),
        selectinload(m.ExamPlan.exams).selectinload(m.ExamSession.allocations).selectinload(m.ExamRoomAllocation.group)
        .selectinload(m.StudentGroup.program),
        selectinload(m.ExamPlan.exams).selectinload(m.ExamSession.invigilations).selectinload(m.ExamInvigilation.teacher),
        selectinload(m.ExamPlan.exams).selectinload(m.ExamSession.invigilations).selectinload(m.ExamInvigilation.room))


def plan_dict(plan: m.ExamPlan, full: bool = True) -> dict:
    out = {"id": plan.id, "name": plan.name, "academic_year": plan.academic_year, "period": plan.period,
           "start_date": plan.start_date.isoformat(), "end_date": plan.end_date.isoformat(), "status": plan.status,
           "stats": plan.stats, "params": plan.params, "created_at": plan.created_at.isoformat()}
    if full:
        exams = []
        for e in sorted(plan.exams, key=lambda e: (e.date, e.start)):
            rooms = defaultdict(lambda: {"students": 0, "groups": [], "invigilators": []})
            for a in e.allocations:
                rooms[a.room.code]["students"] += a.n_students
                rooms[a.room.code]["groups"].append(group_label(a.group))
                rooms[a.room.code]["capacity"] = a.room.capacity
            for i in e.invigilations:
                rooms[i.room.code]["invigilators"].append({"id": i.teacher_id, "name": i.teacher.full_name,
                                                           "role": i.role})
            exams.append({"id": e.id, "module_id": e.module_id, "module_code": e.module.code,
                          "module_name": e.module.name, "level": e.module.level, "date": e.date.isoformat(),
                          "weekday": rep.weekday_code(e.date), "start": e.start, "end": e.end,
                          "students": sum(a.n_students for a in e.allocations),
                          "rooms": [{"room": k, **v} for k, v in rooms.items()]})
        out["exams"] = exams
    return out


@router.get("/exams/plans")
def list_plans(db: Session = Depends(get_db), user=Depends(viewer)):
    return [plan_dict(p, False) for p in db.scalars(select(m.ExamPlan).order_by(m.ExamPlan.id.desc()))]


@router.get("/exams/plans/{pid}")
def get_plan(pid: int, db: Session = Depends(get_db), user=Depends(viewer)):
    plan = db.scalar(_plan_q().where(m.ExamPlan.id == pid))
    if not plan:
        raise HTTPException(404, "Exam plan not found")
    return plan_dict(plan) | {"validation": validate_plan(db, plan)}


@router.post("/exams/plans")
def create_plan(body: sc.ExamPlanIn, db: Session = Depends(get_db), user=Depends(planner)):
    if body.end_date < body.start_date:
        raise HTTPException(422, "End date precedes start date")
    if (body.end_date - body.start_date).days > 60:
        raise HTTPException(422, "Exam period limited to 60 days")
    st = load_settings(db)
    params = body.model_dump(mode="json")
    result = plan_exams(db, dept_id(db), params, st["exam"])
    plan = m.ExamPlan(department_id=dept_id(db), name=body.name, academic_year=body.academic_year,
                      period=body.period, start_date=body.start_date, end_date=body.end_date, params=params,
                      status=result["status"], stats={**result.get("stats", {}), "issues": result.get("issues", [])})
    db.add(plan)
    db.flush()
    for ex in result.get("exams", []):
        es = m.ExamSession(plan_id=plan.id, module_id=ex["module_id"], date=ex["date"], start=ex["start"], end=ex["end"])
        db.add(es)
        db.flush()
        for a in ex["allocations"]:
            db.add(m.ExamRoomAllocation(exam_id=es.id, room_id=a["room_id"], group_id=a["group_id"],
                                        n_students=len(a["student_ids"]), student_ids=a["student_ids"]))
        for i in ex["invigilations"]:
            db.add(m.ExamInvigilation(exam_id=es.id, room_id=i["room_id"], teacher_id=i["teacher_id"], role=i["role"]))
    audit(db, user, "generate", "exam_plan", plan.id, {"status": plan.status})
    db.commit()
    plan = db.scalar(_plan_q().where(m.ExamPlan.id == plan.id))
    return plan_dict(plan) | {"validation": validate_plan(db, plan)}


@router.delete("/exams/plans/{pid}")
def delete_plan(pid: int, db: Session = Depends(get_db), user=Depends(planner)):
    plan = db.get(m.ExamPlan, pid)
    if not plan:
        raise HTTPException(404, "Exam plan not found")
    db.delete(plan)
    audit(db, user, "delete", "exam_plan", pid)
    db.commit()
    return {"ok": True}


@router.get("/exams/plans/{pid}/invigilators")
def invigilators(pid: int, db: Session = Depends(get_db), user=Depends(viewer)):
    plan = db.scalar(_plan_q().where(m.ExamPlan.id == pid))
    if not plan:
        raise HTTPException(404, "Exam plan not found")
    by_t = defaultdict(list)
    for e in plan.exams:
        for i in e.invigilations:
            by_t[i.teacher.full_name].append({"date": e.date.isoformat(), "start": e.start, "end": e.end,
                                              "module": e.module.code, "room": i.room.code, "role": i.role})
    return [{"teacher": k, "count": len(v), "duties": sorted(v, key=lambda x: (x["date"], x["start"]))}
            for k, v in sorted(by_t.items(), key=lambda kv: -len(kv[1]))]


# ---------------- replacement sessions ----------------
def _load(db: Session, body):
    teacher = db.scalar(select(m.Teacher).where(m.Teacher.id == body.teacher_id)
                        .options(selectinload(m.Teacher.qualifications)))
    module = db.get(m.Module, body.module_id)
    group = db.get(m.StudentGroup, body.group_id)
    if not teacher or not module or not group:
        raise HTTPException(404, "Teacher, module or group not found")
    return teacher, module, group


@router.post("/replacements/search")
def replacement_search(body: sc.ReplacementSearchIn, db: Session = Depends(get_db), user=Depends(viewer)):
    teacher, module, group = _load(db, body)
    return rep.search(db, load_settings(db), teacher, module, group, body.session_type, body.preferred_date,
                      body.preferred_time, body.duration_min, body.window_days)


@router.post("/replacements")
def replacement_confirm(body: sc.ReplacementConfirmIn, db: Session = Depends(get_db), user=Depends(planner)):
    teacher, module, group = _load(db, body)
    # re-run the search for exactly this date to guarantee the slot is still valid (no race)
    res = rep.search(db, load_settings(db), teacher, module, group, body.session_type, body.date, body.start,
                     body.duration_min, window_days=0, limit=500)
    if res["errors"]:
        raise HTTPException(409, {"message": "Invalid replacement", "violations": res["errors"]})
    ok = [a for a in res["alternatives"] if a["start"] == body.start and a["date"] == body.date.isoformat()
          and (body.room_id is None or a["room_id"] == body.room_id or body.room_id in
               [r.id for r in db.scalars(select(m.Room).where(m.Room.code.in_(a["other_rooms"])))])]
    if not ok:
        raise HTTPException(409, "This alternative is no longer valid (a resource became busy). Search again.")
    choice = ok[0]
    room_id = body.room_id if body.room_id is not None else choice["room_id"]
    end = from_min(to_min(body.start) + body.duration_min)
    active = rep.active_timetable_for(db, body.date, load_settings(db))
    r = m.ReplacementSession(timetable_id=active.id if active else None, teacher_id=teacher.id, module_id=module.id,
                             group_id=group.id, room_id=room_id, session_type=body.session_type, date=body.date,
                             start=body.start, end=end, score=choice["suitability"], reason=body.reason)
    db.add(r)
    db.flush()
    if room_id:
        db.add(m.RoomReservation(room_id=room_id, date=body.date, start=body.start, end=end,
                                 purpose=f"Replacement {module.code} {body.session_type} – {group.code}",
                                 replacement_id=r.id))
    audit(db, user, "confirm", "replacement", r.id, {"date": body.date.isoformat(), "start": body.start,
                                                     "teacher": teacher.full_name, "module": module.code,
                                                     "room_id": room_id, "suitability": choice["suitability"]})
    db.commit()
    return replacement_dict(db.get(m.ReplacementSession, r.id))


def replacement_dict(r: m.ReplacementSession) -> dict:
    return {"id": r.id, "date": r.date.isoformat(), "weekday": rep.weekday_code(r.date), "start": r.start,
            "end": r.end, "teacher": r.teacher.full_name, "teacher_id": r.teacher_id, "module": r.module.code,
            "module_name": r.module.name, "group": f"{r.group.level}-{r.group.code}", "group_id": r.group_id,
            "room": r.room.code if r.room else "Online", "type": r.session_type, "status": r.status,
            "suitability": r.score, "reason": r.reason, "created_at": r.created_at.isoformat()}


@router.get("/replacements")
def list_replacements(db: Session = Depends(get_db), user=Depends(viewer)):
    return [replacement_dict(r) for r in db.scalars(select(m.ReplacementSession)
                                                    .order_by(m.ReplacementSession.date.desc()))]


@router.post("/replacements/{rid}/cancel")
def cancel_replacement(rid: int, db: Session = Depends(get_db), user=Depends(planner)):
    r = db.get(m.ReplacementSession, rid)
    if not r:
        raise HTTPException(404, "Replacement not found")
    r.status = "cancelled"
    for res in db.scalars(select(m.RoomReservation).where(m.RoomReservation.replacement_id == rid)):
        db.delete(res)
    audit(db, user, "cancel", "replacement", rid)
    db.commit()
    return replacement_dict(r)


# ---------------- dashboard ----------------
@router.get("/dashboard")
def dashboard(timetable_id: int | None = None, db: Session = Depends(get_db), user=Depends(viewer)):
    did = dept_id(db)
    st = load_settings(db)
    period = st["institution"].get("current_period", "odd")
    counts = {
        "groups": db.scalar(select(func.count()).select_from(m.StudentGroup).where(m.StudentGroup.department_id == did)),
        "students": db.scalar(select(func.count()).select_from(m.Student)),
        "teachers": db.scalar(select(func.count()).select_from(m.Teacher).where(m.Teacher.department_id == did)),
        "modules": db.scalar(select(func.count()).select_from(m.Module).where(m.Module.department_id == did)),
        "rooms": db.scalar(select(func.count()).select_from(m.Room).where(m.Room.department_id == did)),
        "teaching_rooms": db.scalar(select(func.count()).select_from(m.Room).where(
            m.Room.department_id == did, m.Room.type.in_(m.TEACHING_ROOM_TYPES))),
        "programs": db.scalar(select(func.count()).select_from(m.Program).where(m.Program.department_id == did)),
        "timetables": db.scalar(select(func.count()).select_from(m.Timetable)),
        "exam_plans": db.scalar(select(func.count()).select_from(m.ExamPlan)),
        "replacements": db.scalar(select(func.count()).select_from(m.ReplacementSession).where(
            m.ReplacementSession.status == "confirmed")),
    }
    q = select(m.Timetable).options(selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.groups),
                                    selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.room),
                                    selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.teacher))
    if timetable_id:
        tt = db.scalar(q.where(m.Timetable.id == timetable_id))
    else:
        tt = db.scalar(q.where(m.Timetable.is_active.is_(True), m.Timetable.mode == "normal",
                               m.Timetable.period == period)) or db.scalar(q.order_by(m.Timetable.id.desc()))
    out = {"counts": counts, "timetable": None}
    if not tt:
        return out
    stats = tt.stats or {}
    rooms = db.scalars(select(m.Room).where(m.Room.type.in_(m.TEACHING_ROOM_TYPES))).all()
    pool = [r for r in rooms if r.department_id == did or r.is_shared]
    n_slots = len(tt.days) * len(tt.slots)
    used = Counter(s.room_id for s in tt.sessions if s.room_id)
    room_util = [{"room": r.code, "type": r.type, "used": used.get(r.id, 0), "slots": n_slots,
                  "pct": round(100 * used.get(r.id, 0) / n_slots, 1)} for r in pool]
    seat = []
    for s in tt.sessions:
        if s.room:
            seat.append(sum(g.size for g in s.groups) / s.room.capacity)
    by_type = defaultdict(lambda: [0, 0])
    for r in room_util:
        by_type[r["type"]][0] += r["used"]
        by_type[r["type"]][1] += r["slots"]
    teacher_load = Counter(s.teacher_id for s in tt.sessions)
    teachers = db.scalars(select(m.Teacher).where(m.Teacher.department_id == did)).all()
    slot_minutes = to_min(tt.slots[0]["end"]) - to_min(tt.slots[0]["start"])
    tl = [{"teacher": t.full_name, "short": f"{t.first_name[0]}. {t.last_name}", "sessions": teacher_load.get(t.id, 0),
           "hours": round(teacher_load.get(t.id, 0) * slot_minutes / 60, 1), "capacity_hours": t.weekly_hours,
           "grade": t.grade} for t in teachers]
    group_load = Counter()
    group_days = defaultdict(set)
    for s in tt.sessions:
        for g in s.groups:
            group_load[g.id] += 1
            group_days[g.id].add(s.day)
    groups = db.scalars(select(m.StudentGroup).options(selectinload(m.StudentGroup.program))
                        .where(m.StudentGroup.department_id == did)).all()
    gl = [{"group": group_label(g), "sessions": group_load.get(g.id, 0),
           "hours": round(group_load.get(g.id, 0) * slot_minutes / 60, 1), "days": len(group_days.get(g.id, ())),
           "rest_day": next((d for d in tt.days if d not in group_days.get(g.id, set())), None)} for g in groups]
    daily = [{"day": d, "sessions": sum(1 for s in tt.sessions if s.day == d),
              **{f"slot{i}": sum(1 for s in tt.sessions if s.day == d and s.slot == i) for i in range(len(tt.slots))}}
             for d in tt.days]
    by_slot = [{"slot": f"{sl['start']}", "sessions": sum(1 for s in tt.sessions if s.slot == i)}
               for i, sl in enumerate(tt.slots)]
    occupied_now = len({s.room_id for s in tt.sessions if s.room_id})
    val = stats.get("validation") or {}
    out["timetable"] = ser.timetable_summary(tt) | {
        "stats": {k: stats.get(k) for k in ("status", "proven_optimal", "required_sessions", "scheduled_sessions",
                                            "unscheduled_sessions", "objective", "best_bound", "gap_pct", "terms",
                                            "solver", "teacher_stage", "trace", "baseline", "evaluation",
                                            "total_time_s", "issues", "counterfactual", "generated_at")},
        "validation": val,
        "room_utilization_pct": round(100 * sum(used.values()) / max(1, len(pool) * n_slots), 1),
        "seat_utilization_pct": round(100 * sum(seat) / max(1, len(seat)), 1),
        "rooms_used": occupied_now, "rooms_unused": len(pool) - occupied_now, "rooms_in_pool": len(pool),
        "room_utilization": sorted(room_util, key=lambda r: -r["pct"]),
        "room_type_utilization": [{"type": k, "pct": round(100 * v[0] / max(v[1], 1), 1), "used": v[0], "slots": v[1]}
                                  for k, v in by_type.items()],
        "teacher_workload": sorted(tl, key=lambda x: -x["sessions"]),
        "group_workload": gl, "daily": daily, "by_slot": by_slot,
        "conflicts": val.get("conflicts", 0),
    }
    return out
