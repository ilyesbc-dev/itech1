"""AI timetable generation, versions, manual corrections, alternatives, availability matrix, Ramadan mode."""
from __future__ import annotations

from ..serializers import group_label

from collections import Counter, defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import database
from .. import models as m
from .. import schemas as sc
from .. import serializers as ser
from ..database import get_db
from ..optimizer import alternatives as alt
from ..optimizer.engine import jobs, placements_of, problem_for_timetable, settings as load_settings
from ..optimizer.evaluate import Placement, evaluate, validate
from ..optimizer.problem import blocked, overlaps, to_min
from ..optimizer.replacement import day_occupancy, weekday_code
from ..services.audit import audit
from ..services.auth import planner, viewer
from ..services.settings_defaults import compute_slots

router = APIRouter(prefix="/api", tags=["timetable"])


def _tt(db: Session, tid: int) -> m.Timetable:
    tt = db.scalar(select(m.Timetable).where(m.Timetable.id == tid).options(
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.groups).selectinload(m.StudentGroup.program),
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.module),
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.teacher),
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.room)))
    if not tt:
        raise HTTPException(404, "Timetable not found")
    return tt


def _resolve(db: Session, tid: int | None, mode: str = "normal") -> m.Timetable:
    if tid:
        return _tt(db, tid)
    period = load_settings(db)["institution"].get("current_period", "odd")
    tt = db.scalar(select(m.Timetable).where(m.Timetable.is_active.is_(True), m.Timetable.mode == mode,
                                             m.Timetable.period == period).order_by(m.Timetable.id.desc()))
    if not tt:
        tt = db.scalar(select(m.Timetable).where(m.Timetable.mode != "baseline").order_by(m.Timetable.id.desc()))
    if not tt:
        raise HTTPException(404, "No timetable generated yet")
    return _tt(db, tt.id)


# ---------------- generation ----------------
@router.post("/timetables/generate")
def generate(body: sc.GenerateIn, user=Depends(planner)):
    params = body.model_dump()
    params["username"] = user.username
    job = jobs.submit(params, database.SessionLocal)
    return job.as_dict()


@router.get("/jobs/{job_id}")
def job_status(job_id: str, user=Depends(viewer)):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job.as_dict()


@router.post("/jobs/{job_id}/stop")
def job_stop(job_id: str, user=Depends(planner)):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    job.stop_event.set()
    return {"ok": True, "message": "The solver will stop and keep the best solution found so far"}


# ---------------- versions ----------------
@router.get("/timetables")
def list_timetables(db: Session = Depends(get_db), user=Depends(viewer)):
    return [ser.timetable_summary(t) for t in db.scalars(select(m.Timetable).order_by(m.Timetable.id.desc()))]


@router.get("/timetables/active")
def active(mode: str = "normal", db: Session = Depends(get_db), user=Depends(viewer)):
    tt = _resolve(db, None, mode)
    return ser.timetable_summary(tt)


@router.get("/timetables/{tid}")
def get_timetable(tid: int, db: Session = Depends(get_db), user=Depends(viewer)):
    tt = _tt(db, tid)
    uns = db.scalars(select(m.UnscheduledSession).where(m.UnscheduledSession.timetable_id == tid)).all()
    return ser.timetable_summary(tt) | {
        "stats": tt.stats, "weights": tt.weights,
        "sessions": [ser.session(s) for s in tt.sessions],
        "unscheduled": [{"unit_key": u.unit_key, "module_id": u.module_id, "type": u.session_type,
                         "reason": u.reason} for u in uns]}


@router.post("/timetables/{tid}/activate")
def activate(tid: int, db: Session = Depends(get_db), user=Depends(planner)):
    tt = _tt(db, tid)
    val = (tt.stats or {}).get("validation") or {}
    if not tt.sessions or not val.get("hard_constraints_ok"):
        raise HTTPException(409, "Only a timetable that passes every hard constraint can be activated")
    for other in db.scalars(select(m.Timetable).where(m.Timetable.mode == tt.mode, m.Timetable.period == tt.period)):
        other.is_active = False
    tt.is_active = True
    audit(db, user, "activate", "timetable", tid)
    db.commit()
    return {"ok": True}


@router.delete("/timetables/{tid}")
def delete_timetable(tid: int, db: Session = Depends(get_db), user=Depends(planner)):
    tt = _tt(db, tid)
    if tt.is_active:
        raise HTTPException(409, "Deactivate (activate another version) before deleting the active timetable")
    for child in db.scalars(select(m.Timetable).where(m.Timetable.source_timetable_id == tid)):
        child.source_timetable_id = None
    db.delete(tt)
    audit(db, user, "delete", "timetable", tid)
    db.commit()
    return {"ok": True}


def _refresh_stats(db: Session, tt: m.Timetable, p, pls):
    st = load_settings(db)
    ts = st["timeslots_ramadan" if tt.mode == "ramadan" else "timeslots_normal"]
    val = validate(p, pls)
    ev = evaluate(p, pls, tt.weights or st["weights"], ts.get("slot_penalty"), None,
                  st["limits"]["comfortable_daily_sessions"], st["limits"]["max_consecutive"])
    stats = dict(tt.stats or {})
    stats["validation"] = val
    stats["evaluation"] = ev
    stats["scheduled_sessions"] = len(pls)
    stats["last_revalidated"] = date.today().isoformat()
    tt.stats = stats
    return val, ev


@router.post("/timetables/{tid}/validate")
def revalidate(tid: int, db: Session = Depends(get_db), user=Depends(viewer)):
    tt = _tt(db, tid)
    p = problem_for_timetable(db, tt)
    val, ev = _refresh_stats(db, tt, p, placements_of(p, tt))
    db.commit()
    return {"validation": val, "evaluation": ev}


# ---------------- manual corrections ----------------
@router.get("/timetables/{tid}/sessions/{sid}/alternatives")
def alternatives(tid: int, sid: int, db: Session = Depends(get_db), user=Depends(viewer)):
    tt = _tt(db, tid)
    p = problem_for_timetable(db, tt)
    pls = placements_of(p, tt)
    idx = next((i for i, pl in enumerate(pls) if pl.session_id == sid), None)
    if idx is None:
        raise HTTPException(404, "Session not found in this timetable")
    if pls[idx].unit_key not in p.units:
        raise HTTPException(409, "This session no longer matches current module data; regenerate")
    st = load_settings(db)
    ts = st["timeslots_ramadan" if tt.mode == "ramadan" else "timeslots_normal"]
    return {"moves": alt.move_options(p, pls, idx, tt.weights or st["weights"], ts.get("slot_penalty")),
            "teachers": alt.teacher_options(p, pls, idx)}


@router.patch("/timetables/{tid}/sessions/{sid}")
def move_session(tid: int, sid: int, body: sc.MoveIn, db: Session = Depends(get_db), user=Depends(planner)):
    tt = _tt(db, tid)
    p = problem_for_timetable(db, tt)
    pls = placements_of(p, tt)
    idx = next((i for i, pl in enumerate(pls) if pl.session_id == sid), None)
    if idx is None:
        raise HTTPException(404, "Session not found")
    if body.day not in p.days or body.slot >= len(p.slots):
        raise HTTPException(422, "Invalid day/slot (Friday is never allowed)")
    before = alt.violation_profile(p, pls)
    target = pls[idx]
    new_t = p.days.index(body.day) * len(p.slots) + body.slot
    u = p.units.get(target.unit_key)
    room_id = None if (u and u.online) else (body.room_id if body.room_id is not None else target.room_id)
    cand = list(pls)
    cand[idx] = Placement(target.unit_key, target.occurrence, target.teacher_id, room_id, new_t, sid)
    teacher_changed = body.teacher_id is not None and body.teacher_id != target.teacher_id
    if teacher_changed:  # a unit keeps one teacher (H15): reassign all its weekly sessions
        cand = [Placement(x.unit_key, x.occurrence, body.teacher_id, x.room_id, x.t, x.session_id)
                if x.unit_key == target.unit_key else x for x in cand]
    after = alt.violation_profile(p, cand)
    new_violations = alt.introduces_violations(before, after)
    if new_violations:
        rep = validate(p, cand)
        details = [c for c in rep["checks"] if c["code"] in new_violations]
        raise HTTPException(409, {"message": "Change rejected: it would introduce hard-constraint violations",
                                  "violations": details})
    s = next(x for x in tt.sessions if x.id == sid)
    s.day, s.slot, s.room_id, s.origin = body.day, body.slot, room_id, "manual"
    if teacher_changed:
        for x in tt.sessions:
            if x.unit_key == target.unit_key:
                x.teacher_id = body.teacher_id
    val, ev = _refresh_stats(db, tt, p, cand)
    audit(db, user, "manual_move", "session", sid,
          {"timetable": tid, "to": f"{body.day} slot {body.slot}", "room_id": room_id,
           "teacher_id": body.teacher_id, "objective_after": ev["weighted_objective"]})
    db.commit()
    return {"ok": True, "validation": val, "evaluation": ev}


# ---------------- availability matrix & occupancy ----------------
@router.get("/resources/matrix")
def matrix(kind: str = Query("room", pattern="^(room|teacher|group)$"), timetable_id: int | None = None,
           db: Session = Depends(get_db), user=Depends(viewer)):
    tt = _resolve(db, timetable_id)
    S = len(tt.slots)
    occupied: dict[int, dict[tuple[str, int], str]] = defaultdict(dict)
    for s in tt.sessions:
        label = f"{s.module.code} {s.session_type}"
        if kind == "room" and s.room_id:
            occupied[s.room_id][s.day, s.slot] = label + " · " + ", ".join(f"{g.level}-{g.code}" for g in s.groups)
        elif kind == "teacher":
            occupied[s.teacher_id][s.day, s.slot] = label + (f" · {s.room.code}" if s.room else " · online")
        elif kind == "group":
            for g in s.groups:
                occupied[g.id][s.day, s.slot] = label + f" · {s.teacher.last_name}"
    rows = []
    if kind == "room":
        did = db.scalar(select(m.Department.id).order_by(m.Department.id))
        res = db.scalars(select(m.RoomReservation).where(m.RoomReservation.day.is_not(None))).all()
        for r in db.scalars(select(m.Room).where(m.Room.type.in_(m.TEACHING_ROOM_TYPES)).order_by(m.Room.type, m.Room.code)):
            in_pool = r.department_id == did or r.is_shared
            cells = []
            for d in tt.days:
                for i, sl in enumerate(tt.slots):
                    if (d, i) in occupied[r.id]:
                        cells.append({"status": "occupied", "label": occupied[r.id][d, i]})
                    elif any(x.room_id == r.id and x.day == d and overlaps(to_min(x.start), to_min(x.end),
                             to_min(sl["start"]), to_min(sl["end"])) for x in res):
                        x = next(x for x in res if x.room_id == r.id and x.day == d)
                        cells.append({"status": "reserved", "label": x.purpose})
                    elif not r.is_available or not in_pool or blocked(r.unavailability, d, sl["start"], sl["end"]):
                        cells.append({"status": "unavailable", "label": "Out of pool" if not in_pool else "Unavailable"})
                    else:
                        cells.append({"status": "available", "label": ""})
            rows.append({"id": r.id, "label": r.code, "sub": f"{r.type} · {r.capacity}", "type": r.type,
                         "capacity": r.capacity, "equipment": r.equipment, "cells": cells})
    elif kind == "teacher":
        for t in db.scalars(select(m.Teacher).order_by(m.Teacher.last_name)):
            cells = []
            for d in tt.days:
                for i, sl in enumerate(tt.slots):
                    if (d, i) in occupied[t.id]:
                        cells.append({"status": "occupied", "label": occupied[t.id][d, i]})
                    elif blocked(t.unavailability, d, sl["start"], sl["end"]):
                        cells.append({"status": "unavailable", "label": "Declared unavailable"})
                    elif blocked(t.avoid, d, sl["start"], sl["end"]):
                        cells.append({"status": "reserved", "label": "Prefers to avoid"})
                    else:
                        cells.append({"status": "available", "label": ""})
            rows.append({"id": t.id, "label": t.full_name, "sub": t.grade, "cells": cells})
    else:
        for g in db.scalars(select(m.StudentGroup).options(selectinload(m.StudentGroup.program))
                            .order_by(m.StudentGroup.level, m.StudentGroup.program_id, m.StudentGroup.code)):
            cells = [{"status": "occupied", "label": occupied[g.id][d, i]} if (d, i) in occupied[g.id]
                     else {"status": "available", "label": ""} for d in tt.days for i in range(S)]
            rows.append({"id": g.id, "label": group_label(g), "sub": f"{g.size} students",
                         "cells": cells})
    return {"timetable": ser.timetable_summary(tt), "days": tt.days, "slots": tt.slots, "rows": rows}


@router.get("/resources/occupancy")
def occupancy(on: date, time: str = Query(..., pattern=sc.HHMM.pattern), db: Session = Depends(get_db),
              user=Depends(viewer)):
    """Real-time room status on a calendar date (weekly timetable + replacements + reservations)."""
    st = load_settings(db)
    occ = day_occupancy(db, on, st)
    code = weekday_code(on)
    t0 = to_min(time)
    did = db.scalar(select(m.Department.id).order_by(m.Department.id))
    tt = occ["tt"]
    slot_len = 90
    if tt:
        for sl in tt.slots:
            if to_min(sl["start"]) <= t0 < to_min(sl["end"]):
                slot_len = to_min(sl["end"]) - t0
                break
    t1 = t0 + max(slot_len, 1)
    replacements = {r.room_id: r for r in db.scalars(select(m.ReplacementSession).where(
        m.ReplacementSession.date == on, m.ReplacementSession.status == "confirmed"))
        if r.room_id and overlaps(to_min(r.start), to_min(r.end), t0, t1)}
    weekly = defaultdict(list)
    if tt:
        for s in tt.sessions:
            sl = tt.slots[s.slot]
            if s.day == code and s.room_id and overlaps(to_min(sl["start"]), to_min(sl["end"]), t0, t1):
                weekly[s.room_id].append(f"{s.module.code} {s.session_type} · {s.teacher.last_name} · "
                                         + ", ".join(f"{g.level}-{g.code}" for g in s.groups))
    offices = Counter(t.office_id for t in db.scalars(select(m.Teacher).where(m.Teacher.office_id.is_not(None))))
    out = []
    for r in db.scalars(select(m.Room).order_by(m.Room.building, m.Room.floor, m.Room.code)):
        in_pool = r.department_id == did or r.is_shared
        status, label = "available", ""
        if code == "FRI":
            status, label = "unavailable", "Friday – holiday"
        elif not r.is_available or not in_pool or blocked(r.unavailability, code, time, f"{t1 // 60:02d}:{t1 % 60:02d}"):
            status, label = "unavailable", "Outside department pool" if not in_pool else "Out of service"
        elif r.id in weekly:
            status, label = "occupied", weekly[r.id][0]
        elif r.id in replacements:
            status, label = "reserved", f"Replacement {replacements[r.id].module.code}"
        else:
            hits = [lbl for a, b, lbl in occ["room"].get(r.id, []) if overlaps(a, b, t0, t1)]
            if hits:
                status, label = "reserved", hits[0]
        if r.type == "TEACHER_OFFICE" and status == "available":
            n = offices.get(r.id, 0)
            label = f"{n}/{m.OFFICE_MAX_TEACHERS} teachers assigned"
        out.append(ser.room(r) | {"status": status, "label": label, "in_pool": in_pool})
    return {"date": on.isoformat(), "weekday": code, "time": time, "timetable": tt.name if tt else None,
            "rooms": out, "counts": dict(Counter(x["status"] for x in out))}


# ---------------- Ramadan mode ----------------
@router.get("/ramadan")
def ramadan_info(db: Session = Depends(get_db), user=Depends(viewer)):
    st = load_settings(db)
    period = st["institution"].get("current_period", "odd")
    normal = db.scalar(select(m.Timetable).where(m.Timetable.mode == "normal", m.Timetable.is_active.is_(True),
                                                 m.Timetable.period == period))
    rams = db.scalars(select(m.Timetable).where(m.Timetable.mode == "ramadan").order_by(m.Timetable.id.desc())).all()
    return {"config": st["timeslots_ramadan"], "normal_slots": st["timeslots_normal"]["slots"],
            "normal_active": ser.timetable_summary(normal) if normal else None,
            "ramadan_timetables": [ser.timetable_summary(t) for t in rams]}


@router.put("/ramadan/config")
def ramadan_config(body: sc.RamadanConfigIn, db: Session = Depends(get_db), user=Depends(planner)):
    if body.start_date > body.end_date:
        raise HTTPException(422, "Ramadan start must precede its end")
    try:
        slots = compute_slots(body.opening, body.closing, body.session_minutes, body.break_minutes)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if not slots:
        raise HTTPException(422, "No session fits between opening and closing hours")
    st = load_settings(db)
    cfg = dict(st["timeslots_ramadan"])
    cfg.update(opening=body.opening, closing=body.closing, session_minutes=body.session_minutes,
               break_minutes=body.break_minutes, slots=slots, start_date=body.start_date.isoformat(),
               end_date=body.end_date.isoformat())
    pen = [0] * len(slots)
    if len(slots) >= 3:
        pen[-1] = 1
    cfg["slot_penalty"] = pen
    db.merge(m.Setting(key="timeslots_ramadan", value=cfg))
    audit(db, user, "update", "ramadan_config", "-", {"slots": len(slots)})
    db.commit()
    return cfg


@router.post("/ramadan/generate")
def ramadan_generate(time_limit: float = Query(30, ge=2, le=600), source_id: int | None = None,
                     db: Session = Depends(get_db), user=Depends(planner)):
    st = load_settings(db)
    src = db.get(m.Timetable, source_id) if source_id else db.scalar(
        select(m.Timetable).where(m.Timetable.mode == "normal", m.Timetable.is_active.is_(True),
                                  m.Timetable.period == st["institution"].get("current_period", "odd")))
    if not src or src.mode != "normal":
        raise HTTPException(409, "Generate and activate a normal timetable first")
    params = {"mode": "ramadan", "period": src.period, "time_limit": time_limit,
              "reference_timetable_id": src.id, "username": user.username, "weights": src.weights,
              "name": f"Ramadan – derived from #{src.id}"}
    return jobs.submit(params, database.SessionLocal).as_dict()


@router.get("/history")
def history(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), user=Depends(viewer)):
    rows = db.scalars(select(m.AuditLog).order_by(m.AuditLog.id.desc()).limit(limit))
    return [{"id": a.id, "ts": a.ts.isoformat(), "user": a.username, "action": a.action, "entity": a.entity,
             "entity_id": a.entity_id, "details": a.details} for a in rows]
