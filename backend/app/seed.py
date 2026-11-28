"""Synthetic, anonymised demonstration dataset for a Computer Science department.

All names, e-mails and phone numbers are generated; the e-mail domain uses the
reserved ``.example`` TLD. Teacher numbers per specialty are derived from the
actual teaching demand so the instance is realistic and feasible but tight.
"""
from __future__ import annotations

import math
import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .services.auth import hash_password
from .services.settings_defaults import DEFAULTS

FIRST = ["Amine", "Yacine", "Sara", "Nadia", "Karim", "Lina", "Rania", "Mehdi", "Sofiane", "Imane", "Walid",
         "Meriem", "Riad", "Asma", "Hichem", "Samira", "Nassim", "Dounia", "Farid", "Khadidja", "Anis", "Selma",
         "Bilal", "Chahinez", "Ilyes", "Yasmine", "Omar", "Hanane", "Adel", "Feriel", "Zakaria", "Nesrine",
         "Rafik", "Amel", "Islam", "Malak", "Salim", "Wafa", "Ayoub", "Kenza"]
LAST = ["Benali", "Haddad", "Mansouri", "Bouzid", "Cherif", "Kaci", "Belkacem", "Saadi", "Amrani", "Ziani",
        "Brahimi", "Hamidi", "Boudiaf", "Meziane", "Rahmani", "Taleb", "Ouali", "Djebbar", "Lounis", "Ferhat",
        "Benyahia", "Slimani", "Guerroudj", "Zerrouki", "Belaid", "Mokrani", "Aissaoui", "Hadj", "Khelifi",
        "Bensalem", "Laribi", "Chikhi", "Boukhari", "Nemmar", "Toumi", "Yahiaoui"]

PROGRAMS = [
    ("MI", "Mathématiques et Informatique (tronc commun)", "LICENCE", ["L1"]),
    ("INF", "Informatique", "LICENCE", ["L2"]),
    ("ISIL", "Ingénierie des Systèmes d'Information et du Logiciel", "LICENCE", ["L3"]),
    ("SI", "Systèmes Informatiques", "LICENCE", ["L3"]),
    ("IA", "Intelligence Artificielle", "MASTER", ["M1", "M2"]),
    ("RSD", "Réseaux et Systèmes Distribués", "MASTER", ["M1", "M2"]),
    ("CYB", "Cybersécurité", "MASTER", ["M1", "M2"]),
]

GROUPS = {  # (program, level): one list per group (lecture cohort) of section sizes (TD/TP units A, B, ...)
    ("MI", "L1"): [[34, 33], [35, 32]],
    ("INF", "L2"): [[36, 35, 34]],
    ("ISIL", "L3"): [[30, 29]],
    ("SI", "L3"): [[28, 30]],
    ("IA", "M1"): [[26]], ("RSD", "M1"): [[24]], ("CYB", "M1"): [[22]],
    ("IA", "M2"): [[22]], ("RSD", "M2"): [[20]], ("CYB", "M2"): [[21]],
}

# (program or None for common, level, semester, code, name, C, TD, TP, ONLINE, tag, tp_room)
MODULES = [
    ("MI", "L1", "S1", "ANA1", "Analyse 1", 2, 1, 0, 0, "MATH", None),
    ("MI", "L1", "S1", "ALG1", "Algèbre 1", 1, 1, 0, 0, "MATH", None),
    ("MI", "L1", "S1", "ASD1", "Algorithmique et structures de données 1", 2, 1, 1, 0, "ALGO", None),
    ("MI", "L1", "S1", "SM1", "Structure machine 1", 1, 1, 0, 0, "ARCH", None),
    ("MI", "L1", "S1", "TS1", "Terminologie scientifique", 0, 0, 0, 1, "LANG", None),
    ("MI", "L1", "S1", "LE1", "Langue étrangère 1", 0, 1, 0, 0, "LANG", None),
    ("MI", "L1", "S1", "BUR", "Bureautique et Web", 0, 0, 1, 0, "SE", None),
    ("MI", "L1", "S2", "ANA2", "Analyse 2", 2, 1, 0, 0, "MATH", None),
    ("MI", "L1", "S2", "ALG2", "Algèbre 2", 1, 1, 0, 0, "MATH", None),
    ("MI", "L1", "S2", "ASD2", "Algorithmique et structures de données 2", 2, 1, 1, 0, "ALGO", None),
    ("MI", "L1", "S2", "SM2", "Structure machine 2", 1, 1, 0, 0, "ARCH", None),
    ("MI", "L1", "S2", "PS", "Probabilités et statistique", 1, 1, 0, 0, "MATH", None),
    ("MI", "L1", "S2", "TIC", "Technologies de l'information", 0, 0, 0, 1, "SE", None),
    ("MI", "L1", "S2", "OP", "Outils de programmation", 0, 0, 1, 0, "ALGO", None),
    ("INF", "L2", "S3", "ARCH", "Architecture des ordinateurs", 1, 1, 1, 0, "ARCH", "LAB"),
    ("INF", "L2", "S3", "ASD3", "Algorithmique et structures de données 3", 1, 1, 1, 0, "ALGO", None),
    ("INF", "L2", "S3", "SI3", "Systèmes d'information", 1, 1, 0, 0, "BD", None),
    ("INF", "L2", "S3", "TL", "Théorie des langages", 1, 1, 0, 0, "ALGO", None),
    ("INF", "L2", "S3", "MN", "Méthodes numériques", 1, 1, 0, 0, "MATH", None),
    ("INF", "L2", "S3", "LM", "Logique mathématique", 1, 1, 0, 0, "MATH", None),
    ("INF", "L2", "S3", "ANG3", "Anglais 3", 0, 0, 0, 1, "LANG", None),
    ("INF", "L2", "S4", "SE1", "Systèmes d'exploitation 1", 1, 1, 1, 0, "SE", None),
    ("INF", "L2", "S4", "BD", "Bases de données", 1, 1, 1, 0, "BD", None),
    ("INF", "L2", "S4", "RES1", "Réseaux 1", 1, 1, 1, 0, "NET", "LAB"),
    ("INF", "L2", "S4", "POO", "Programmation orientée objet", 1, 1, 1, 0, "GL", None),
    ("INF", "L2", "S4", "DW", "Développement web", 1, 0, 1, 0, "GL", None),
    ("INF", "L2", "S4", "TG", "Théorie des graphes", 1, 1, 0, 0, "ALGO", None),
    (None, "L3", "S5", "SE2", "Systèmes d'exploitation 2", 1, 1, 1, 0, "SE", None),
    (None, "L3", "S5", "COMP", "Compilation", 1, 1, 1, 0, "ALGO", None),
    ("ISIL", "L3", "S5", "GL", "Génie logiciel", 1, 1, 0, 0, "GL", None),
    ("ISIL", "L3", "S5", "IHM", "Interface homme-machine", 1, 1, 1, 0, "GL", None),
    ("ISIL", "L3", "S5", "PL", "Programmation linéaire", 1, 1, 0, 0, "MATH", None),
    ("SI", "L3", "S5", "RES2", "Réseaux 2", 1, 1, 1, 0, "NET", "LAB"),
    ("SI", "L3", "S5", "ARCH2", "Architectures avancées", 1, 1, 0, 0, "ARCH", None),
    ("SI", "L3", "S5", "PROBS", "Processus stochastiques", 1, 1, 0, 0, "MATH", None),
    (None, "L3", "S5", "ANGS", "Anglais scientifique", 0, 0, 0, 1, "LANG", None),
    (None, "L3", "S6", "PFE", "Projet de fin d'études (encadrement)", 0, 1, 0, 0, "GL", None),
    (None, "L3", "S6", "SEC", "Sécurité informatique", 1, 1, 1, 0, "SEC", None),
    ("ISIL", "L3", "S6", "APPM", "Applications mobiles", 1, 0, 1, 0, "GL", None),
    ("ISIL", "L3", "S6", "DSS", "Données semi-structurées", 1, 1, 1, 0, "BD", None),
    ("SI", "L3", "S6", "SYSR", "Systèmes répartis", 1, 1, 1, 0, "NET", None),
    ("SI", "L3", "S6", "IOT", "Internet des objets", 1, 0, 1, 0, "NET", "LAB"),
    ("IA", "M1", "S1", "ML", "Apprentissage automatique", 1, 1, 1, 0, "IA", None),
    ("IA", "M1", "S1", "ROP", "Recherche opérationnelle", 1, 1, 0, 0, "MATH", None),
    ("IA", "M1", "S1", "LOGF", "Logique floue", 1, 1, 0, 0, "IA", None),
    ("IA", "M1", "S1", "PYDS", "Programmation pour la data science", 0, 0, 1, 0, "IA", None),
    ("IA", "M1", "S1", "MRS", "Méthodologie de recherche", 0, 0, 0, 1, "LANG", None),
    ("RSD", "M1", "S1", "ARES", "Architecture des réseaux", 1, 1, 1, 0, "NET", "LAB"),
    ("RSD", "M1", "S1", "ALGD", "Algorithmique distribuée", 1, 1, 0, 0, "ALGO", None),
    ("RSD", "M1", "S1", "SYSD", "Systèmes distribués", 1, 1, 1, 0, "NET", None),
    ("RSD", "M1", "S1", "EVAL", "Évaluation de performances", 1, 1, 0, 0, "MATH", None),
    ("CYB", "M1", "S1", "CRY", "Cryptographie", 1, 1, 1, 0, "SEC", None),
    ("CYB", "M1", "S1", "SECR", "Sécurité des réseaux", 1, 1, 1, 0, "SEC", "LAB"),
    ("CYB", "M1", "S1", "AUDIT", "Audit et normes de sécurité", 1, 1, 0, 0, "SEC", None),
    ("CYB", "M1", "S1", "ADMS", "Administration système", 0, 0, 1, 0, "SE", None),
    ("IA", "M1", "S2", "DL", "Apprentissage profond", 1, 1, 1, 0, "IA", None),
    ("IA", "M1", "S2", "NLP", "Traitement automatique du langage", 1, 1, 1, 0, "IA", None),
    ("RSD", "M1", "S2", "CLOUD", "Cloud computing", 1, 1, 1, 0, "NET", None),
    ("RSD", "M1", "S2", "RMOB", "Réseaux mobiles", 1, 1, 0, 0, "NET", None),
    ("CYB", "M1", "S2", "FOR", "Investigation numérique", 1, 1, 1, 0, "SEC", None),
    ("CYB", "M1", "S2", "MAL", "Analyse de malware", 1, 0, 1, 0, "SEC", None),
    ("IA", "M2", "S3", "VIS", "Vision par ordinateur", 1, 1, 1, 0, "IA", None),
    ("IA", "M2", "S3", "SMA", "Systèmes multi-agents", 1, 1, 0, 0, "IA", None),
    ("IA", "M2", "S3", "OPTC", "Optimisation combinatoire", 1, 1, 1, 0, "MATH", None),
    ("IA", "M2", "S3", "ETH", "Éthique de l'IA", 0, 0, 0, 1, "LANG", None),
    ("RSD", "M2", "S3", "SDN", "Réseaux définis par logiciel", 1, 1, 1, 0, "NET", "LAB"),
    ("RSD", "M2", "S3", "BIG", "Big data et calcul distribué", 1, 1, 1, 0, "BD", None),
    ("RSD", "M2", "S3", "QOS", "Qualité de service", 1, 1, 0, 0, "NET", None),
    ("CYB", "M2", "S3", "PENT", "Tests d'intrusion", 1, 1, 1, 0, "SEC", "LAB"),
    ("CYB", "M2", "S3", "GRC", "Gouvernance et gestion des risques", 1, 1, 0, 0, "SEC", None),
    ("CYB", "M2", "S3", "SECW", "Sécurité des applications web", 1, 1, 1, 0, "SEC", None),
    ("IA", "M2", "S4", "STAGE", "Stage et mémoire (séminaire)", 0, 1, 0, 0, "IA", None),
    ("RSD", "M2", "S4", "STGR", "Stage et mémoire (séminaire)", 0, 1, 0, 0, "NET", None),
    ("CYB", "M2", "S4", "STGC", "Stage et mémoire (séminaire)", 0, 1, 0, 0, "SEC", None),
]

TAG_SPECIALTY = {"MATH": "Mathématiques appliquées", "ALGO": "Algorithmique", "ARCH": "Architecture des ordinateurs",
                 "SE": "Systèmes d'exploitation", "BD": "Bases de données", "NET": "Réseaux", "GL": "Génie logiciel",
                 "IA": "Intelligence artificielle", "SEC": "Cybersécurité", "LANG": "Langues et méthodologie"}

GRADE_HOURS = {"Professeur": 9.0, "MCA": 12.0, "MCB": 13.5, "MAA": 15.0, "MAB": 15.0, "Doctorant": 6.0}
SENIOR = {"Professeur", "MCA", "MCB"}


def _rooms(dept_id: int, other_dept_id: int) -> list[m.Room]:
    R = []
    for code, cap, eq in (("AMPHI-A", 220, ["projector", "interactive_board", "sound_system"]),
                          ("AMPHI-B", 160, ["projector", "sound_system"]),
                          ("AMPHI-C", 120, ["projector"]), ("AMPHI-D", 90, ["projector"])):
        R.append(m.Room(department_id=dept_id, code=code, name=f"Amphithéâtre {code[-1]}", type="LECTURE_HALL",
                        capacity=cap, equipment=eq, building="A", floor=0))
    for i in range(1, 11):
        eq = ["projector"] if i <= 7 else ["projector", "interactive_board"]
        R.append(m.Room(department_id=dept_id, code=f"TD-{i:02d}", name=f"Salle TD {i:02d}", type="TD_ROOM",
                        capacity=40 if i <= 8 else 45, equipment=eq, building="B", floor=(i - 1) // 4))
    for i in range(1, 7):
        R.append(m.Room(department_id=dept_id, code=f"TP-{i:02d}", name=f"Salle machines {i:02d}", type="TP_ROOM",
                        capacity=38 if i <= 4 else 40, equipment=["computers", "projector"], building="C",
                        floor=(i - 1) // 3))
    R.append(m.Room(department_id=dept_id, code="LAB-NET", name="Laboratoire réseaux", type="LAB", capacity=36,
                    equipment=["computers", "network_equipment", "projector"], building="C", floor=2))
    R.append(m.Room(department_id=dept_id, code="LAB-ELEC", name="Laboratoire électronique", type="LAB",
                    capacity=36, equipment=["lab_equipment", "computers", "network_equipment"], building="C", floor=2))
    R.append(m.Room(department_id=dept_id, code="LAB-SEC", name="Laboratoire sécurité", type="LAB", capacity=30,
                    equipment=["computers", "network_equipment", "projector"], building="C", floor=2,
                    unavailability={"THU": [["14:00", "17:00"]]}))
    for i in range(1, 15):
        R.append(m.Room(department_id=dept_id, code=f"BUR-{100 + i}", name=f"Bureau enseignants {100 + i}",
                        type="TEACHER_OFFICE", capacity=3, equipment=["computers"], building="D", floor=1))
    for i, nm in enumerate(("Secrétariat pédagogique", "Chef de département"), start=1):
        R.append(m.Room(department_id=dept_id, code=f"ADM-0{i}", name=nm, type="ADMIN_OFFICE", capacity=4,
                        equipment=["computers"], building="D", floor=0))
    # Resources of a neighbouring department: one shared hall (in the pool), one private room (not in the pool)
    R.append(m.Room(department_id=other_dept_id, code="AMPHI-M", name="Amphi Mathématiques (partagé)",
                    type="LECTURE_HALL", capacity=180, equipment=["projector"], building="M", floor=0, is_shared=True))
    R.append(m.Room(department_id=other_dept_id, code="TD-M1", name="Salle TD Maths (privée)", type="TD_ROOM",
                    capacity=40, equipment=["projector"], building="M", floor=1))
    return R


def _room_req(level: str, tp_room: str | None, tag: str) -> dict:
    master = level.startswith("M")
    req = {"COURSE": {"type": "TD_ROOM" if master else "LECTURE_HALL", "equipment": ["projector"]},
           "TD": {"type": "TD_ROOM", "equipment": []}}
    if tp_room == "LAB":
        req["TP"] = {"type": "LAB", "equipment": ["network_equipment"] if tag in ("NET", "SEC") else ["lab_equipment"]}
    else:
        req["TP"] = {"type": "TP_ROOM", "equipment": ["computers"]}
    return req


def seed(db: Session, rng_seed: int = 42, with_users: bool = True) -> dict:
    if db.scalar(select(m.Department)):
        return {"seeded": False}
    rng = random.Random(rng_seed)
    dept = m.Department(code="INFO", name="Département d'Informatique", faculty="Faculté des Sciences Exactes",
                        university="Université de Démonstration (synthetic data)")
    math_dept = m.Department(code="MATH", name="Département de Mathématiques", faculty="Faculté des Sciences Exactes",
                             university="Université de Démonstration (synthetic data)")
    db.add_all([dept, math_dept])
    db.flush()
    for k, v in DEFAULTS.items():
        db.merge(m.Setting(key=k, value=v))

    progs = {}
    for code, name, cycle, levels in PROGRAMS:
        p = m.Program(department_id=dept.id, code=code, name=name, cycle=cycle, levels=levels)
        db.add(p)
        progs[code] = p
    db.add(m.Program(department_id=math_dept.id, code="MATH", name="Mathématiques", cycle="LICENCE",
                     levels=["L1", "L2", "L3"]))
    db.flush()

    rooms = _rooms(dept.id, math_dept.id)
    db.add_all(rooms)
    db.flush()
    db.add(m.RoomReservation(room_id=next(r.id for r in rooms if r.code == "AMPHI-A"), day="THU", start="14:00",
                             end="17:00", purpose="Conseil de faculté (réservation hebdomadaire)"))

    year = DEFAULTS["institution"]["academic_year"]
    groups = []
    used_names = set()
    seq = 0
    for (pcode, level), cohorts in GROUPS.items():
        for gi, sizes in enumerate(cohorts, start=1):
            for i, size in enumerate(sizes, start=1):
                # group gi = lecture cohort (shared lectures); sections A, B, C... = TD/TP units
                g = m.StudentGroup(department_id=dept.id, program_id=progs[pcode].id, level=level,
                                   semester=m.LEVEL_SEMESTERS[level][0], section=str(gi), code="ABCDEFGH"[i - 1], size=size,
                                   capacity=40, academic_year=year)
                db.add(g)
                groups.append(g)
                db.flush()
                for _ in range(size):
                    seq += 1
                    while True:
                        fn, ln = rng.choice(FIRST), rng.choice(LAST)
                        if (fn, ln, g.id) not in used_names:
                            used_names.add((fn, ln, g.id))
                            break
                    db.add(m.Student(group_id=g.id, matricule=f"2026{level}{seq:05d}", first_name=fn, last_name=ln))

    modules = []
    for pcode, level, sem, code, name, c, td, tp, on, tag, tp_room in MODULES:
        mod = m.Module(department_id=dept.id, program_id=progs[pcode].id if pcode else None, code=code, name=name, level=level,
                       semester=sem, n_course=c, n_td=td, n_tp=tp, n_online=on,
                       room_requirements=_room_req(level, tp_room, tag), coefficient=rng.choice([2, 3, 4]),
                       exam_duration_min=90)
        mod._tag = tag  # type: ignore[attr-defined]
        db.add(mod)
        modules.append(mod)
    db.flush()

    # demand (sessions/week) per specialty tag and period, to size the teaching staff realistically
    demand = {}
    for mod in modules:
        parity = "odd" if int(mod.semester[1:]) % 2 else "even"
        aud = [g for g in groups if g.level == mod.level and (mod.program_id is None or g.program_id == mod.program_id)]
        if not aud:
            continue
        sections = len({(g.program_id, g.section) for g in aud})
        d = (mod.n_course + mod.n_online) * sections + (mod.n_td + mod.n_tp) * len(aud)
        demand.setdefault(mod._tag, {"odd": 0, "even": 0})[parity] += d  # type: ignore[attr-defined]

    teachers = []
    name_pool = [(f, l) for f in FIRST for l in LAST]
    rng.shuffle(name_pool)
    offices = [r for r in rooms if r.type == "TEACHER_OFFICE"]
    grade_cycle = ["Professeur", "MCA", "MCB", "MAA", "MCB", "MAB", "MAA", "Doctorant"]
    for tag, dd in sorted(demand.items()):
        need = max(dd.values()) * 1.35
        cap, i = 0.0, 0
        while cap < need or i < 3:
            grade = grade_cycle[i % len(grade_cycle)] if i > 0 else "Professeur" if tag in ("MATH", "ALGO") else "MCA"
            fn, ln = name_pool.pop()
            levels = (list(m.LEVELS) if grade in SENIOR or grade == "MAA"
                      else ["L1", "L2", "L3"] if grade == "MAB" else ["L1", "L2"])
            t = m.Teacher(department_id=dept.id, first_name=fn, last_name=ln,
                          email=f"{fn.lower()}.{ln.lower()}.{len(teachers) + 1}@univ-demo.example",
                          phone=f"0555 10 {len(teachers) // 100:02d} {len(teachers) % 100:02d}", grade=grade,
                          specialty=TAG_SPECIALTY[tag], authorized_levels=levels,
                          max_groups=8 if grade != "Doctorant" else 4, weekly_hours=GRADE_HOURS[grade])
            t._tag = tag  # type: ignore[attr-defined]
            r = rng.random()
            if r < 0.15:
                t.unavailability = {"SAT": [["08:00", "17:00"]]}
            elif r < 0.27:
                t.unavailability = {"THU": [["14:00", "17:00"]]}
            elif r < 0.35:
                t.unavailability = {"SUN": [["08:00", "11:00"]]}
            if rng.random() < 0.35:
                t.avoid = {d: [["15:30", "17:00"]] for d in m.STUDY_DAYS}
            teachers.append(t)
            db.add(t)
            cap += GRADE_HOURS[grade] / 1.5
            i += 1
    db.flush()
    for i, t in enumerate(teachers):
        t.office_id = offices[i // m.OFFICE_MAX_TEACHERS].id if i // m.OFFICE_MAX_TEACHERS < len(offices) else None

    for mod in modules:
        pool = [t for t in teachers if t._tag == mod._tag]  # type: ignore[attr-defined]
        for t in pool:
            types = ["TD", "TP", "ONLINE"]
            if t.grade in SENIOR or (t.grade == "MAA" and mod.level in ("L1", "L2")):
                types = ["COURSE"] + types
            if mod.level not in t.authorized_levels:
                continue
            db.add(m.TeacherQualification(teacher_id=t.id, module_id=mod.id, session_types=types))
    # one cross-specialty teacher to make allocation non-trivial
    if len(teachers) > 4:
        algo = [mm for mm in modules if mm._tag == "ALGO" and mm.level in ("L1", "L2")]  # type: ignore[attr-defined]
        math_t = next(t for t in teachers if t._tag == "MATH" and t.grade == "MAA")  # type: ignore[attr-defined]
        for mod in algo[:2]:
            db.add(m.TeacherQualification(teacher_id=math_t.id, module_id=mod.id, session_types=["TD"]))

    if with_users:
        for username, role, pw, full in (("admin", "admin", "Admin@2026", "Administrateur du département"),
                                         ("planner", "planner", "Planner@2026", "Planificateur des emplois du temps"),
                                         ("viewer", "viewer", "Viewer@2026", "Consultation")):
            db.add(m.User(username=username, role=role, full_name=full, password_hash=hash_password(pw)))
    db.commit()
    return {"seeded": True, "teachers": len(teachers), "groups": len(groups), "modules": len(modules),
            "rooms": len(rooms), "students": seq, "demand": demand}
