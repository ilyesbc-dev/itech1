"""Professional document generation (PDF, XLSX, CSV, DOCX).

Builders produce a format-neutral ``Doc``; renderers turn it into files with the
institutional header (university, faculty, department, academic year,
semester, title) and footer (generation time, page numbers, integrity note).
Every exported file is hashed (SHA-256) and registered in the integrity manifest.
"""
from __future__ import annotations

from ..serializers import group_label

import csv
import io
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from ..optimizer.engine import settings as load_settings

DAY_NAMES = {"SAT": "Saturday", "SUN": "Sunday", "MON": "Monday", "TUE": "Tuesday", "WED": "Wednesday",
             "THU": "Thursday", "FRI": "Friday"}


@dataclass
class Section:
    heading: str
    columns: list[str]
    rows: list[list]
    grid: bool = False  # timetable grid (wide cells, landscape)
    widths: list[float] | None = None
    note: str = ""


@dataclass
class Doc:
    title: str
    subtitle: str = ""
    sections: list[Section] = field(default_factory=list)
    landscape: bool = False
    semester: str = ""


def safe_cell(v):
    """Neutralise spreadsheet formula injection in exported cells."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") and not v[1:2].isdigit():
        return "'" + v
    return v


def _period_label(period: str) -> str:
    return "Odd semesters (S1/S3/S5)" if period == "odd" else "Even semesters (S2/S4/S6)"


# ---------------------------------------------------------------- builders
def _load_tt(db: Session, tid: int | None) -> m.Timetable:
    q = select(m.Timetable).options(
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.groups).selectinload(m.StudentGroup.program),
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.module),
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.teacher),
        selectinload(m.Timetable.sessions).selectinload(m.ScheduledSession.room))
    if tid:
        tt = db.scalar(q.where(m.Timetable.id == tid))
    else:
        period = load_settings(db)["institution"].get("current_period", "odd")
        tt = db.scalar(q.where(m.Timetable.is_active.is_(True), m.Timetable.mode == "normal",
                               m.Timetable.period == period)) or db.scalar(q.order_by(m.Timetable.id.desc()))
    if not tt:
        raise HTTPException(404, "No timetable available")
    return tt


def _grid(tt: m.Timetable, sessions, cell) -> Section:
    cols = ["Time"] + [DAY_NAMES[d] for d in tt.days]
    rows = []
    for i, sl in enumerate(tt.slots):
        row = [f"{sl['start']}\n{sl['end']}"]
        for d in tt.days:
            items = [cell(s) for s in sessions if s.day == d and s.slot == i]
            row.append("\n\n".join(items))
        rows.append(row)
    return Section("", cols, rows, grid=True)


def timetable_doc(db: Session, kind: str, entity_id: int | None, tid: int | None) -> Doc:
    tt = _load_tt(db, tid)
    mode = " – Ramadan schedule" if tt.mode == "ramadan" else ""
    sem = _period_label(tt.period)

    def glabel(s):
        return ", ".join(group_label(g) for g in s.groups)

    docs: list[Section] = []
    if kind == "group":
        groups = [db.get(m.StudentGroup, entity_id)] if entity_id else db.scalars(
            select(m.StudentGroup).order_by(m.StudentGroup.level, m.StudentGroup.program_id, m.StudentGroup.code)).all()
        for g in groups:
            if not g:
                raise HTTPException(404, "Group not found")
            ss = [s for s in tt.sessions if any(x.id == g.id for x in s.groups)]
            sec = _grid(tt, ss, lambda s: f"{s.module.code} ({s.session_type})\n{s.teacher.last_name}\n"
                                          f"{s.room.code if s.room else 'Online'}")
            sec.heading = f"{group_label(g)} · {g.size} students"
            docs.append(sec)
        title = "Group Timetable" if entity_id else "Group Timetables"
    elif kind == "teacher":
        teachers = [db.get(m.Teacher, entity_id)] if entity_id else db.scalars(
            select(m.Teacher).order_by(m.Teacher.last_name)).all()
        for t in teachers:
            if not t:
                raise HTTPException(404, "Teacher not found")
            ss = [s for s in tt.sessions if s.teacher_id == t.id]
            if not ss and not entity_id:
                continue
            sec = _grid(tt, ss, lambda s: f"{s.module.code} ({s.session_type})\n{glabel(s)}\n"
                                          f"{s.room.code if s.room else 'Online'}")
            sec.heading = f"{t.grade} {t.full_name} · {len(ss)} sessions/week"
            docs.append(sec)
        title = "Teacher Timetable" if entity_id else "Teacher Timetables"
    elif kind == "room":
        rooms = [db.get(m.Room, entity_id)] if entity_id else db.scalars(
            select(m.Room).where(m.Room.type.in_(m.TEACHING_ROOM_TYPES)).order_by(m.Room.code)).all()
        for r in rooms:
            if not r:
                raise HTTPException(404, "Room not found")
            ss = [s for s in tt.sessions if s.room_id == r.id]
            if not ss and not entity_id:
                continue
            sec = _grid(tt, ss, lambda s: f"{s.module.code} ({s.session_type})\n{glabel(s)}\n{s.teacher.last_name}")
            sec.heading = f"Room {r.code} – {r.name} · {r.capacity} seats · {len(ss)} sessions/week"
            docs.append(sec)
        title = "Room Schedule" if entity_id else "Room Schedules"
    elif kind == "all":
        rows = []
        order = {d: i for i, d in enumerate(tt.days)}
        for s in sorted(tt.sessions, key=lambda s: (order.get(s.day, 9), s.slot, s.module.level)):
            sl = tt.slots[s.slot]
            rows.append([DAY_NAMES[s.day], f"{sl['start']}-{sl['end']}", s.module.level, s.module.code, s.module.name,
                         s.session_type, glabel(s), s.teacher.full_name, s.room.code if s.room else "Online"])
        docs.append(Section("All scheduled sessions", ["Day", "Time", "Level", "Code", "Module", "Type", "Groups",
                                                       "Teacher", "Room"], rows))
        title = "Department Timetable"
    else:
        raise HTTPException(422, "kind must be group, teacher, room or all")
    return Doc(title=title + mode, subtitle=f"{tt.name}", sections=docs, landscape=True, semester=sem)


def module_list_doc(db: Session) -> Doc:
    rows = []
    for mod in db.scalars(select(m.Module).options(selectinload(m.Module.program),
                                                    selectinload(m.Module.qualifications).selectinload(m.TeacherQualification.teacher))
                          .order_by(m.Module.level, m.Module.semester, m.Module.code)):
        rows.append([mod.level, mod.semester, mod.code, mod.name, mod.program.code if mod.program else "Common",
                     mod.n_course, mod.n_td, mod.n_tp, mod.n_online,
                     ", ".join(q.teacher.last_name for q in mod.qualifications)])
    return Doc("Module List", "Weekly session requirements and qualified teachers",
               [Section("Modules", ["Level", "Sem.", "Code", "Module", "Program", "C", "TD", "TP", "Online",
                                    "Qualified teachers"], rows)], landscape=True)


def student_list_doc(db: Session, group_id: int) -> Doc:
    g = db.get(m.StudentGroup, group_id)
    if not g:
        raise HTTPException(404, "Group not found")
    rows = [[i + 1, s.matricule, s.last_name, s.first_name] for i, s in
            enumerate(sorted(g.students, key=lambda s: (s.last_name, s.first_name)))]
    return Doc("Student List", f"{g.level} {g.program.name} – Group {g.code}",
               [Section(f"{len(rows)} students", ["#", "Student ID", "Last name", "First name"], rows)],
               semester=g.semester)


def _plan(db: Session, pid: int) -> m.ExamPlan:
    from ..routers.operations import _plan_q
    plan = db.scalar(_plan_q().where(m.ExamPlan.id == pid))
    if not plan:
        raise HTTPException(404, "Exam plan not found")
    return plan


def exam_schedule_doc(db: Session, pid: int) -> Doc:
    plan = _plan(db, pid)
    rows = []
    for e in sorted(plan.exams, key=lambda e: (e.date, e.start)):
        rooms = defaultdict(int)
        for a in e.allocations:
            rooms[a.room.code] += a.n_students
        groups = sorted({group_label(a.group) for a in e.allocations})
        rows.append([e.date.strftime("%a %d/%m/%Y"), f"{e.start}-{e.end}", e.module.level, e.module.code, e.module.name,
                     ", ".join(groups), sum(rooms.values()), ", ".join(f"{k} ({v})" for k, v in rooms.items())])
    return Doc("Examination Schedule", plan.name,
               [Section("Examinations", ["Date", "Time", "Level", "Code", "Module", "Groups", "Students", "Rooms (seats)"],
                        rows)], landscape=True, semester=_period_label(plan.period))


def invigilator_doc(db: Session, pid: int) -> Doc:
    plan = _plan(db, pid)
    by_t = defaultdict(list)
    for e in plan.exams:
        for i in e.invigilations:
            by_t[i.teacher.full_name].append([e.date.strftime("%a %d/%m/%Y"), f"{e.start}-{e.end}", e.module.code,
                                              i.room.code, i.role])
    sections = [Section(f"{name} – {len(v)} duties", ["Date", "Time", "Exam", "Room", "Role"], sorted(v))
                for name, v in sorted(by_t.items())]
    summary = Section("Summary", ["Invigilator", "Duties"], [[k, len(v)] for k, v in sorted(by_t.items(), key=lambda kv: -len(kv[1]))])
    return Doc("Invigilator Schedule", plan.name, [summary] + sections, semester=_period_label(plan.period))


def room_allocation_doc(db: Session, pid: int) -> Doc:
    plan = _plan(db, pid)
    rows = []
    for e in sorted(plan.exams, key=lambda e: (e.date, e.start)):
        inv = defaultdict(list)
        for i in e.invigilations:
            inv[i.room_id].append(i.teacher.last_name)
        for a in sorted(e.allocations, key=lambda a: a.room.code):
            rows.append([e.date.strftime("%d/%m/%Y"), e.start, e.module.code, a.room.code, a.room.capacity,
                         group_label(a.group), a.n_students, ", ".join(inv[a.room_id])])
    return Doc("Examination Room Allocation", plan.name,
               [Section("Allocations", ["Date", "Start", "Exam", "Room", "Capacity", "Group", "Students", "Invigilators"],
                        rows)], landscape=True, semester=_period_label(plan.period))


def attendance_doc(db: Session, pid: int, exam_id: int | None = None) -> Doc:
    plan = _plan(db, pid)
    sections = []
    students = {s.id: s for s in db.scalars(select(m.Student))}
    for e in sorted(plan.exams, key=lambda e: (e.date, e.start)):
        if exam_id and e.id != exam_id:
            continue
        by_room = defaultdict(list)
        for a in e.allocations:
            for sid in a.student_ids:
                st = students.get(sid)
                if st:
                    by_room[a.room].append((a.group, st))
        for room, items in sorted(by_room.items(), key=lambda kv: kv[0].code):
            inv = ", ".join(i.teacher.full_name for i in e.invigilations if i.room_id == room.id)
            rows = [[n + 1, st.matricule, st.last_name, st.first_name, f"{g.level}-{g.code}", "", ""]
                    for n, (g, st) in enumerate(items)]
            sections.append(Section(f"{e.module.code} – {e.module.name} · {e.date.strftime('%A %d/%m/%Y')} "
                                    f"{e.start}-{e.end} · Room {room.code}",
                                    ["#", "Student ID", "Last name", "First name", "Group", "Signature", "Copy returned"],
                                    rows, widths=[0.6, 2.4, 3.2, 3.0, 1.6, 3.6, 2.2],
                                    note=f"Invigilators: {inv}    Present: ____    Absent: ____    "
                                         f"Invigilator signatures: ____________________"))
    if not sections:
        raise HTTPException(404, "No exam found")
    return Doc("Examination Attendance Sheet", plan.name, sections, semester=_period_label(plan.period))


def optimisation_report_doc(db: Session, tid: int | None) -> Doc:
    tt = _load_tt(db, tid)
    s = tt.stats or {}
    sv = s.get("solver", {})
    base = s.get("baseline", {})
    ev = s.get("evaluation") or {}
    kpis = [["Status", s.get("status")], ["Proven optimal", "yes" if s.get("proven_optimal") else "no (time limit)"],
            ["Required sessions", s.get("required_sessions")], ["Scheduled sessions", s.get("scheduled_sessions")],
            ["Unscheduled sessions", s.get("unscheduled_sessions")],
            ["Hard-constraint conflicts", (s.get("validation") or {}).get("conflicts")],
            ["Weighted soft objective", ev.get("weighted_objective")], ["Best bound", s.get("best_bound")],
            ["Optimality gap (%)", s.get("gap_pct")], ["CP-SAT wall time (s)", sv.get("wall_time_s")],
            ["Total pipeline time (s)", s.get("total_time_s")], ["Decision variables", sv.get("decision_variables")],
            ["Model variables / constraints", f"{sv.get('variables')} / {sv.get('constraints')}"],
            ["Search conflicts / branches", f"{sv.get('conflicts')} / {sv.get('branches')}"],
            ["Workers", sv.get("workers")], ["Peak process memory (MB)", sv.get("peak_rss_mb")]]
    checks = [[c["code"], c["name"], "PASS" if c["passed"] else "FAIL", c["violations"]]
              for c in (s.get("validation") or {}).get("checks", [])]
    bt = (base.get("evaluation") or {}).get("terms", {})
    terms = [[k, (ev.get("terms") or {}).get(k, 0), bt.get(k, 0), (tt.weights or {}).get(k, 0)]
             for k in sorted(set(bt) | set(ev.get("terms") or {}))]
    comp = [["Scheduled sessions", s.get("scheduled_sessions"), base.get("scheduled")],
            ["Weighted objective", ev.get("weighted_objective"), (base.get("evaluation") or {}).get("weighted_objective")],
            ["Hard constraints satisfied", (s.get("validation") or {}).get("hard_constraints_ok"), base.get("hard_constraints_ok")],
            ["Time (s)", sv.get("wall_time_s"), base.get("time_s")]]
    secs = [Section("Key performance indicators", ["Indicator", "Value"], kpis),
            Section("Hard-constraint validation (independent verifier)", ["Code", "Constraint", "Result", "Violations"], checks),
            Section("Optimised vs. greedy baseline", ["Metric", "CP-SAT", "Baseline"], comp),
            Section("Soft-constraint breakdown", ["Term", "CP-SAT", "Baseline", "Weight"], terms)]
    if s.get("unscheduled"):
        secs.append(Section("Unscheduled sessions and explanations", ["Unit", "Type", "Reason"],
                            [[u["unit_key"], u["type"], u["reason"]] for u in s["unscheduled"]]))
    if s.get("issues"):
        secs.append(Section("Feasibility analysis", ["Code", "Severity", "Entity", "Message", "Suggestion"],
                            [[i["code"], i["severity"], i["entity"], i["message"], i.get("suggestion", "")] for i in s["issues"]]))
    return Doc("Optimisation Report", tt.name, secs, semester=_period_label(tt.period))


# ---------------------------------------------------------------- localisation (FR default, EN; AR documents use FR)
FR = {
    "Group Timetable": "Emploi du temps de la section", "Group Timetables": "Emplois du temps des sections",
    "Teacher Timetable": "Emploi du temps de l'enseignant", "Teacher Timetables": "Emplois du temps des enseignants",
    "Room Schedule": "Planning de la salle", "Room Schedules": "Plannings des salles", "Department Timetable": "Emploi du temps du département",
    " – Ramadan schedule": " – horaires du Ramadan", "All scheduled sessions": "Toutes les séances planifiées", "Module List": "Liste des modules",
    "Weekly session requirements and qualified teachers": "Volumes hebdomadaires et enseignants qualifiés", "Modules": "Modules",
    "Student List": "Liste des étudiants", "Examination Schedule": "Calendrier des examens", "Examinations": "Examens",
    "Invigilator Schedule": "Planning des surveillances", "Summary": "Récapitulatif", "Examination Room Allocation": "Répartition des salles d'examen",
    "Allocations": "Répartition", "Examination Attendance Sheet": "Liste d'émargement", "Optimisation Report": "Rapport d'optimisation",
    "Key performance indicators": "Indicateurs clés", "Hard-constraint validation (independent verifier)": "Validation des contraintes dures (vérificateur indépendant)",
    "Optimised vs. greedy baseline": "Optimisé vs méthode simple", "Soft-constraint breakdown": "Détail des contraintes souples",
    "Unscheduled sessions and explanations": "Séances non planifiées et explications", "Feasibility analysis": "Analyse de faisabilité",
    "Time": "Horaire", "Day": "Jour", "Level": "Niveau", "Code": "Code", "Module": "Module", "Type": "Type", "Groups": "Sections",
    "Teacher": "Enseignant", "Room": "Salle", "Sem.": "Sem.", "Program": "Spécialité", "C": "C", "Online": "En ligne",
    "Qualified teachers": "Enseignants qualifiés", "Student ID": "Matricule", "Last name": "Nom", "First name": "Prénom", "Date": "Date",
    "Students": "Étudiants", "Rooms (seats)": "Salles (places)", "Exam": "Examen", "Role": "Rôle", "Invigilator": "Surveillant", "Duties": "Surveillances",
    "Start": "Début", "Capacity": "Capacité", "Group": "Section", "Invigilators": "Surveillants", "Signature": "Émargement",
    "Copy returned": "Copie rendue", "Indicator": "Indicateur", "Value": "Valeur", "Constraint": "Contrainte", "Result": "Résultat",
    "Violations": "Violations", "Metric": "Indicateur", "Baseline": "Méthode simple", "Term": "Terme", "Weight": "Poids", "Unit": "Unité",
    "Reason": "Motif", "Severity": "Gravité", "Entity": "Entité", "Message": "Message", "Suggestion": "Suggestion", "Status": "Statut",
    "Proven optimal": "Optimalité prouvée", "Required sessions": "Séances requises", "Scheduled sessions": "Séances planifiées",
    "Unscheduled sessions": "Séances non planifiées", "Hard-constraint conflicts": "Conflits (contraintes dures)",
    "Weighted soft objective": "Objectif souple pondéré", "Best bound": "Meilleure borne", "Optimality gap (%)": "Écart d'optimalité (%)",
    "CP-SAT wall time (s)": "Temps CP-SAT (s)", "Total pipeline time (s)": "Temps total (s)", "Decision variables": "Variables de décision",
    "Model variables / constraints": "Variables / contraintes du modèle", "Search conflicts / branches": "Conflits / branches de recherche",
    "Workers": "Cœurs", "Peak process memory (MB)": "Mémoire maximale (Mo)", "Weighted objective": "Objectif pondéré",
    "Hard constraints satisfied": "Contraintes dures respectées", "Time (s)": "Temps (s)", "Common": "Tronc commun", "yes": "oui",
    "no (time limit)": "non (limite de temps)", "True": "oui", "False": "non", "PASS": "OK", "FAIL": "ÉCHEC", "chief": "responsable",
    "invigilator": "surveillant", "Monday": "Lundi", "Tuesday": "Mardi", "Wednesday": "Mercredi", "Thursday": "Jeudi", "Friday": "Vendredi",
    "Saturday": "Samedi", "Sunday": "Dimanche", "No data": "Aucune donnée", "Empty": "Vide", "CP-SAT": "CP-SAT",
}
FR_PATTERNS = [
    (r"^Room (\S+) – (.*) · (\d+) seats · (\d+) sessions/week$", r"Salle \1 – \2 · \3 places · \4 séances/semaine"),
    (r" · (\d+) students$", r" · \1 étudiants"), (r" · (\d+) sessions/week$", r" · \1 séances/semaine"),
    (r"^(.*) – (\d+) duties$", r"\1 – \2 surveillances"), (r"^(\d+) students$", r"\1 étudiants"),
    (r"^Invigilators: (.*)Present: ____    Absent: ____    Invigilator signatures: ____________________$",
     r"Surveillants : \1Présents : ____    Absents : ____    Signatures des surveillants : ____________________"),
    (r" · Room (\S+)$", r" · Salle \1"), (r"^Odd semesters \(S1/S3/S5\)$", "Semestres impairs (S1/S3/S5)"),
    (r"^Even semesters \(S2/S4/S6\)$", "Semestres pairs (S2/S4/S6)"), (r"^Mon |^Tue |^Wed |^Thu |^Sat |^Sun ", None),
]
UI = {"fr": {"generated": "Généré par Slotify le {d} · empreinte SHA-256 enregistrée dans le manifeste d'intégrité local",
             "year": "Année universitaire {y}", "page": "Page {n}", "footer_x": "Généré par Slotify", "pageof": "Page &P sur &N"},
      "en": {"generated": "Generated by Slotify on {d} · SHA-256 registered in the local integrity manifest",
             "year": "Academic year {y}", "page": "Page {n}", "footer_x": "Generated by Slotify", "pageof": "Page &P of &N"}}
WEEKDAY_FR = {"Mon": "Lun", "Tue": "Mar", "Wed": "Mer", "Thu": "Jeu", "Fri": "Ven", "Sat": "Sam", "Sun": "Dim"}


def doc_lang(lang: str | None) -> str:
    return "en" if lang == "en" else "fr"  # Arabic documents are produced in French (see README limitations)


def _tr(v, lang: str):
    import re as _re
    if lang != "fr" or not isinstance(v, str):
        return v
    if v in FR:
        return FR[v]
    out = v
    for pat, rep in FR_PATTERNS:
        if rep is not None:
            out = _re.sub(pat, rep, out)
    out = _re.sub(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b", lambda m: WEEKDAY_FR[m.group(1)], out)
    for en_day, fr_day in (("Monday", "Lundi"), ("Tuesday", "Mardi"), ("Wednesday", "Mercredi"), ("Thursday", "Jeudi"),
                           ("Saturday", "Samedi"), ("Sunday", "Dimanche")):
        out = out.replace(f"· {en_day} ", f"· {fr_day} ")
    return out


def localize(doc: Doc, lang: str) -> Doc:
    if lang != "fr":
        return doc
    doc.title = _tr(doc.title, lang)
    for k, v in FR.items():
        if doc.title.endswith(k) and k.startswith(" – "):
            doc.title = doc.title.replace(k, v)
    doc.subtitle = _tr(doc.subtitle, lang)
    doc.semester = _tr(doc.semester, lang)
    for sec in doc.sections:
        sec.heading = _tr(sec.heading, lang)
        sec.note = _tr(sec.note, lang)
        sec.columns = [_tr(c, lang) for c in sec.columns]
        sec.rows = [[_tr(v, lang) for v in r] for r in sec.rows]
    return doc


# ---------------------------------------------------------------- renderers
def header_info(db: Session, lang: str = "fr") -> dict:
    info = dict(load_settings(db)["institution"])
    info["_ui"] = UI[doc_lang(lang)]
    return info


def render_pdf(doc: Doc, info: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    size = landscape(A4) if doc.landscape else A4
    buf = io.BytesIO()
    navy = colors.HexColor("#1e2a5a")
    teal = colors.HexColor("#0f766e")
    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["BodyText"], fontSize=7.5 if doc.landscape else 8, leading=9.5)
    head = ParagraphStyle("head", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    h2 = ParagraphStyle("h2", parent=styles["Heading3"], textColor=navy, spaceBefore=6, spaceAfter=4)
    generated = datetime.now().strftime("%d/%m/%Y %H:%M")

    def on_page(c, d):
        w, h = size
        c.saveState()
        c.setFillColor(navy)
        c.rect(0, h - 2.3 * cm, w, 2.3 * cm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(1.2 * cm, h - 0.9 * cm, info.get("university", ""))
        c.setFont("Helvetica", 8.5)
        c.drawString(1.2 * cm, h - 1.4 * cm, f"{info.get('faculty', '')} · {info.get('department', '')}")
        c.drawString(1.2 * cm, h - 1.85 * cm, info["_ui"]["year"].format(y=info.get('academic_year', ''))
                                              + (f" · {doc.semester}" if doc.semester else ""))
        c.setFont("Helvetica-Bold", 12)
        c.drawRightString(w - 1.2 * cm, h - 1.0 * cm, doc.title)
        c.setFont("Helvetica", 8.5)
        c.drawRightString(w - 1.2 * cm, h - 1.5 * cm, doc.subtitle[:90])
        c.setFillColor(teal)
        c.rect(0, h - 2.4 * cm, w, 0.1 * cm, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#64748b"))
        c.setFont("Helvetica", 7.5)
        c.drawString(1.2 * cm, 0.8 * cm, info["_ui"]["generated"].format(d=generated))
        c.drawRightString(w - 1.2 * cm, 0.8 * cm, info["_ui"]["page"].format(n=d.page))
        c.restoreState()

    story = []
    avail_w = size[0] - 2.4 * cm
    for i, sec in enumerate(doc.sections):
        if sec.grid and i > 0:
            story.append(PageBreak())
        if sec.heading:
            story.append(Paragraph(escape(sec.heading), h2))
        if sec.note:
            story.append(Paragraph(escape(sec.note), cell))
            story.append(Spacer(1, 4))
        data = [[Paragraph(escape(str(c)), head) for c in sec.columns]]
        for r in sec.rows:
            data.append([Paragraph(escape(str(v if v is not None else "")).replace("\n", "<br/>"), cell) for v in r])
        if sec.grid:
            first = 2.0 * cm
            widths = [first] + [(avail_w - first) / (len(sec.columns) - 1)] * (len(sec.columns) - 1)
        elif sec.widths:
            tot = sum(sec.widths)
            widths = [avail_w * w / tot for w in sec.widths]
        else:
            widths = None
        t = Table(data, colWidths=widths, repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), navy), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                 ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                 ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        if sec.grid:
            style.append(("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#e0e7ff")))
        t.setStyle(TableStyle(style))
        story.append(t)
        story.append(Spacer(1, 10))
    pdf = SimpleDocTemplate(buf, pagesize=size, topMargin=2.9 * cm, bottomMargin=1.5 * cm, leftMargin=1.2 * cm,
                            rightMargin=1.2 * cm, title=doc.title, author="Slotify")
    pdf.build(story or [Paragraph("No data", cell)], onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()


def render_xlsx(doc: Doc, info: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    thin = Side(style="thin", color="CBD5E1")
    used = set()
    for i, sec in enumerate(doc.sections or [Section("Empty", ["-"], [])]):
        name = (sec.heading or doc.title)[:28].replace("/", "-").replace(":", " ").replace("?", "")
        name = "".join(c for c in name if c not in "[]*\\") or f"Sheet{i + 1}"
        base, n = name, 2
        while name in used:
            name = f"{base[:25]}-{n}"
            n += 1
        used.add(name)
        ws = wb.create_sheet(name)
        ws["A1"] = safe_cell(info.get("university", ""))
        ws["A1"].font = Font(bold=True, size=13, color="1E2A5A")
        ws["A2"] = safe_cell(f"{info.get('faculty', '')} · {info.get('department', '')}")
        ws["A3"] = safe_cell(info["_ui"]["year"].format(y=info.get('academic_year', '')) + (f" · {doc.semester}" if doc.semester else ""))
        ws["A4"] = safe_cell(f"{doc.title} – {doc.subtitle}")
        ws["A4"].font = Font(bold=True, size=12, color="0F766E")
        if sec.heading:
            ws["A5"] = safe_cell(sec.heading)
            ws["A5"].font = Font(bold=True)
        if sec.note:
            ws["A6"] = safe_cell(sec.note)
        r0 = 7
        for j, c in enumerate(sec.columns, start=1):
            cell = ws.cell(row=r0, column=j, value=safe_cell(c))
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1E2A5A")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for ri, row in enumerate(sec.rows, start=r0 + 1):
            for j, v in enumerate(row, start=1):
                cell = ws.cell(row=ri, column=j, value=safe_cell(v))
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
                if ri % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F1F5F9")
            if sec.grid:
                ws.row_dimensions[ri].height = 80
        for j, c in enumerate(sec.columns, start=1):
            longest = max([len(str(c))] + [max((len(x) for x in str(r[j - 1]).split("\n")), default=0)
                                           for r in sec.rows if j - 1 < len(r)])
            ws.column_dimensions[get_column_letter(j)].width = min(45, max(8, longest + 2))
        ws.freeze_panes = ws.cell(row=r0 + 1, column=1)
        ws.oddFooter.left.text = info["_ui"]["footer_x"]
        ws.oddFooter.right.text = info["_ui"]["pageof"]
        ws.page_setup.orientation = "landscape" if doc.landscape else "portrait"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_csv(doc: Doc, info: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
    w.writerow([safe_cell(info.get("university", "")), safe_cell(info.get("department", "")),
                safe_cell(info.get("academic_year", "")), safe_cell(doc.title)])
    for sec in doc.sections:
        w.writerow([])
        if sec.heading:
            w.writerow([safe_cell(sec.heading)])
        w.writerow([safe_cell(c) for c in sec.columns])
        for r in sec.rows:
            w.writerow([safe_cell(str(v).replace("\n", " | ") if v is not None else "") for v in r])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def render_docx(doc: Doc, info: dict) -> bytes:
    import docx
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    d = docx.Document()
    section = d.sections[0]
    if doc.landscape:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
    hp = section.header.paragraphs[0]
    hp.text = f"{info.get('university', '')} · {info.get('faculty', '')} · {info.get('department', '')}"
    fp = section.footer.paragraphs[0]
    fp.text = info["_ui"]["generated"].format(d=f"{datetime.now():%d/%m/%Y %H:%M}") + " · " + info["_ui"]["year"].format(y=info.get('academic_year', ''))
    t = d.add_heading(doc.title, level=1)
    t.runs[0].font.color.rgb = RGBColor(0x1E, 0x2A, 0x5A)
    p = d.add_paragraph(f"{doc.subtitle}" + (f" · {doc.semester}" if doc.semester else ""))
    p.runs[0].font.size = Pt(10)
    for sec in doc.sections:
        if sec.heading:
            d.add_heading(sec.heading, level=2)
        if sec.note:
            d.add_paragraph(sec.note)
        table = d.add_table(rows=1, cols=len(sec.columns))
        table.style = "Table Grid"
        for j, c in enumerate(sec.columns):
            cell = table.rows[0].cells[j]
            cell.text = str(c)
            shd = OxmlElement("w:shd")
            shd.set(qn("w:fill"), "1E2A5A")
            cell._tc.get_or_add_tcPr().append(shd)
            for r in cell.paragraphs[0].runs:
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                r.font.bold = True
                r.font.size = Pt(9)
        for row in sec.rows:
            cells = table.add_row().cells
            for j, v in enumerate(row):
                cells[j].text = str(v if v is not None else "")
                for par in cells[j].paragraphs:
                    for r in par.runs:
                        r.font.size = Pt(8)
        d.add_paragraph()
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


RENDERERS = {"pdf": (render_pdf, "application/pdf"),
             "xlsx": (render_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
             "csv": (render_csv, "text/csv; charset=utf-8"),
             "docx": (render_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
