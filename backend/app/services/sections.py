"""Groups & sections management and automatic student distribution.

Hierarchy: department → academic year → level → specialty (program) → semester
           → group (lecture cohort, ``StudentGroup.section``) → section (``StudentGroup`` row, TD/TP unit)
           → students.
Lectures (COURSE / ONLINE) are shared by all sections of a group; TD and TP are per section,
so the optimiser never double-counts students or rooms.
"""
from __future__ import annotations

import math
import string
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m


def section_letters(n: int) -> list[str]:
    return list(string.ascii_uppercase[:n])


def plan_distribution(n_students: int, n_groups: int, n_sections: int, max_capacity: int) -> list[tuple[str, str, int]]:
    """Balanced sizes (differ by at most one) for groups 1..n and sections A..; raises if capacity is insufficient."""
    k = n_groups * n_sections
    if n_students > k * max_capacity:
        need = math.ceil(n_students / max_capacity)
        raise HTTPException(422, {"message": f"{n_students} students do not fit in {k} sections of {max_capacity}",
                                  "violations": [f"At least {need} sections of {max_capacity} are needed "
                                                 f"(e.g. {math.ceil(need / n_groups)} sections per group)"]})
    base, extra = divmod(n_students, k)
    plan = []
    i = 0
    for g in range(1, n_groups + 1):
        for letter in section_letters(n_sections):
            plan.append((str(g), letter, base + (1 if i < extra else 0)))
            i += 1
    return plan


def promotion_sections(db: Session, level: str, program_id: int, year: str) -> list[m.StudentGroup]:
    return list(db.scalars(select(m.StudentGroup).where(
        m.StudentGroup.level == level, m.StudentGroup.program_id == program_id,
        m.StudentGroup.academic_year == year).order_by(m.StudentGroup.section, m.StudentGroup.code)))


def used_in_timetables(db: Session, section_ids: list[int]) -> set[int]:
    if not section_ids:
        return set()
    return set(db.scalars(select(m.ScheduledSessionGroup.group_id).where(
        m.ScheduledSessionGroup.group_id.in_(section_ids)).distinct()))


def distribution_preview(db: Session, level: str, program_id: int, year: str, n_groups: int, n_sections: int,
                         max_capacity: int, order: str = "alphabetical") -> dict:
    prog = db.get(m.Program, program_id)
    if not prog:
        raise HTTPException(404, "Program not found")
    if level not in (prog.levels or []):
        raise HTTPException(422, f"Program {prog.code} does not offer level {level}")
    existing = promotion_sections(db, level, program_id, year)
    students = list(db.scalars(select(m.Student).where(m.Student.group_id.in_([s.id for s in existing]))))
    if not students:
        raise HTTPException(422, {"message": "No registered student in this promotion",
                                  "violations": ["Import the student list first (Imports page)"]})
    key = (lambda s: (s.last_name.lower(), s.first_name.lower(), s.matricule)) if order == "alphabetical" \
        else (lambda s: s.matricule)
    students.sort(key=key)
    plan = plan_distribution(len(students), n_groups, n_sections, max_capacity)
    by_key = {(s.section, s.code): s for s in existing}
    rows, pos, moved = [], 0, 0
    for g, letter, size in plan:
        chunk = students[pos:pos + size]
        pos += size
        target = by_key.get((g, letter))
        moved += sum(1 for st in chunk if not target or st.group_id != target.id)
        rows.append({"group": g, "section": letter, "students": size, "capacity": max_capacity,
                     "exists": target is not None, "section_id": target.id if target else None,
                     "first": f"{chunk[0].last_name} {chunk[0].first_name}" if chunk else "",
                     "last": f"{chunk[-1].last_name} {chunk[-1].first_name}" if chunk else ""})
    keep = {(g, s) for g, s, _ in plan}
    removed = [s for s in existing if (s.section, s.code) not in keep]
    timetabled = used_in_timetables(db, [s.id for s in existing])
    warnings = []
    if timetabled:
        warnings.append("Existing timetables use these sections: regenerate the timetable after applying")
    return {"program": prog.code, "level": level, "academic_year": year, "total_students": len(students),
            "sections": rows, "moved_students": moved,
            "removed_sections": [f"G{s.section}-{s.code}" for s in removed], "warnings": warnings}


def distribution_apply(db: Session, level: str, program_id: int, year: str, n_groups: int, n_sections: int,
                       max_capacity: int, order: str = "alphabetical") -> dict:
    preview = distribution_preview(db, level, program_id, year, n_groups, n_sections, max_capacity, order)
    existing = promotion_sections(db, level, program_id, year)
    students = list(db.scalars(select(m.Student).where(m.Student.group_id.in_([s.id for s in existing]))))
    key = (lambda s: (s.last_name.lower(), s.first_name.lower(), s.matricule)) if order == "alphabetical" \
        else (lambda s: s.matricule)
    students.sort(key=key)
    template = existing[0]
    by_key = {(s.section, s.code): s for s in existing}
    pos = 0
    targets = []
    for row in preview["sections"]:
        sec = by_key.get((row["group"], row["section"]))
        if sec is None:
            sec = m.StudentGroup(department_id=template.department_id, program_id=program_id, level=level,
                                 semester=template.semester, section=row["group"], code=row["section"],
                                 size=0, academic_year=year)
            db.add(sec)
            db.flush()
        sec.capacity = max_capacity
        chunk = students[pos:pos + row["students"]]
        pos += row["students"]
        for st in chunk:
            st.group_id = sec.id
        sec.size = len(chunk)
        targets.append(sec.id)
    db.flush()
    for s in existing:
        if s.id not in targets:
            remaining = db.scalar(select(func.count()).select_from(m.Student).where(m.Student.group_id == s.id))
            if remaining == 0:
                db.delete(s)
    return preview


def move_students(db: Session, student_ids: list[int], target_id: int) -> dict:
    target = db.get(m.StudentGroup, target_id)
    if not target:
        raise HTTPException(404, "Target section not found")
    students = list(db.scalars(select(m.Student).where(m.Student.id.in_(student_ids))))
    if len(students) != len(set(student_ids)):
        raise HTTPException(404, "Some students were not found")
    sources = {db.get(m.StudentGroup, s.group_id) for s in students}
    for src in sources:
        if (src.level, src.program_id, src.academic_year) != (target.level, target.program_id, target.academic_year):
            raise HTTPException(422, "Students can only move between sections of the same promotion")
    incoming = sum(1 for s in students if s.group_id != target.id)
    enrolled = db.scalar(select(func.count()).select_from(m.Student).where(m.Student.group_id == target.id))
    if target.capacity and enrolled + incoming > target.capacity:
        raise HTTPException(409, {"message": "Section capacity exceeded",
                                  "violations": [f"G{target.section}-{target.code}: {enrolled} + {incoming} > "
                                                 f"capacity {target.capacity}"]})
    for s in students:
        s.group_id = target.id
    db.flush()
    sync_sizes(db, {target.id} | {s.id for s in sources})
    return {"moved": incoming, "target": target.id}


def sync_sizes(db: Session, section_ids: set[int]) -> None:
    """Keep the declared size equal to the enrolled list once students are registered."""
    counts = dict(db.execute(select(m.Student.group_id, func.count()).where(
        m.Student.group_id.in_(section_ids)).group_by(m.Student.group_id)).all())
    for sid in section_ids:
        sec = db.get(m.StudentGroup, sid)
        if sec is not None and (sid in counts or sec.size == 0):
            sec.size = counts.get(sid, 0)


def tree(db: Session, department_id: int, year: str | None = None) -> list[dict]:
    q = select(m.StudentGroup).where(m.StudentGroup.department_id == department_id)
    if year:
        q = q.where(m.StudentGroup.academic_year == year)
    counts = dict(db.execute(select(m.Student.group_id, func.count()).group_by(m.Student.group_id)).all())
    promos: dict[tuple, dict] = {}
    for s in db.scalars(q.order_by(m.StudentGroup.level, m.StudentGroup.program_id, m.StudentGroup.section,
                                   m.StudentGroup.code)):
        k = (s.academic_year, s.level, s.program_id)
        p = promos.setdefault(k, {"academic_year": s.academic_year, "level": s.level, "program_id": s.program_id,
                                  "program": s.program.code, "program_name": s.program.name, "semester": s.semester,
                                  "groups": defaultdict(list), "students": 0, "declared": 0})
        n = counts.get(s.id, 0)
        p["groups"][s.section].append({"id": s.id, "code": s.code, "size": s.size, "capacity": s.capacity,
                                       "enrolled": n, "label": f"G{s.section}-{s.code}"})
        p["students"] += n
        p["declared"] += s.size
    out = []
    for p in promos.values():
        p["groups"] = [{"group": g, "sections": secs, "students": sum(x["enrolled"] for x in secs)}
                       for g, secs in sorted(p["groups"].items())]
        out.append(p)
    return out
