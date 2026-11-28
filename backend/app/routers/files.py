"""Intelligent import and professional exports."""
from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import config
from .. import models as m
from ..database import get_db
from ..services import exporter as ex
from ..services import importer, integrity
from ..services.audit import audit
from ..services.auth import planner, viewer
from .academic import dept_id

router = APIRouter(prefix="/api", tags=["files"])


@router.post("/import/preview")
async def import_preview(file: UploadFile = File(...), entity: str | None = Form(None),
                         mapping: str | None = Form(None), header_row: int | None = Form(None),
                         table_index: int | None = Form(None), default_section_id: int | None = Form(None),
                         db: Session = Depends(get_db), user=Depends(planner)):
    import json as _json
    limit = config.load_config()["limits"]["max_upload_bytes"]
    data = await file.read(limit + 1)
    mp = None
    if mapping:
        try:
            mp = _json.loads(mapping)
            if not isinstance(mp, dict) or len(mp) > 200:
                raise ValueError
            mp = {str(int(k)): str(v)[:40] for k, v in mp.items()}
        except (ValueError, TypeError):
            raise HTTPException(422, "Invalid column mapping")
    if entity is not None and entity not in importer.SYNONYMS:
        raise HTTPException(422, "Unknown entity")
    result = importer.preview(file.filename or "", data, db, dept_id(db), entity, mp, header_row, table_index,
                              default_section_id)
    digest = integrity.sha256_bytes(data)
    integrity.register_file("import", f"import:{(file.filename or 'file')[:80]}:{digest[:12]}", digest)
    result["sha256"] = digest
    return result


class CommitIn(BaseModel):
    entity: str = Field(pattern="^(teacher|module|group|room|student)$")
    rows: list[dict] = Field(max_length=5000)
    authorize_overwrite: bool = False
    default_section_id: int | None = None


@router.post("/import/commit")
def import_commit(body: CommitIn, db: Session = Depends(get_db), user=Depends(planner)):
    if body.authorize_overwrite and user.role not in ("admin", "planner"):
        raise HTTPException(403, "Overwriting records requires planner rights")
    res = importer.commit(body.entity, body.rows, body.authorize_overwrite, db, dept_id(db), body.default_section_id)
    audit(db, user, "import", body.entity, "-", {k: res[k] for k in ("created", "updated", "skipped")}
          | {"overwrite": body.authorize_overwrite})
    db.commit()
    return res


DOCS = {
    "timetable": "Timetable (group / teacher / room / all)",
    "modules": "Module list",
    "students": "Student list of a group",
    "exam_schedule": "Examination schedule",
    "invigilators": "Invigilator schedule",
    "exam_rooms": "Examination room allocation",
    "attendance": "Attendance sheets with signature column",
    "report": "Optimisation report",
}


@router.get("/export/history")
def export_history(db: Session = Depends(get_db), user=Depends(viewer)):
    from sqlalchemy import select
    rows = db.scalars(select(m.ExportRecord).order_by(m.ExportRecord.id.desc()).limit(200))
    return [{"id": r.id, "ts": r.ts.isoformat(timespec="seconds"), "filename": r.filename, "kind": r.kind, "fmt": r.fmt,
             "sha256": r.sha256, "user": r.username} for r in rows]


@router.get("/export/catalog")
def catalog(user=Depends(viewer)):
    return {"documents": DOCS, "formats": list(ex.RENDERERS)}


@router.get("/export/{doc}")
def export(doc: str, fmt: str = Query("pdf", pattern="^(pdf|xlsx|csv|docx)$"),
           kind: str = Query("group", pattern="^(group|teacher|room|all)$"), entity_id: int | None = None,
           timetable_id: int | None = None, plan_id: int | None = None, exam_id: int | None = None,
           group_id: int | None = None, lang: str = Query("fr", pattern="^(fr|en|ar)$"),
           db: Session = Depends(get_db), user=Depends(viewer)):
    if integrity.is_locked():
        raise HTTPException(423, "Exports are blocked until the integrity alert is reviewed by an administrator")
    if doc == "timetable":
        d = ex.timetable_doc(db, kind, entity_id, timetable_id)
    elif doc == "modules":
        d = ex.module_list_doc(db)
    elif doc == "students":
        if not group_id:
            raise HTTPException(422, "group_id required")
        d = ex.student_list_doc(db, group_id)
    elif doc in ("exam_schedule", "invigilators", "exam_rooms", "attendance"):
        if not plan_id:
            raise HTTPException(422, "plan_id required")
        d = {"exam_schedule": lambda: ex.exam_schedule_doc(db, plan_id),
             "invigilators": lambda: ex.invigilator_doc(db, plan_id),
             "exam_rooms": lambda: ex.room_allocation_doc(db, plan_id),
             "attendance": lambda: ex.attendance_doc(db, plan_id, exam_id)}[doc]()
    elif doc == "report":
        d = ex.optimisation_report_doc(db, timetable_id)
    else:
        raise HTTPException(404, "Unknown document")
    render, mime = ex.RENDERERS[fmt]
    d = ex.localize(d, ex.doc_lang(lang))
    data = render(d, ex.header_info(db, lang))
    digest = integrity.sha256_bytes(data)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", d.title).strip("_")[:50]
    fname = f"Slotify_{slug}_{datetime.now():%Y%m%d_%H%M%S}.{fmt}"
    (config.EXPORT_DIR / fname).write_bytes(data)
    integrity.register_file("export", fname, digest)
    db.add(m.ExportRecord(filename=fname, kind=doc, fmt=fmt, sha256=digest, username=user.username))
    db.commit()
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{fname}"', "X-Content-SHA256": digest,
        "Access-Control-Expose-Headers": "Content-Disposition, X-Content-SHA256"})
