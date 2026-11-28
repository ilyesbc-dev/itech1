"""Groups & sections, students directory, automatic distribution."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from .. import schemas as sc
from ..database import get_db
from ..serializers import group_label
from ..services import sections as svc
from ..services.audit import audit
from ..services.auth import admin, planner, viewer
from .academic import dept_id

router = APIRouter(prefix="/api", tags=["sections"])


@router.get("/sections/tree")
def sections_tree(year: str | None = None, db: Session = Depends(get_db), user=Depends(viewer)):
    return svc.tree(db, dept_id(db), year)


@router.post("/sections/distribute/preview")
def distribute_preview(body: sc.DistributeIn, db: Session = Depends(get_db), user=Depends(planner)):
    return svc.distribution_preview(db, body.level, body.program_id, body.academic_year, body.n_groups,
                                    body.n_sections, body.max_capacity, body.order)


@router.post("/sections/distribute/apply")
def distribute_apply(body: sc.DistributeIn, db: Session = Depends(get_db), user=Depends(planner)):
    try:
        res = svc.distribution_apply(db, body.level, body.program_id, body.academic_year, body.n_groups,
                                     body.n_sections, body.max_capacity, body.order)
        audit(db, user, "distribute", "sections", f"{body.level}-{res['program']}",
              {"students": res["total_students"], "sections": len(res["sections"]), "moved": res["moved_students"]})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return res


@router.post("/sections/move")
def move(body: sc.MoveStudentsIn, db: Session = Depends(get_db), user=Depends(planner)):
    try:
        res = svc.move_students(db, body.student_ids, body.target_section_id)
        audit(db, user, "move_students", "section", body.target_section_id, {"count": res["moved"]})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return res


@router.delete("/sections/{sid}")
def delete_section(sid: int, move_to: int | None = None, force: bool = False, db: Session = Depends(get_db),
                   user=Depends(admin)):
    sec = db.get(m.StudentGroup, sid)
    if not sec:
        raise HTTPException(404, "Section not found")
    n = db.scalar(select(func.count()).select_from(m.Student).where(m.Student.group_id == sid))
    if n and not move_to:
        raise HTTPException(409, {"message": "Section not empty", "violations": [
            f"{n} students are enrolled: choose a section to move them to first"]})
    if svc.used_in_timetables(db, [sid]) and not force:
        raise HTTPException(409, {"message": "Section used by a stored timetable", "violations": [
            "Confirm deletion explicitly; the timetable must then be regenerated"]})
    try:
        if n:
            svc.move_students(db, [s.id for s in db.scalars(select(m.Student).where(m.Student.group_id == sid))], move_to)
        db.delete(sec)
        audit(db, user, "delete", "section", sid, {"moved_students": n, "to": move_to})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"ok": True, "moved": n}


@router.get("/students")
def list_students(level: str | None = None, program_id: int | None = None, section_id: int | None = None,
                  q: str | None = Query(None, max_length=80), limit: int = Query(500, ge=1, le=5000),
                  db: Session = Depends(get_db), user=Depends(viewer)):
    qq = select(m.Student).join(m.StudentGroup).options(
        selectinload(m.Student.group).selectinload(m.StudentGroup.program))
    if level:
        qq = qq.where(m.StudentGroup.level == level)
    if program_id:
        qq = qq.where(m.StudentGroup.program_id == program_id)
    if section_id:
        qq = qq.where(m.Student.group_id == section_id)
    if q:
        like = f"%{q}%"
        qq = qq.where(or_(m.Student.last_name.ilike(like), m.Student.first_name.ilike(like),
                          m.Student.matricule.ilike(like)))
    total = db.scalar(select(func.count()).select_from(qq.subquery()))
    rows = db.scalars(qq.order_by(m.Student.last_name, m.Student.first_name).limit(limit)).all()
    return {"total": total, "students": [{"id": s.id, "matricule": s.matricule, "last_name": s.last_name,
                                          "first_name": s.first_name, "section_id": s.group_id,
                                          "section": group_label(s.group), "level": s.group.level,
                                          "program": s.group.program.code} for s in rows]}
