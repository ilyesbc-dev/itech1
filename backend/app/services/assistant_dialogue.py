"""Guided conversational layer for Slotify's fully local offline assistant.

Supports confirmations, alternatives, greetings, and targeted data operations in
Arabic, French and English. It uses the application's existing database session;
the benchmark measures the complete process memory footprint.
"""
from __future__ import annotations

import re
from typing import Callable

import psutil
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from ..serializers import group_label

# Per-user lightweight dialogue state (in-memory, tiny footprint)
_STATE: dict[int, dict] = {}


def get_state(user_id: int) -> dict:
    return _STATE.setdefault(user_id, {"last_action_id": None, "alternatives": [], "alt_idx": 0,
                                       "partial": None, "conversation_topic": None, "conversation_depth": 0})


def remember_action(user_id: int, action_id: str | None, alternatives: list[dict] | None = None) -> None:
    st = get_state(user_id)
    st["last_action_id"] = action_id
    st["alternatives"] = alternatives or []
    st["alt_idx"] = 0


def clear_action(user_id: int) -> None:
    st = get_state(user_id)
    st["last_action_id"] = None
    st["alternatives"] = []
    st["alt_idx"] = 0


def set_partial(user_id: int, intent: str, data: dict) -> None:
    get_state(user_id)["partial"] = {"intent": intent, "data": data}


def pop_partial(user_id: int) -> dict | None:
    st = get_state(user_id)
    p = st.get("partial")
    st["partial"] = None
    return p


def measure_ram_mb() -> float:
    try:
        return round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
    except Exception:
        return 0.0


# ------------------------------------------------------------------ conversational detectors
_AFFIRM = {"oui", "ouais", "daccord", "d'accord", "ok", "okay", "yes", "yeah", "yep", "confirm", "confirme",
           "confirmer", "valide", "valider", "accepte", "accepter", "vasy", "vas-y", "go",
           "نعم", "موافق", "اوكي", "تمام", "اكد", "تاكيد", "تأكيد", "مليح", "قبلت", "حسنا", "نعم اكد"}
_REJECT = {"non", "no", "nope", "autre", "suivant", "prochain", "next", "another", "other", "change", "changer",
           "لا", "غير ذلك", "بديل", "خيار اخر", "اخر", "التالي", "لا يعجبني", "بدل", "غيره", "خيار ثاني"}
_GREET = {"bonjour", "bonsoir", "salut", "coucou", "hello", "hi", "hey", "good morning", "good afternoon",
          "سلام", "السلام عليكم", "مرحبا", "اهلا", "صباح الخير", "مساء الخير", "كيف حالك", "لاباس"}
_THANKS = {"merci", "merci beaucoup", "thanks", "thank you", "thx", "bravo", "super", "parfait",
           "شكرا", "شكراً", "يعطيك الصحه", "بارك الله", "ممتاز", "جزاك الله"}


def is_affirmative(t: str) -> bool:
    words = set(re.findall(r"[a-z'\u0600-\u06FF-]+", t))
    return len(t) <= 30 and (t in _AFFIRM or bool(words & _AFFIRM) and len(words) <= 3)


def is_negative_or_next(t: str) -> bool:
    words = set(re.findall(r"[a-z'\u0600-\u06FF-]+", t))
    return len(t) <= 40 and (t in _REJECT or bool(words & _REJECT) and len(words) <= 4)


def is_greeting(t: str) -> bool:
    return len(t) <= 35 and any(t == g or t.startswith(g + " ") for g in _GREET)


def is_thanks(t: str) -> bool:
    return len(t) <= 35 and any(g in t for g in _THANKS)


def _msg(lang: str, fr: str, en: str, ar: str) -> str:
    return {"fr": fr, "en": en, "ar": ar}.get(lang, fr)


def greet_response(lang: str) -> dict:
    return {
        "intent": "greet",
        "status": "answer",
        "message": _msg(
            lang,
            "Bonjour ! Je suis l'assistant IA léger de Slotify (100% hors ligne). "
            "Je peux afficher, créer, modifier, échanger ou supprimer des salles, programmes, groupes/sections, "
            "enseignants, et négocier des créneaux sans conflit dans l'emploi du temps. Que souhaitez-vous faire ?",
            "Hello! I am Slotify's lightweight offline AI assistant. "
            "I can display, create, modify, swap or delete rooms, programs, groups/sections, teachers, "
            "and negotiate conflict-free timetable slots. How can I help?",
            "مرحباً! أنا المساعد الذكي الخفيف لتطبيق Slotify (أعمل بالكامل دون إنترنت وبأقل استهلاك للذاكرة). "
            "يمكنني التحاور معك وتنفيذ أوامر لإظهار، صنع، تغيير، تبديل أو حذف القاعات، البرامج، الأفواج/الأقسام، "
            "الأساتذة، والتفاوض على تعديل جدول التوقيت دون أي تعارض. كيف يمكنني مساعدتك اليوم؟",
        ),
    }


def thanks_response(lang: str) -> dict:
    return {
        "intent": "thanks",
        "status": "answer",
        "message": _msg(
            lang,
            "Avec plaisir ! N'hésitez pas si vous avez besoin d'un autre ajustement.",
            "You're welcome! Let me know if you need any other adjustment.",
            "على الرحب والسعة! أنا هنا دائماً إذا أردت أي تعديل أو استفسار آخر.",
        ),
    }


# ------------------------------------------------------------------ display / list intents
def list_rooms(db: Session, lang: str) -> dict:
    rooms = list(db.scalars(select(m.Room).order_by(m.Room.code)))
    rows = [[r.code, r.name, r.type, r.capacity, ", ".join(r.equipment or []) or "—",
             _msg(lang, "Disponible" if r.is_available else "Indisp.",
                  "Available" if r.is_available else "Unavail.",
                  "متاحة" if r.is_available else "غير متاحة")] for r in rooms[:25]]
    return {
        "intent": "list_rooms",
        "status": "answer",
        "message": _msg(lang, f"{len(rooms)} salle(s) enregistrée(s) :", f"{len(rooms)} room(s) registered:",
                        f"يوجد {len(rooms)} قاعة مسجلة:"),
        "table": {"columns": [_msg(lang, "Code", "Code", "الرمز"), _msg(lang, "Nom", "Name", "الاسم"),
                              _msg(lang, "Type", "Type", "النوع"), _msg(lang, "Capacité", "Capacity", "السعة"),
                              _msg(lang, "Équipements", "Equipment", "التجهيزات"),
                              _msg(lang, "État", "Status", "الحالة")], "rows": rows},
        "link": "rooms",
    }


def list_programs(db: Session, lang: str) -> dict:
    progs = list(db.scalars(select(m.Program).order_by(m.Program.code)))
    rows = [[p.code, p.name, p.cycle, ", ".join(p.levels or [])] for p in progs]
    return {
        "intent": "list_programs",
        "status": "answer",
        "message": _msg(lang, f"{len(progs)} programme(s) / spécialité(s) :", f"{len(progs)} program(s):",
                        f"يوجد {len(progs)} برنامج / تخصص:"),
        "table": {"columns": [_msg(lang, "Code", "Code", "الرمز"), _msg(lang, "Nom", "Name", "الاسم"),
                              _msg(lang, "Cycle", "Cycle", "الطور"), _msg(lang, "Niveaux", "Levels", "المستويات")],
                  "rows": rows},
        "link": "programs",
    }


def list_groups(db: Session, lang: str) -> dict:
    secs = list(db.scalars(select(m.StudentGroup).options(selectinload(m.StudentGroup.program))
                           .order_by(m.StudentGroup.level, m.StudentGroup.section, m.StudentGroup.code)))
    rows = [[f"{s.level} {s.program.code if s.program else ''}", f"G{s.section}-{s.code}",
             s.size, s.capacity or "—", s.academic_year] for s in secs[:30]]
    return {
        "intent": "list_groups",
        "status": "answer",
        "message": _msg(lang, f"{len(secs)} groupe(s) / section(s) :", f"{len(secs)} group(s) / section(s):",
                        f"يوجد {len(secs)} فوج / قسم:"),
        "table": {"columns": [_msg(lang, "Promo", "Program", "الدفعة"), _msg(lang, "Section", "Section", "الفوج/القسم"),
                              _msg(lang, "Effectif", "Enrolled", "الطلبة"), _msg(lang, "Capacité", "Capacity", "السعة"),
                              _msg(lang, "Année", "Year", "السنة")], "rows": rows},
        "link": "sections",
    }


def list_teachers(db: Session, lang: str) -> dict:
    teachers = list(db.scalars(select(m.Teacher).order_by(m.Teacher.last_name)))
    rows = [[t.full_name, t.grade, t.specialty or "—", f"{t.weekly_hours}h",
             ", ".join(t.authorized_levels or []) or "—"] for t in teachers[:25]]
    return {
        "intent": "list_teachers",
        "status": "answer",
        "message": _msg(lang, f"{len(teachers)} enseignant(s) :", f"{len(teachers)} teacher(s):",
                        f"يوجد {len(teachers)} أستاذ:"),
        "table": {"columns": [_msg(lang, "Nom", "Name", "الاسم"), _msg(lang, "Grade", "Grade", "الرتبة"),
                              _msg(lang, "Spécialité", "Specialty", "التخصص"),
                              _msg(lang, "Charge", "Hours", "الساعات"), _msg(lang, "Niveaux", "Levels", "المستويات")],
                  "rows": rows},
        "link": "teachers",
    }


def list_modules(db: Session, lang: str) -> dict:
    mods = list(db.scalars(select(m.Module).order_by(m.Module.level, m.Module.code)))
    rows = [[md.code, md.name, md.level, md.semester, f"{md.n_course}C/{md.n_td}TD/{md.n_tp}TP"] for md in mods[:25]]
    return {
        "intent": "list_modules",
        "status": "answer",
        "message": _msg(lang, f"{len(mods)} module(s) :", f"{len(mods)} module(s):", f"يوجد {len(mods)} مقياس:"),
        "table": {"columns": [_msg(lang, "Code", "Code", "الرمز"), _msg(lang, "Nom", "Name", "الاسم"),
                              _msg(lang, "Niveau", "Level", "المستوى"), _msg(lang, "Semestre", "Sem", "السداسي"),
                              "C/TD/TP"], "rows": rows},
        "link": "modules",
    }


def show_timetable(db: Session, t: str, lang: str, active_tt_fn: Callable, resolve_sections_fn: Callable,
                   day_name_map: dict) -> dict:
    tt = active_tt_fn(db)
    if not tt:
        return {"intent": "show_timetable", "status": "answer",
                "message": _msg(lang, "Aucun emploi du temps actif.", "No active timetable.", "لا يوجد جدول زمني نشط.")}
    secs, _ = resolve_sections_fn(db, t)
    sec_ids = {s.id for s in secs} if secs else None
    sessions = [s for s in tt.sessions if not sec_ids or any(g.id in sec_ids for g in s.groups)]
    sessions.sort(key=lambda s: (tt.days.index(s.day) if s.day in tt.days else 9, s.slot))
    rows = []
    for s in sessions[:25]:
        slot_lbl = tt.slots[s.slot] if s.slot < len(tt.slots) else str(s.slot)
        if isinstance(slot_lbl, (list, tuple)):
            slot_lbl = f"{slot_lbl[0]}-{slot_lbl[1]}"
        elif isinstance(slot_lbl, dict):
            slot_lbl = f"{slot_lbl.get('start', '')}-{slot_lbl.get('end', '')}"
        rows.append([
            day_name_map[lang].get(s.day, s.day),
            slot_lbl,
            f"{s.module.code if s.module else ''} ({s.session_type})",
            ", ".join(group_label(g) for g in s.groups),
            s.room.code if s.room else "En ligne",
            s.teacher.full_name if s.teacher else "—",
        ])
    return {
        "intent": "show_timetable",
        "status": "answer",
        "message": _msg(lang, f"Emploi du temps « {tt.name} » ({len(sessions)} séances) :",
                        f"Timetable “{tt.name}” ({len(sessions)} sessions):",
                        f"جدول التوقيت «{tt.name}» ({len(sessions)} حصة):"),
        "table": {"columns": [_msg(lang, "Jour", "Day", "اليوم"), _msg(lang, "Créneau", "Slot", "التوقيت"),
                              _msg(lang, "Module", "Module", "المقياس"), _msg(lang, "Groupe", "Group", "الفوج"),
                              _msg(lang, "Salle", "Room", "القاعة"), _msg(lang, "Enseignant", "Teacher", "الأستاذ")],
                  "rows": rows},
        "link": "results",
    }


# ------------------------------------------------------------------ CRUD Previews (Room, Program, Teacher)
def _extract_code(original: str, fallback_words: list[str]) -> str | None:
    # Look for alphanumeric code tokens like B12, TD-05, AMPHI-C, S204, DS
    tokens = re.findall(r"\b([A-Za-z]{1,6}[-_]?\d{1,4}|\d{2,4}[A-Za-z]{1,3})\b", original)
    for tok in tokens:
        if tok.upper() not in {"L1", "L2", "L3", "M1", "M2", "S1", "S2", "TD", "TP", "G1", "G2", "G3"}:
            return tok.upper()
    # Check capitalized code after keyword
    for kw in fallback_words:
        mm = re.search(rf"(?:{kw})\s+([A-Za-z0-9_-]{{2,15}})", original, re.IGNORECASE)
        if mm:
            cand = mm.group(1).upper()
            if cand not in {"TD", "TP", "AMPHI", "SALLE", "ROOM", "CAPACITE", "CAPACITY", "BASSE", "DE", "POUR"}:
                return cand
    return None


def _extract_capacity(t: str) -> int | None:
    mm = re.search(r"(?:capacite|capacity|places|seats|سعه|السعه|بـ|بسعه|تتسع|لـ)\s*(?:de|a|of|to)?\s*(\d{2,4})\b", t)
    if mm:
        return int(mm.group(1))
    mm = re.search(r"\b(\d{2,4})\s*(?:places|seats|etudiants|طالب|مقعد)\b", t)
    return int(mm.group(1)) if mm else None


def preview_add_room(db: Session, t: str, lang: str, user, original: str, pending_fn: Callable,
                     parse_room_type_fn: Callable, confirm_label: dict) -> dict:
    code = _extract_code(original, ["salle", "amphi", "labo", "room", "قاعة", "مدرج", "مخبر"])
    if not code:
        set_partial(user.id, "add_room", {"type": parse_room_type_fn(t) or "TD_ROOM", "cap": _extract_capacity(t) or 35})
        return {"intent": "add_room", "status": "clarify",
                "message": _msg(lang, "Quel code voulez-vous donner à cette salle ? (ex. TD-15 ou B204)",
                                "What code should this room have? (e.g. TD-15 or B204)",
                                "ما هو الرمز الذي تريد إعطاؤه لهذه القاعة؟ (مثال: TD-15 أو B204)"),
                "options": [{"label": "TD-15 (35)", "query": f"{original} TD-15 capacité 35"},
                            {"label": "AMPHI-C (120)", "query": f"{original} AMPHI-C capacité 120"}]}
    exists = db.scalar(select(m.Room).where(func_upper_eq(m.Room.code, code)))
    if exists:
        return {"intent": "add_room", "status": "error",
                "message": _msg(lang, f"La salle {code} existe déjà.", f"Room {code} already exists.",
                                f"القاعة {code} موجودة مسبقاً.")}
    rtype = parse_room_type_fn(t) or ("LECTURE_HALL" if "AMPHI" in code else ("TP_ROOM" if "TP" in code else "TD_ROOM"))
    cap = _extract_capacity(t) or (120 if rtype == "LECTURE_HALL" else 35)
    did = db.scalar(select(m.Department.id).order_by(m.Department.id))
    params = {"department_id": did, "code": code, "name": f"Salle {code}", "type": rtype, "capacity": cap}
    aid = pending_fn("add_room", params, user.id, confirm_label[lang])
    remember_action(user.id, aid["id"])
    return {
        "intent": "add_room",
        "status": "preview",
        "message": _msg(lang, f"Je vais créer la salle {code} ({rtype}, capacité {cap}). Confirmez-vous ?",
                        f"I will create room {code} ({rtype}, capacity {cap}). Confirm?",
                        f"سأنشئ القاعة {code} (النوع: {rtype}، السعة: {cap}). هل تؤكد الإنشاء؟"),
        "action": aid,
    }


def func_upper_eq(col_expr, val: str):
    from sqlalchemy import func
    return func.upper(col_expr) == val.upper()


def preview_update_room(db: Session, t: str, lang: str, user, original: str, pending_fn: Callable,
                        parse_room_type_fn: Callable, confirm_label: dict) -> dict:
    rooms = list(db.scalars(select(m.Room)))
    room = next((r for r in rooms if re.search(rf"\b{re.escape(r.code.lower())}\b", t)), None)
    if not room:
        opts = [(r.code, f"{original} {r.code}") for r in rooms[:6]]
        return {"intent": "update_room", "status": "clarify",
                "message": _msg(lang, "Quelle salle souhaitez-vous modifier ?", "Which room would you like to modify?",
                                "أي قاعة تريد تعديلها؟"),
                "options": [{"label": a, "query": b} for a, b in opts]}
    new_cap = _extract_capacity(t)
    new_type = parse_room_type_fn(t)
    # Also detect standalone number as capacity if explicit capacity keyword wasn't used
    if new_cap is None:
        nums = [int(n) for n in re.findall(r"\b(\d{2,4})\b", t) if str(n) not in room.code]
        if nums:
            new_cap = nums[-1]
    if new_cap is None and new_type is None:
        return {"intent": "update_room", "status": "clarify",
                "message": _msg(lang, f"Que souhaitez-vous changer pour {room.code} ? (ex. capacité 50)",
                                f"What should be changed for {room.code}? (e.g. capacity 50)",
                                f"ماذا تريد تغييره في القاعة {room.code}؟ (مثال: السعة 50)"),
                "options": [{"label": "Capacité 40", "query": f"Modifie la salle {room.code} capacité 40"},
                            {"label": "Capacité 60", "query": f"Modifie la salle {room.code} capacité 60"}]}
    params = {"room_id": room.id, "code": room.code,
              "capacity": new_cap if new_cap is not None else room.capacity,
              "type": new_type if new_type is not None else room.type}
    aid = pending_fn("update_room", params, user.id, confirm_label[lang])
    remember_action(user.id, aid["id"])
    return {
        "intent": "update_room",
        "status": "preview",
        "message": _msg(lang, f"Modifier la salle {room.code} → type: {params['type']}, capacité: {params['capacity']}. Confirmer ?",
                        f"Update room {room.code} → type: {params['type']}, capacity: {params['capacity']}. Confirm?",
                        f"تعديل القاعة {room.code} ← النوع: {params['type']}، السعة: {params['capacity']}. هل أؤكد؟"),
        "action": aid,
    }


def preview_delete_room(db: Session, t: str, lang: str, user, original: str, pending_fn: Callable,
                        active_tt_fn: Callable, confirm_label: dict) -> dict:
    rooms = list(db.scalars(select(m.Room)))
    room = next((r for r in rooms if re.search(rf"\b{re.escape(r.code.lower())}\b", t)), None)
    if not room:
        return {"intent": "delete_room", "status": "clarify",
                "message": _msg(lang, "Quelle salle supprimer ?", "Which room to delete?", "أي قاعة تريد حذفها؟"),
                "options": [{"label": r.code, "query": f"{original} {r.code}"} for r in rooms[:6]]}
    tt = active_tt_fn(db)
    if tt and any(s.room_id == room.id for s in tt.sessions):
        return {"intent": "delete_room", "status": "error",
                "message": _msg(lang, f"Impossible de supprimer {room.code} : elle est utilisée dans l'emploi du temps actif.",
                                f"Cannot delete {room.code}: it is used in the active timetable.",
                                f"لا يمكن حذف القاعة {room.code} لأنها مستخدمة حالياً في الجدول الزمني النشط.")}
    aid = pending_fn("delete_room", {"room_id": room.id, "code": room.code}, user.id, confirm_label[lang])
    remember_action(user.id, aid["id"])
    return {
        "intent": "delete_room",
        "status": "preview",
        "message": _msg(lang, f"Supprimer définitivement la salle {room.code} ?",
                        f"Permanently delete room {room.code}?",
                        f"هل تريد حذف القاعة {room.code} نهائياً؟"),
        "action": aid,
    }


def preview_add_program(db: Session, t: str, lang: str, user, original: str, pending_fn: Callable,
                        confirm_label: dict) -> dict:
    # Extract short program code (e.g., DS, GL, RSD, IA)
    mm = re.search(r"(?:programme|program|specialite|filiere|برنامج|تخصص)\s+([A-Za-z0-9_-]{2,12})", original, re.IGNORECASE)
    code = mm.group(1).upper() if mm else None
    if not code:
        return {"intent": "add_program", "status": "clarify",
                "message": _msg(lang, "Quel code pour le nouveau programme ? (ex. GL, IA, RSD)",
                                "What code for the new program? (e.g. GL, IA, RSD)",
                                "ما هو رمز البرنامج/التخصص الجديد؟ (مثال: GL أو IA أو RSD)"),
                "options": [{"label": "GL (Licence)", "query": "Ajoute le programme GL"},
                            {"label": "IA (Master)", "query": "Ajoute le programme IA master"}]}
    if db.scalar(select(m.Program).where(func_upper_eq(m.Program.code, code))):
        return {"intent": "add_program", "status": "error",
                "message": _msg(lang, f"Le programme {code} existe déjà.", f"Program {code} already exists.",
                                f"البرنامج {code} موجود مسبقاً.")}
    cycle = "MASTER" if any(w in t for w in ("master", "ماستر", "m1", "m2")) else "LICENCE"
    levels = ["M1", "M2"] if cycle == "MASTER" else ["L1", "L2", "L3"]
    did = db.scalar(select(m.Department.id).order_by(m.Department.id))
    params = {"department_id": did, "code": code, "name": f"{cycle.title()} {code}", "cycle": cycle, "levels": levels}
    aid = pending_fn("add_program", params, user.id, confirm_label[lang])
    remember_action(user.id, aid["id"])
    return {
        "intent": "add_program",
        "status": "preview",
        "message": _msg(lang, f"Créer le programme {code} ({cycle}, niveaux {', '.join(levels)}) ?",
                        f"Create program {code} ({cycle}, levels {', '.join(levels)})?",
                        f"إنشاء البرنامج {code} ({cycle}، المستويات: {', '.join(levels)})؟"),
        "action": aid,
    }


def preview_add_teacher(db: Session, t: str, lang: str, user, original: str, pending_fn: Callable,
                        confirm_label: dict) -> dict:
    # Extract name after teacher keyword
    mm = re.search(r"(?:enseignant|professeur|prof|teacher|استاذ|أستاذ)\s+([^\d,،]+)", original, re.IGNORECASE)
    raw = mm.group(1).strip() if mm else ""
    parts = [p for p in re.split(r"\s+", raw) if len(p) >= 2]
    if len(parts) < 2:
        return {"intent": "add_teacher", "status": "clarify",
                "message": _msg(lang, "Donnez le prénom et le nom de l'enseignant (ex. Karim Benali).",
                                "Provide the teacher's first and last name (e.g. Karim Benali).",
                                "اذكر الاسم واللقب للأستاذ الجديد (مثال: كريم بن علي)."),
                "options": []}
    first, last = parts[0].title(), " ".join(parts[1:]).title()
    slug = re.sub(r"[^a-z0-9]", "", f"{first}.{last}".lower()) or "teacher"
    email = f"{slug}@univ.local"
    i = 1
    while db.scalar(select(m.Teacher).where(m.Teacher.email == email)):
        i += 1
        email = f"{slug}{i}@univ.local"
    did = db.scalar(select(m.Department.id).order_by(m.Department.id))
    params = {"department_id": did, "first_name": first, "last_name": last, "email": email, "grade": "MAA",
              "authorized_levels": ["L1", "L2", "L3"]}
    aid = pending_fn("add_teacher", params, user.id, confirm_label[lang])
    remember_action(user.id, aid["id"])
    return {
        "intent": "add_teacher",
        "status": "preview",
        "message": _msg(lang, f"Ajouter l'enseignant {first} {last} (grade MAA, niveaux L1-L3) ?",
                        f"Add teacher {first} {last} (grade MAA, levels L1-L3)?",
                        f"إضافة الأستاذ {first} {last} (الرتبة MAA، المستويات L1-L3)؟"),
        "action": aid,
    }


# ------------------------------------------------------------------ Timetable Move & Swap Negotiation
def preview_move_or_swap(db: Session, t: str, lang: str, user, original: str, pending_fn: Callable,
                         active_tt_fn: Callable, parse_day_fn: Callable, parse_time_fn: Callable,
                         resolve_sections_fn: Callable, find_modules_fn: Callable, day_name_map: dict,
                         confirm_label: dict) -> dict:
    tt = active_tt_fn(db)
    if not tt:
        return {"intent": "move_session", "status": "answer",
                "message": _msg(lang, "Aucun emploi du temps actif.", "No active timetable.", "لا يوجد جدول زمني نشط.")}
    is_swap = any(w in t for w in ("echange", "echanger", "permute", "permuter", "swap", "switch", "بدل", "تبديل", "تبادل"))
    # Room swap between two rooms mentioned in the query
    rooms = list(db.scalars(select(m.Room)))
    mentioned_rooms = [r for r in rooms if re.search(rf"\b{re.escape(r.code.lower())}\b", t)]
    if is_swap and len(mentioned_rooms) >= 2:
        r1, r2 = mentioned_rooms[0], mentioned_rooms[1]
        s1 = next((s for s in tt.sessions if s.room_id == r1.id), None)
        s2 = next((s for s in tt.sessions if s.room_id == r2.id), None)
        if not s1 or not s2:
            return {"intent": "swap_rooms", "status": "error",
                    "message": _msg(lang, f"Séance introuvable pour {r1.code} ou {r2.code}.",
                                    f"No scheduled session found in {r1.code} or {r2.code}.",
                                    f"لم يتم العثور على حصة مبرمجة في {r1.code} أو {r2.code}.")}
        params = {"tt_id": tt.id, "s1_id": s1.id, "s2_id": s2.id, "r1_code": r1.code, "r2_code": r2.code}
        aid = pending_fn("swap_rooms", params, user.id, confirm_label[lang])
        remember_action(user.id, aid["id"])
        return {
            "intent": "swap_rooms",
            "status": "preview",
            "message": _msg(lang, f"Échanger les salles entre {s1.module.code} ({r1.code}) et {s2.module.code} ({r2.code}) ?",
                            f"Swap rooms between {s1.module.code} ({r1.code}) and {s2.module.code} ({r2.code})?",
                            f"تبديل القاعات بين حصة {s1.module.code} ({r1.code}) وحصة {s2.module.code} ({r2.code})؟"),
            "action": aid,
        }

    # Move a session (with CP-SAT / validator negotiation!)
    mods = find_modules_fn(db, t)
    secs, _ = resolve_sections_fn(db, t)
    sec_ids = {s.id for s in secs} if secs else None
    candidates = [s for s in tt.sessions
                  if (not mods or s.module_id in {md.id for md in mods})
                  and (not sec_ids or any(g.id in sec_ids for g in s.groups))]
    if not candidates:
        return {"intent": "move_session", "status": "clarify",
                "message": _msg(lang, "Précisez le module ou le groupe de la séance à déplacer (ex. ASD1 L1 G1-A mardi 10h).",
                                "Specify the module or group of the session to move (e.g. ASD1 L1 G1-A Tuesday 10am).",
                                "حدّد المقياس أو الفوج للحصة المراد نقلها (مثال: انقل حصة ASD1 L1 G1-A للثلاثاء الساعة 10)."),
                "options": []}
    target_session = candidates[0]
    day = parse_day_fn(t)
    hhmm = parse_time_fn(t)
    from ..optimizer import alternatives as alt
    from ..optimizer.engine import placements_of, problem_for_timetable
    from ..optimizer.evaluate import Placement
    p = problem_for_timetable(db, tt)
    pls = placements_of(p, tt)
    alts = alt.alternatives_for(p, pls, target_session.id, limit=5)

    if day == "FRI":
        return {"intent": "move_session", "status": "answer",
                "message": _msg(lang, "Le vendredi est férié. Choisissez un autre jour :",
                                "Friday is a holiday. Here are valid alternatives:",
                                "الجمعة عطلة دائماً. إليك البدائل الصالحة للتفاوض:")}

    # If day & time were requested, test them against all 15 hard constraints
    if day and day in p.days:
        slot_idx = 0
        if hhmm:
            for idx, sl in enumerate(p.slots):
                s_start = sl[0] if isinstance(sl, (list, tuple)) else sl.get("start", "")
                if s_start.startswith(hhmm[:2]):
                    slot_idx = idx
                    break
        new_t = p.days.index(day) * len(p.slots) + slot_idx
        idx_pl = next(i for i, pl in enumerate(pls) if pl.session_id == target_session.id)
        pl0 = pls[idx_pl]
        cand = list(pls)
        cand[idx_pl] = Placement(pl0.unit_key, pl0.occurrence, pl0.teacher_id, pl0.room_id, new_t, pl0.session_id)
        before = alt.violation_profile(p, pls)
        after = alt.violation_profile(p, cand)
        new_v = alt.introduces_violations(before, after)
        if not new_v:
            params = {"tt_id": tt.id, "session_id": target_session.id, "day": day, "slot": slot_idx,
                      "room_id": pl0.room_id, "label": f"{target_session.module.code} → {day_name_map[lang][day]}"}
            alt_params = [{"tt_id": tt.id, "session_id": target_session.id, "day": a["day"], "slot": a["slot"],
                           "room_id": a["room_id"], "label": f"{day_name_map[lang][a['day']]} {a['start']} ({a['room']})"}
                          for a in alts]
            aid = pending_fn("move_session", params, user.id, confirm_label[lang])
            remember_action(user.id, aid["id"], alt_params)
            return {
                "intent": "move_session",
                "status": "preview",
                "message": _msg(lang, f"Créneau valide ! Déplacer {target_session.module.code} vers {day_name_map[lang][day]} (créneau {slot_idx + 1}). Confirmez-vous ?",
                                f"Valid slot! Move {target_session.module.code} to {day_name_map[lang][day]} (slot {slot_idx + 1}). Confirm?",
                                f"التوقيت صالح وبدون تعارض! نقل حصة {target_session.module.code} إلى {day_name_map[lang][day]}. هل أؤكد؟ (أو اكتب 'بديل آخر' للتفاوض)"),
                "action": aid,
            }
        # Requested slot has a conflict -> Negotiate with the best conflict-free alternative!
        if alts:
            best = alts[0]
            alt_params = [{"tt_id": tt.id, "session_id": target_session.id, "day": a["day"], "slot": a["slot"],
                           "room_id": a["room_id"], "label": f"{day_name_map[lang][a['day']]} {a['start']} ({a['room']})"}
                          for a in alts]
            aid = pending_fn("move_session", alt_params[0], user.id, confirm_label[lang])
            remember_action(user.id, aid["id"], alt_params)
            return {
                "intent": "move_session",
                "status": "preview",
                "message": _msg(lang, f"Conflit détecté ({', '.join(sorted(new_v))}) le {day_name_map[lang][day]}. "
                                      f"Je vous propose l'alternative optimale : {day_name_map[lang][best['day']]} {best['start']} en {best['room']}. "
                                      f"Acceptez-vous (ou tapez 'autre' pour voir l'option suivante) ?",
                                f"Conflict detected ({', '.join(sorted(new_v))}) on {day_name_map[lang][day]}. "
                                f"Best conflict-free alternative: {day_name_map[lang][best['day']]} {best['start']} in {best['room']}. "
                                f"Accept (or type 'next' to negotiate another)?",
                                f"يوجد تعارض ({', '.join(sorted(new_v))}) يوم {day_name_map[lang][day]}. "
                                f"أقترح عليك البديل الأفضل الخالي من التعارض: {day_name_map[lang][best['day']]} الساعة {best['start']} في القاعة {best['room']}. "
                                f"هل تقبل هذا الخيار؟ (اكتب 'نعم' للتأكيد أو 'بديل آخر' للتفاوض)"),
                "action": aid,
            }
    if alts:
        best = alts[0]
        alt_params = [{"tt_id": tt.id, "session_id": target_session.id, "day": a["day"], "slot": a["slot"],
                       "room_id": a["room_id"], "label": f"{day_name_map[lang][a['day']]} {a['start']} ({a['room']})"}
                      for a in alts]
        aid = pending_fn("move_session", alt_params[0], user.id, confirm_label[lang])
        remember_action(user.id, aid["id"], alt_params)
        return {
            "intent": "move_session",
            "status": "preview",
            "message": _msg(lang, f"Meilleur créneau libre pour {target_session.module.code} : {day_name_map[lang][best['day']]} {best['start']} ({best['room']}). Confirmer ou 'autre' ?",
                            f"Best free slot for {target_session.module.code}: {day_name_map[lang][best['day']]} {best['start']} ({best['room']}). Confirm or 'next'?",
                            f"أفضل توقيت متاح لحصة {target_session.module.code}: {day_name_map[lang][best['day']]} الساعة {best['start']} ({best['room']}). هل أؤكد أم تقترح بديلاً آخر؟"),
            "action": aid,
        }
    return {"intent": "move_session", "status": "answer",
            "message": _msg(lang, "Aucun créneau libre sans conflit trouvé pour cette séance.",
                            "No conflict-free alternative slot found for this session.",
                            "لم أجد أي توقيت بديل خالٍ من التعارض لهذه الحصة.")}


def next_alternative(user_id: int, lang: str, pending_fn: Callable, confirm_label: dict) -> dict | None:
    st = get_state(user_id)
    alts = st.get("alternatives") or []
    if not alts or st["alt_idx"] + 1 >= len(alts):
        return None
    st["alt_idx"] += 1
    nxt = alts[st["alt_idx"]]
    aid = pending_fn("move_session", nxt, user_id, confirm_label[lang])
    st["last_action_id"] = aid["id"]
    return {
        "intent": "negotiate",
        "status": "preview",
        "message": _msg(lang, f"Option {st['alt_idx'] + 1}/{len(alts)} : {nxt['label']}. Cela vous convient-il ?",
                        f"Option {st['alt_idx'] + 1}/{len(alts)}: {nxt['label']}. Does this work?",
                        f"الخيار البديل {st['alt_idx'] + 1}/{len(alts)}: {nxt['label']}. هل يناسبك هذا الموعد؟"),
        "action": aid,
    }


def execute_custom_action(db: Session, kind: str, p: dict, lang: str, user) -> dict | None:
    from .audit import audit
    if kind == "add_room":
        r = m.Room(department_id=p["department_id"], code=p["code"], name=p["name"], type=p["type"], capacity=p["capacity"])
        db.add(r)
        db.flush()
        audit(db, user, "assistant_add_room", "room", r.id, {"code": r.code})
        db.commit()
        return {"intent": "confirm", "status": "done", "link": "rooms",
                "message": _msg(lang, f"Salle {r.code} créée avec succès.", f"Room {r.code} created.",
                                f"تم إنشاء القاعة {r.code} بنجاح.")}
    if kind == "update_room":
        r = db.get(m.Room, p["room_id"])
        if not r:
            return {"intent": "confirm", "status": "error", "message": "Room not found"}
        r.capacity = p["capacity"]
        r.type = p["type"]
        audit(db, user, "assistant_update_room", "room", r.id, {"capacity": r.capacity, "type": r.type})
        db.commit()
        return {"intent": "confirm", "status": "done", "link": "rooms",
                "message": _msg(lang, f"Salle {r.code} mise à jour.", f"Room {r.code} updated.",
                                f"تم تحديث القاعة {r.code} بنجاح.")}
    if kind == "delete_room":
        r = db.get(m.Room, p["room_id"])
        if r:
            audit(db, user, "assistant_delete_room", "room", r.id, {"code": r.code})
            db.delete(r)
            db.commit()
        return {"intent": "confirm", "status": "done", "link": "rooms",
                "message": _msg(lang, f"Salle {p['code']} supprimée.", f"Room {p['code']} deleted.",
                                f"تم حذف القاعة {p['code']}.")}
    if kind == "add_program":
        pr = m.Program(department_id=p["department_id"], code=p["code"], name=p["name"], cycle=p["cycle"], levels=p["levels"])
        db.add(pr)
        db.flush()
        audit(db, user, "assistant_add_program", "program", pr.id, {"code": pr.code})
        db.commit()
        return {"intent": "confirm", "status": "done", "link": "programs",
                "message": _msg(lang, f"Programme {pr.code} créé.", f"Program {pr.code} created.",
                                f"تم إنشاء البرنامج {pr.code} بنجاح.")}
    if kind == "add_teacher":
        tc = m.Teacher(department_id=p["department_id"], first_name=p["first_name"], last_name=p["last_name"],
                       email=p["email"], grade=p["grade"], authorized_levels=p["authorized_levels"])
        db.add(tc)
        db.flush()
        audit(db, user, "assistant_add_teacher", "teacher", tc.id, {"name": tc.full_name})
        db.commit()
        return {"intent": "confirm", "status": "done", "link": "teachers",
                "message": _msg(lang, f"Enseignant {tc.full_name} ajouté.", f"Teacher {tc.full_name} added.",
                                f"تمت إضافة الأستاذ {tc.full_name} بنجاح.")}
    if kind == "move_session":
        from .. import schemas as sc
        from ..routers.timetable import move_session
        move_session(p["tt_id"], p["session_id"], sc.MoveIn(day=p["day"], slot=p["slot"], room_id=p.get("room_id")), db=db, user=user)
        return {"intent": "confirm", "status": "done", "link": "results",
                "message": _msg(lang, "Séance déplacée avec succès (0 conflit).",
                                "Session moved successfully (0 conflicts).",
                                "تم نقل الحصة بنجاح دون أي تعارض.")}
    if kind == "swap_rooms":
        s1 = db.get(m.ScheduledSession, p["s1_id"])
        s2 = db.get(m.ScheduledSession, p["s2_id"])
        if not s1 or not s2:
            raise HTTPException(404, "Session not found")
        s1.room_id, s2.room_id = s2.room_id, s1.room_id
        audit(db, user, "assistant_swap_rooms", "timetable", p["tt_id"], p)
        db.commit()
        return {"intent": "confirm", "status": "done", "link": "results",
                "message": _msg(lang, f"Salles {p['r1_code']} et {p['r2_code']} échangées.",
                                f"Rooms {p['r1_code']} and {p['r2_code']} swapped.",
                                f"تم تبديل القاعتين {p['r1_code']} و {p['r2_code']} بنجاح.")}
    return None
