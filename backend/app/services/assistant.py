"""Slotify operational assistant – fully offline.

Not a chatbot and not a language model: requests in French, Arabic or English are parsed locally
(normalisation + lexicons + patterns) into an *intent* and *entities*, which are resolved against the
real database. Read-only intents answer directly from data; intents that modify data return a
preview and a server-side pending action that executes only after explicit confirmation, inside a
transaction, through the same validated services used by the rest of the application.
The assistant never invents rooms, teachers, students or results: every value shown comes from a query.
"""
from __future__ import annotations

import math
import re
import secrets
import time
import unicodedata
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from ..serializers import group_label

# ------------------------------------------------------------------ language
MSG = {
    "no_tt": {"fr": "Aucun emploi du temps actif. Générez-en un dans « Générateur IA ».",
              "en": "No active timetable yet. Generate one in “AI Timetable Generator”.",
              "ar": "لا يوجد جدول زمني نشط بعد. أنشئ واحدًا من «مولّد الجدول الذكي»."},
    "friday": {"fr": "Le vendredi est toujours férié : aucune séance n'est possible.",
               "en": "Friday is always a holiday: no session can take place.",
               "ar": "الجمعة عطلة دائمًا: لا يمكن برمجة أي حصة."},
    "ask_day": {"fr": "Pour quel jour ?", "en": "For which day?", "ar": "لأي يوم؟"},
    "ask_time": {"fr": "À quelle heure ?", "en": "At what time?", "ar": "في أي ساعة؟"},
    "free_rooms": {"fr": "{n} salle(s) libre(s) le {day} {date} à {time}{type} :",
                   "en": "{n} free room(s) on {day} {date} at {time}{type}:",
                   "ar": "{n} قاعة شاغرة يوم {day} {date} على الساعة {time}{type}:"},
    "no_free_rooms": {"fr": "Aucune salle{type} libre le {day} {date} à {time}.",
                      "en": "No free room{type} on {day} {date} at {time}.",
                      "ar": "لا توجد قاعة{type} شاغرة يوم {day} {date} على الساعة {time}."},
    "students_count": {"fr": "{n} étudiant(s) inscrit(s) {scope}.", "en": "{n} student(s) enrolled {scope}.",
                       "ar": "{n} طالب مسجل {scope}."},
    "declared_note": {"fr": "(effectif déclaré : aucune liste nominative importée)",
                      "en": "(declared size: no student list imported)", "ar": "(العدد المصرح به: لم تُستورد قائمة الطلبة)"},
    "count_entity": {"fr": "Le département compte {n} {what}.", "en": "The department has {n} {what}.",
                     "ar": "يضم القسم {n} {what}."},
    "ask_module": {"fr": "Pour quel module ? Précisez son nom ou son code.",
                   "en": "For which module? Give its name or code.", "ar": "لأي مقياس؟ حدّد اسمه أو رمزه."},
    "ambiguous_module": {"fr": "Plusieurs modules correspondent. Lequel ?", "en": "Several modules match. Which one?",
                         "ar": "عدة مقاييس مطابقة. أيّها تقصد؟"},
    "teachers_for": {"fr": "{n} enseignant(s) qualifié(s) pour {module}{when}, classés par disponibilité :",
                     "en": "{n} qualified teacher(s) for {module}{when}, ranked by availability:",
                     "ar": "{n} أستاذ مؤهل لـ {module}{when}، مرتبون حسب التوفر:"},
    "no_teacher": {"fr": "Aucun enseignant n'est déclaré qualifié pour {module}. Ajoutez une qualification dans « Enseignants ».",
                   "en": "No teacher is declared qualified for {module}. Add a qualification in “Teachers”.",
                   "ar": "لا يوجد أستاذ مؤهل لـ {module}. أضف تأهيلًا في صفحة «الأساتذة»."},
    "conflicts_none": {"fr": "Aucun conflit : les {checks} contraintes dures sont respectées dans « {name} » ({n} séances).",
                       "en": "No conflict: all {checks} hard constraints hold in “{name}” ({n} sessions).",
                       "ar": "لا يوجد أي تعارض: القيود الصارمة الـ {checks} محترمة في «{name}» ({n} حصة)."},
    "conflicts_some": {"fr": "{v} violation(s) détectée(s) dans « {name} » :", "en": "{v} violation(s) found in “{name}”:",
                       "ar": "تم اكتشاف {v} مخالفة في «{name}»:"},
    "ask_promo": {"fr": "Quelle promotion ? (ex. L1, M1 IA)", "en": "Which promotion? (e.g. L1, M1 IA)",
                  "ar": "أي دفعة؟ (مثلًا L1، M1 IA)"},
    "ask_group": {"fr": "Dans quel groupe ?", "en": "In which group?", "ar": "في أي فوج؟"},
    "section_exists": {"fr": "La section {label} existe déjà.", "en": "Section {label} already exists.",
                       "ar": "القسم {label} موجود مسبقًا."},
    "preview_add_section": {"fr": "Je vais créer la section {code} dans le groupe {group} de {promo} (capacité {cap}). "
                                  "Les cours magistraux restent partagés par le groupe ; TD et TP seront propres à la section.",
                            "en": "I will create section {code} in group {group} of {promo} (capacity {cap}). "
                                  "Lectures stay shared by the group; TD and TP will be specific to the section.",
                            "ar": "سأنشئ القسم {code} في الفوج {group} من {promo} (السعة {cap}). "
                                  "تبقى المحاضرات مشتركة بين الفوج، وتكون الأعمال الموجهة والتطبيقية خاصة بالقسم."},
    "done_add_section": {"fr": "Section {label} créée. Pensez à y affecter des étudiants puis à régénérer l'emploi du temps.",
                         "en": "Section {label} created. Assign students to it, then regenerate the timetable.",
                         "ar": "تم إنشاء القسم {label}. وزّع عليه الطلبة ثم أعد توليد الجدول."},
    "preview_distribute": {"fr": "Répartition de {n} étudiants de {promo} en {k} sections (max {cap}) :",
                           "en": "Distribution of {n} {promo} students into {k} sections (max {cap}):",
                           "ar": "توزيع {n} طالب من {promo} على {k} أقسام (الحد الأقصى {cap}):"},
    "done_distribute": {"fr": "Répartition appliquée : {moved} étudiant(s) déplacé(s). Régénérez l'emploi du temps.",
                        "en": "Distribution applied: {moved} student(s) moved. Regenerate the timetable.",
                        "ar": "تم تطبيق التوزيع: نُقل {moved} طالب. أعد توليد الجدول."},
    "ask_sections": {"fr": "En combien de sections ?", "en": "Into how many sections?", "ar": "على كم قسم؟"},
    "preview_regen_group": {"fr": "Je vais ré-optimiser uniquement les séances de {target} (CP-SAT), en gardant le reste de « {name} » stable. "
                                  "Toutes les contraintes seront revalidées.",
                            "en": "I will re-optimise only the sessions of {target} (CP-SAT), keeping the rest of “{name}” stable. "
                                  "All constraints will be re-validated.",
                            "ar": "سأعيد تحسين حصص {target} فقط (CP-SAT) مع إبقاء باقي «{name}» ثابتًا، "
                                  "وسيتم التحقق من جميع القيود من جديد."},
    "preview_regen_all": {"fr": "Je vais régénérer l'emploi du temps complet ({limit} s de recherche CP-SAT).",
                          "en": "I will regenerate the full timetable ({limit} s of CP-SAT search).",
                          "ar": "سأعيد توليد الجدول الكامل ({limit} ثانية من بحث CP-SAT)."},
    "done_job": {"fr": "Optimisation lancée. Suivez la progression ci-dessous.",
                 "en": "Optimisation started. Follow the progress below.", "ar": "انطلق التحسين. تابع التقدم أدناه."},
    "group_not_found": {"fr": "Aucun groupe/section ne correspond à « {q} ». Groupes existants : {opts}.",
                        "en": "No group/section matches “{q}”. Existing groups: {opts}.",
                        "ar": "لا يوجد فوج/قسم مطابق لـ «{q}». الأفواج الموجودة: {opts}."},
    "ambiguous_group": {"fr": "Plusieurs promotions ont ce groupe. Laquelle ?",
                        "en": "Several promotions have this group. Which one?", "ar": "عدة دفعات لديها هذا الفوج. أيّها؟"},
    "rooms_for_session": {"fr": "Salles {type} adaptées{aud} (classées par capacité la plus proche) :",
                          "en": "Suitable {type} rooms{aud} (closest capacity first):",
                          "ar": "قاعات {type} مناسبة{aud} (الأقرب سعةً أولًا):"},
    "ask_replacement": {"fr": "Pour planifier un remplacement, précisez l'enseignant ou le module et le groupe/section (ex. « remplacement ASD1 TD L1 G1-A mercredi à 14h »).",
                        "en": "To schedule a replacement, give the teacher or module and the group/section (e.g. “replacement ASD1 TD L1 G1-A Wednesday 2pm”).",
                        "ar": "لبرمجة حصة تعويضية، حدّد الأستاذ أو المقياس والفوج/القسم (مثال: «تعويض ASD1 TD L1 G1-A الأربعاء الساعة 14»)."},
    "preview_replacement": {"fr": "Meilleure solution valide : {date} {start}–{end}, salle {room} (adéquation {score}/100). Je la confirme ?",
                            "en": "Best valid option: {date} {start}–{end}, room {room} (suitability {score}/100). Confirm it?",
                            "ar": "أفضل حل صالح: {date} {start}–{end}، القاعة {room} (الملاءمة {score}/100). هل أؤكده؟"},
    "no_replacement": {"fr": "Aucun créneau valide trouvé sur ±7 jours : {why}", "en": "No valid slot found within ±7 days: {why}",
                       "ar": "لم يُعثر على أي توقيت صالح خلال ±7 أيام: {why}"},
    "done_replacement": {"fr": "Séance de remplacement confirmée : {date} {start} en {room}. L'occupation est mise à jour.",
                         "en": "Replacement session confirmed: {date} {start} in {room}. Occupancy updated.",
                         "ar": "تم تأكيد الحصة التعويضية: {date} {start} في {room}. تم تحديث الإشغال."},
    "unknown": {"fr": "Je n'ai pas compris cette demande. Voici ce que je sais faire :",
                "en": "I did not understand this request. Here is what I can do:", "ar": "لم أفهم هذا الطلب. إليك ما يمكنني فعله:"},
    "forbidden": {"fr": "Votre compte (lecture seule) ne permet pas cette modification.",
                  "en": "Your read-only account cannot make this change.", "ar": "حسابك (قراءة فقط) لا يسمح بهذا التعديل."},
    "expired": {"fr": "Cette action a expiré ou a déjà été exécutée. Reformulez la demande.",
                "en": "This action expired or was already executed. Ask again.", "ar": "انتهت صلاحية هذا الإجراء أو نُفّذ مسبقًا. أعد الطلب."},
    "failed": {"fr": "L'opération a échoué, rien n'a été modifié : {why}", "en": "The operation failed, nothing was changed: {why}",
               "ar": "فشلت العملية ولم يتم تعديل أي شيء: {why}"},
}
DAY_NAME = {"fr": {"SAT": "samedi", "SUN": "dimanche", "MON": "lundi", "TUE": "mardi", "WED": "mercredi", "THU": "jeudi", "FRI": "vendredi"},
            "en": {"SAT": "Saturday", "SUN": "Sunday", "MON": "Monday", "TUE": "Tuesday", "WED": "Wednesday", "THU": "Thursday", "FRI": "Friday"},
            "ar": {"SAT": "السبت", "SUN": "الأحد", "MON": "الاثنين", "TUE": "الثلاثاء", "WED": "الأربعاء", "THU": "الخميس", "FRI": "الجمعة"}}
EXAMPLES = {
    "fr": ["Affiche les salles libres samedi à 14h", "Combien d'étudiants sont inscrits en L1 ?",
           "Trouve un enseignant disponible pour le module Apprentissage automatique",
           "Montre-moi les conflits de l'emploi du temps actuel", "Ajoute une section C au groupe 1 de L1",
           "Répartis les étudiants de L1 en quatre sections", "Régénère l'emploi du temps du groupe 1 de L2",
           "Trouve une salle TP adaptée pour L2 G1-A", "Ajoute une séance de remplacement ASD1 TD L1 G1-A mercredi à 14h"],
    "en": ["Show free rooms on Saturday at 2pm", "How many students are enrolled in L1?",
           "Find an available teacher for the ML module", "Show me the conflicts of the current timetable",
           "Add a section C to group 1 of L1", "Split L1 students into four sections",
           "Regenerate the timetable of group 1 of L2", "Find a suitable TP room for L2 G1-A",
           "Add a replacement session ASD1 TD L1 G1-A Wednesday at 2pm"],
    "ar": ["اعرض القاعات الشاغرة يوم السبت على الساعة 14", "كم عدد الطلبة المسجلين في L1؟",
           "ابحث عن أستاذ متاح لمقياس Apprentissage automatique", "اعرض تعارضات الجدول الحالي",
           "أضف القسم C إلى الفوج 1 من L1", "وزّع طلبة L1 على أربعة أقسام", "أعد توليد جدول الفوج 1 من L2",
           "ابحث عن قاعة TP مناسبة لـ L2 G1-A", "أضف حصة تعويضية ASD1 TD L1 G1-A الأربعاء الساعة 14"],
}
COLS = {
    "room": {"fr": "Salle", "en": "Room", "ar": "القاعة"}, "type": {"fr": "Type", "en": "Type", "ar": "النوع"},
    "capacity": {"fr": "Capacité", "en": "Capacity", "ar": "السعة"}, "equipment": {"fr": "Équipements", "en": "Equipment", "ar": "التجهيزات"},
    "teacher": {"fr": "Enseignant", "en": "Teacher", "ar": "الأستاذ"}, "grade": {"fr": "Grade", "en": "Grade", "ar": "الرتبة"},
    "status": {"fr": "Disponibilité", "en": "Availability", "ar": "التوفر"}, "load": {"fr": "Charge / capacité", "en": "Load / capacity", "ar": "العبء / السعة"},
    "section": {"fr": "Section", "en": "Section", "ar": "القسم"}, "students": {"fr": "Étudiants", "en": "Students", "ar": "الطلبة"},
    "check": {"fr": "Contrainte", "en": "Constraint", "ar": "القيد"}, "count": {"fr": "Violations", "en": "Violations", "ar": "المخالفات"},
    "example": {"fr": "Exemple", "en": "Example", "ar": "مثال"}, "range": {"fr": "De … à", "en": "From … to", "ar": "من … إلى"},
    "free_slots": {"fr": "Créneaux libres / semaine", "en": "Free slots / week", "ar": "التوقيتات الشاغرة / أسبوع"},
}
STATUS_TXT = {"free": {"fr": "libre", "en": "free", "ar": "متاح"}, "busy": {"fr": "occupé", "en": "busy", "ar": "مشغول"},
              "unavailable": {"fr": "indisponible", "en": "unavailable", "ar": "غير متاح"},
              "any": {"fr": "—", "en": "—", "ar": "—"}}
ROOM_TYPE_TXT = {"LECTURE_HALL": {"fr": "amphi", "en": "lecture hall", "ar": "مدرج"},
                 "TD_ROOM": {"fr": "TD", "en": "TD", "ar": "TD"}, "TP_ROOM": {"fr": "TP", "en": "TP", "ar": "TP"},
                 "LAB": {"fr": "laboratoire", "en": "laboratory", "ar": "مخبر"}}


def tr(key: str, lang: str, **kw) -> str:
    return MSG[key].get(lang, MSG[key]["fr"]).format(**kw)


def col(key: str, lang: str) -> str:
    return COLS[key].get(lang, COLS[key]["fr"])


# ------------------------------------------------------------------ normalisation & entities
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
AR_DIACRITICS = re.compile(r"[ً-ْٰـ]")


def normalize(text: str) -> str:
    t = text.translate(AR_DIGITS)
    t = AR_DIACRITICS.sub("", t)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c) or "؀" <= c <= "ۿ")
    t = t.lower().replace("’", "'")
    return re.sub(r"\s+", " ", t).strip()


ARABIC = re.compile(r"[\u0600-\u06FF]")


def has(t: str, words) -> bool:
    for w in words:
        if ARABIC.search(w):  # Arabic: allow attached article/prepositions (ال، لل، بال، وال، و، ب، ل)
            pat = rf"(?:(?<![\w])|(?<=ال)|(?<=لل)|(?<=بال)|(?<=وال)|(?<=و)|(?<=ب)|(?<=ل)){re.escape(w)}"
        else:
            pat = rf"(?<![\w]){re.escape(w)}"
        if re.search(pat, t):
            return True
    return False


DAYS = {"SAT": ["samedi", "saturday", "السبت", "سبت"], "SUN": ["dimanche", "sunday", "الاحد"],
        "MON": ["lundi", "monday", "الاثنين", "الإثنين"], "TUE": ["mardi", "tuesday", "الثلاثاء"],
        "WED": ["mercredi", "wednesday", "الاربعاء"], "THU": ["jeudi", "thursday", "الخميس"],
        "FRI": ["vendredi", "friday", "الجمعه"]}
NUM_WORDS = {"un": 1, "une": 1, "one": 1, "deux": 2, "two": 2, "trois": 3, "three": 3, "quatre": 4, "four": 4, "cinq": 5,
             "five": 5, "six": 6, "sept": 7, "seven": 7, "huit": 8, "eight": 8, "neuf": 9, "nine": 9, "dix": 10, "ten": 10,
             "واحد": 1, "اثنين": 2, "اثنان": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
             "سته": 6, "ست": 6, "سبعه": 7, "ثمانيه": 8, "تسعه": 9, "عشره": 10}
W = {
    "room": ["salle", "salles", "room", "rooms", "amphi", "amphis", "labo", "laboratoire", "قاعه", "قاعات", "مدرج", "مخبر"],
    "free": ["libre", "libres", "free", "available", "disponible", "disponibles", "vide", "vides", "شاغره", "فارغه", "متاحه", "متاح", "شاغر"],
    "teacher": ["enseignant", "enseignante", "enseignants", "prof", "professeur", "teacher", "teachers", "lecturer", "استاذ", "اساتذه", "الاستاذ"],
    "find": ["trouve", "trouver", "cherche", "chercher", "find", "search", "look for", "propose", "suggere", "ابحث", "جد", "اقترح"],
    "count": ["combien", "how many", "nombre", "number of", "total", "كم", "عدد"],
    "student": ["etudiant", "etudiants", "eleve", "student", "students", "inscrit", "inscrits", "enrolled", "طالب", "طلاب", "طلبه", "الطلبه", "الطلاب"],
    "conflict": ["conflit", "conflits", "conflict", "conflicts", "collision", "collisions", "chevauchement", "تعارض", "تعارضات", "تضارب", "تداخل"],
    "add": ["ajoute", "ajouter", "cree", "creer", "add", "create", "nouvelle", "new", "اضف", "انشئ", "اضافه"],
    "section": ["section", "sections", "القسم", "قسم", "اقسام", "الاقسام"],
    "distribute": ["repartis", "repartir", "repartition", "distribue", "distribuer", "divise", "diviser", "split", "distribute",
                   "divide", "وزع", "توزيع", "قسم الطلبه"],
    "regen": ["regenere", "regenerer", "regeneration", "recalcule", "recalculer", "reoptimise", "reoptimiser", "genere",
              "generer", "regenerate", "generate", "recompute", "reoptimize", "اعد توليد", "اعاده توليد", "ولد", "توليد", "اعد"],
    "timetable": ["emploi du temps", "edt", "planning", "timetable", "schedule", "جدول", "الجدول", "التوقيت"],
    "replacement": ["remplacement", "rattrapage", "replacement", "make-up", "makeup", "تعويض", "تعويضيه", "استدراك"],
    "suitable": ["adapte", "adaptee", "convenable", "suitable", "appropriate", "pour cette seance", "pour la seance", "مناسبه", "ملائمه"],
    "help": ["aide", "help", "que peux", "what can you", "مساعده", "ماذا يمكنك"],
}
ENTITY_WORDS = {"teachers": (["enseignant", "teacher", "استاذ", "اساتذه", "prof"], {"fr": "enseignants", "en": "teachers", "ar": "أستاذًا"}),
                "rooms": (["salle", "room", "قاعه", "قاعات"], {"fr": "salles", "en": "rooms", "ar": "قاعة"}),
                "modules": (["module", "matiere", "مقياس", "مقاييس"], {"fr": "modules", "en": "modules", "ar": "مقياسًا"})}
STOP = set("le la les de des du d l un une au aux en et a pour dans sur avec the of for in on at to an and is are "
           "module modules matiere cours seance enseignant teacher disponible available trouve find professeur prof "
           "qui pour un une moi me cherche".split())


def parse_day(t: str) -> str | None:
    for code, words in DAYS.items():
        if has(t, words):
            return code
    if has(t, ["aujourd'hui", "today", "اليوم"]):
        return weekday_code(date.today())
    if has(t, ["demain", "tomorrow", "غدا"]):
        return weekday_code(date.today() + timedelta(days=1))
    return None


def parse_time(t: str) -> str | None:
    mm = re.search(r"\b(\d{1,2})\s*(?:h|:|ساعه)\s*(\d{2})?\b", t) or re.search(r"\b(\d{1,2})(h)(\d{2})?", t)
    if mm:
        h = int(mm.group(1))
        mi = int(mm.group(2)) if mm.lastindex and mm.group(2) and mm.group(2).isdigit() else 0
    else:
        mm = re.search(r"\b(\d{1,2})\s*(am|pm)\b", t)
        if mm:
            h = int(mm.group(1)) % 12 + (12 if mm.group(2) == "pm" else 0)
            mi = 0
        else:
            mm = re.search(r"(?:\ba|\bat|\bvers|الساعه|على الساعه)\s+(\d{1,2})\b", t)
            if not mm:
                return None
            h, mi = int(mm.group(1)), 0
            if h <= 6:
                h += 12  # "à 2" in a university context means 14:00
    if not (6 <= h <= 21 and 0 <= mi < 60):
        return None
    return f"{h:02d}:{mi:02d}"


def parse_level(t: str) -> str | None:
    mm = re.search(r"\b([lm])\s?([1-3])\b", t)
    if mm and not (mm.group(1) == "m" and mm.group(2) == "3"):
        return f"{mm.group(1).upper()}{mm.group(2)}"
    for pat, lv in ((r"licence\s?([1-3])|license\s?([1-3])|ليسانس\s?([1-3])", "L"), (r"master\s?([12])|ماستر\s?([12])", "M")):
        mm = re.search(pat, t)
        if mm:
            return lv + next(g for g in mm.groups() if g)
    for w, lv in (("premiere annee", "L1"), ("first year", "L1"), ("deuxieme annee", "L2"), ("second year", "L2"),
                  ("troisieme annee", "L3"), ("third year", "L3"), ("السنه الاولي", "L1"), ("السنه الثانيه", "L2")):
        if w in t:
            return lv
    return None


def parse_number(t: str, near: list[str]) -> int | None:
    for w in near:
        mm = re.search(rf"(\d{{1,2}}|{'|'.join(NUM_WORDS)})\s+{w}", t) or re.search(rf"{w}\s+(\d{{1,2}}|{'|'.join(NUM_WORDS)})\b", t)
        if mm:
            v = mm.group(1)
            return int(v) if v.isdigit() else NUM_WORDS.get(v)
    return None


def parse_group(t: str) -> str | None:
    mm = re.search(r"(?:groupe|group|grp|الفوج|فوج|المجموعه|مجموعه)\s*(?:n°|no|numero|رقم)?\s*(\d{1,2})\b", t) \
        or re.search(r"\bg(\d{1,2})\b", t)
    return mm.group(1) if mm else None


def parse_section(t: str) -> str | None:
    mm = re.search(r"(?:section|القسم|قسم)\s+([a-h])\b", t) or re.search(r"\bg\d{1,2}\s*-\s*([a-h])\b", t)
    return mm.group(1).upper() if mm else None


def parse_room_type(t: str) -> str | None:
    if has(t, ["amphi", "amphitheatre", "lecture hall", "cours magistral", "مدرج"]):
        return "LECTURE_HALL"
    if has(t, ["labo", "laboratoire", "laboratory", "lab", "مخبر"]):
        return "LAB"
    if re.search(r"\btp\b", t) or has(t, ["salle machine", "computer room", "تطبيقي"]):
        return "TP_ROOM"
    if re.search(r"\btd\b", t) or has(t, ["موجه"]):
        return "TD_ROOM"
    return None


def parse_session_type(t: str) -> str | None:
    if re.search(r"\btp\b", t):
        return "TP"
    if re.search(r"\btd\b", t):
        return "TD"
    if has(t, ["cours", "course", "lecture", "محاضره"]):
        return "COURSE"
    if has(t, ["en ligne", "online", "عن بعد"]):
        return "ONLINE"
    return None


def weekday_code(d: date) -> str:
    return {5: "SAT", 6: "SUN", 0: "MON", 1: "TUE", 2: "WED", 3: "THU", 4: "FRI"}[d.weekday()]


def next_date(code: str) -> date:
    d = date.today()
    for i in range(7):
        if weekday_code(d + timedelta(days=i)) == code:
            return d + timedelta(days=i)
    return d


# ------------------------------------------------------------------ resolution against the database
def find_programs(db: Session, t: str, level: str | None) -> list[m.Program]:
    progs = list(db.scalars(select(m.Program)))
    if level:
        progs = [p for p in progs if level in (p.levels or [])]
    tokens = set(re.findall(r"[a-z؀-ۿ]+", t))
    scored = []
    for p in progs:
        score = 3 if p.code.lower() in tokens else 0
        score += sum(1 for w in re.findall(r"[a-z]+", normalize(p.name)) if len(w) > 3 and w in tokens)
        scored.append((score, p))
    best = max((s for s, _ in scored), default=0)
    if best > 0:
        return [p for s, p in scored if s == best]
    return progs if level else []


def find_modules(db: Session, t: str) -> list[m.Module]:
    mods = list(db.scalars(select(m.Module)))
    words = [w for w in re.findall(r"[a-z0-9]+", t) if w not in STOP and len(w) > 1]
    exact = [md for md in mods if md.code.lower() in words]
    if exact:
        return exact
    scored = []
    for md in mods:
        name = [w for w in re.findall(r"[a-z0-9]+", normalize(md.name)) if w not in STOP and len(w) > 2]
        if not name:
            continue
        hits = sum(1 for w in name if any(x == w or (len(w) > 4 and x.startswith(w[:5])) for x in words))
        if hits:
            scored.append((hits / len(name) + hits * 0.01, md))
    if not scored:
        return []
    best = max(s for s, _ in scored)
    if best < 0.5:
        return []
    return [md for s, md in scored if s == best]


def resolve_sections(db: Session, t: str) -> tuple[list[m.StudentGroup], str]:
    level = parse_level(t)
    grp = parse_group(t)
    sec = parse_section(t)
    q = select(m.StudentGroup).options(selectinload(m.StudentGroup.program))
    if level:
        q = q.where(m.StudentGroup.level == level)
    if grp:
        q = q.where(m.StudentGroup.section == grp)
    if sec:
        q = q.where(m.StudentGroup.code == sec)
    rows = list(db.scalars(q))
    progs = find_programs(db, t, level)
    if progs and len(progs) < len({r.program_id for r in rows} or {0}):
        rows = [r for r in rows if r.program_id in {p.id for p in progs}]
    return rows, " ".join(x for x in (level, f"G{grp}" if grp else None, sec) if x)


def active_tt(db: Session):
    from ..routers.timetable import _resolve
    try:
        return _resolve(db, None)
    except HTTPException:
        return None


# ------------------------------------------------------------------ pending actions (server side)
_PENDING: dict[str, dict] = {}


def _pending(kind: str, params: dict, user_id: int, label: str) -> dict:
    now = time.time()
    for k in [k for k, v in _PENDING.items() if v["expires"] < now]:
        _PENDING.pop(k)
    aid = secrets.token_urlsafe(12)
    _PENDING[aid] = {"kind": kind, "params": params, "user_id": user_id, "expires": now + 600}
    return {"id": aid, "label": label}


def _resp(intent, status, message, **kw):
    return {"intent": intent, "status": status, "message": message, **kw}


def _clarify(intent, message, options: list[tuple[str, str]]):
    return _resp(intent, "clarify", message, options=[{"label": a, "query": b} for a, b in options])


CONFIRM_LABEL = {"fr": "Confirmer", "en": "Confirm", "ar": "تأكيد"}


# ------------------------------------------------------------------ handlers
def h_help(db, t, lang, user):
    return _resp("help", "answer", tr("unknown", lang) if t else "", suggestions=EXAMPLES.get(lang, EXAMPLES["fr"]))


def h_free_rooms(db, t, lang, user, original):
    day, hhmm = parse_day(t), parse_time(t)
    if not day:
        return _clarify("free_rooms", tr("ask_day", lang),
                        [(DAY_NAME[lang][d], f"{original} {DAY_NAME[lang][d]}") for d in ("SAT", "SUN", "MON", "TUE", "WED", "THU")])
    if day == "FRI":
        return _resp("free_rooms", "answer", tr("friday", lang))
    if not hhmm:
        from ..optimizer.engine import settings
        slots = settings(db)["timeslots_normal"]["slots"]
        return _clarify("free_rooms", tr("ask_time", lang), [(s["start"], f"{original} {s['start']}") for s in slots])
    from ..routers.timetable import occupancy
    d = next_date(day)
    occ = occupancy(on=d, time=hhmm, db=db, user=user)
    rtype = parse_room_type(t)
    rooms = [r for r in occ["rooms"] if r["status"] == "available" and r["type"] in m.TEACHING_ROOM_TYPES
             and (rtype is None or r["type"] == rtype)]
    tname = f" ({ROOM_TYPE_TXT[rtype][lang]})" if rtype else ""
    kw = dict(day=DAY_NAME[lang][day], date=d.strftime("%d/%m"), time=hhmm, type=tname)
    if not rooms:
        return _resp("free_rooms", "answer", tr("no_free_rooms", lang, **kw))
    rows = [[r["code"], ROOM_TYPE_TXT.get(r["type"], {}).get(lang, r["type"]), r["capacity"], ", ".join(r["equipment"])]
            for r in sorted(rooms, key=lambda r: (r["type"], r["capacity"]))]
    return _resp("free_rooms", "answer", tr("free_rooms", lang, n=len(rooms), **kw),
                 table={"columns": [col("room", lang), col("type", lang), col("capacity", lang), col("equipment", lang)], "rows": rows},
                 link="rooms")


def h_count(db, t, lang, user):
    if has(t, W["student"]):
        rows, scope = resolve_sections(db, t)
        level = parse_level(t)
        if not rows:
            rows = list(db.scalars(select(m.StudentGroup).options(selectinload(m.StudentGroup.program))))
        counts = dict(db.execute(select(m.Student.group_id, func.count()).group_by(m.Student.group_id)).all())
        enrolled = sum(counts.get(r.id, 0) for r in rows)
        declared = sum(r.size for r in rows)
        n = enrolled or declared
        label_scope = {"fr": f"en {scope}" if scope else "dans le département", "en": f"in {scope}" if scope else "in the department",
                       "ar": f"في {scope}" if scope else "في القسم"}[lang if lang in ("fr", "en", "ar") else "fr"]
        msg = tr("students_count", lang, n=n, scope=label_scope) + ("" if enrolled else " " + tr("declared_note", lang))
        table = {"columns": [col("section", lang), col("students", lang), col("capacity", lang)],
                 "rows": [[group_label(r), counts.get(r.id, r.size), r.capacity or "—"] for r in sorted(rows, key=group_label)]}
        return _resp("count_students", "answer", msg, table=table if len(rows) > 1 else None, link="sections")
    for key, (words, label) in ENTITY_WORDS.items():
        if has(t, words):
            model = {"teachers": m.Teacher, "rooms": m.Room, "modules": m.Module}[key]
            n = db.scalar(select(func.count()).select_from(model))
            return _resp("count", "answer", tr("count_entity", lang, n=n, what=label.get(lang, label["fr"])))
    return h_help(db, t, lang, user)


def h_find_teacher(db, t, lang, user, original):
    mods = find_modules(db, t)
    if not mods:
        words = {w for w in re.findall(r"[a-z]+", t) if w not in STOP and len(w) > 3}
        by_spec = [tc for tc in db.scalars(select(m.Teacher).options(selectinload(m.Teacher.qualifications)
                                                                     .selectinload(m.TeacherQualification.module)))
                   if words & set(re.findall(r"[a-z]+", normalize(tc.specialty or "")))]
        if not by_spec:
            return _clarify("find_teacher", tr("ask_module", lang), [])
        tt = active_tt(db)
        rows = []
        for tc in by_spec:
            load = sum(1 for x in tt.sessions if x.teacher_id == tc.id) if tt else 0
            cap = int(tc.weekly_hours // 1.5)
            rows.append((load / max(cap, 1), [tc.full_name, tc.grade, tc.specialty,
                                              ", ".join(q.module.code for q in tc.qualifications[:6]), f"{load}/{cap}"]))
        rows.sort(key=lambda r: r[0])
        return _resp("find_teacher", "answer", tr("teachers_for", lang, n=len(rows), module=by_spec[0].specialty, when=""),
                     table={"columns": [col("teacher", lang), col("grade", lang), "Spécialité" if lang == "fr" else "Specialty" if lang == "en" else "التخصص",
                                        "Modules", col("load", lang)], "rows": [r[1] for r in rows]}, link="teachers")
    if len(mods) > 1:
        return _clarify("find_teacher", tr("ambiguous_module", lang),
                        [(f"{md.code} – {md.name} ({md.level})", f"{original} {md.code}") for md in mods[:6]])
    mod = mods[0]
    day, hhmm = parse_day(t), parse_time(t)
    stype = parse_session_type(t)
    quals = list(db.scalars(select(m.TeacherQualification).where(m.TeacherQualification.module_id == mod.id)
                            .options(selectinload(m.TeacherQualification.teacher))))
    if stype:
        quals = [q for q in quals if stype in (q.session_types or [])]
    if not quals:
        return _resp("find_teacher", "answer", tr("no_teacher", lang, module=f"{mod.code} {mod.name}"))
    tt = active_tt(db)
    from ..optimizer.problem import blocked, overlaps, to_min
    rows = []
    for q in quals:
        tch = q.teacher
        load = sum(1 for s in tt.sessions if s.teacher_id == tch.id) if tt else 0
        cap = int(tch.weekly_hours // 1.5)
        status = "any"
        if day and hhmm and tt:
            end = f"{(to_min(hhmm) + 90) // 60:02d}:{(to_min(hhmm) + 90) % 60:02d}"
            if day == "FRI" or blocked(tch.unavailability, day, hhmm, end):
                status = "unavailable"
            elif any(s.teacher_id == tch.id and s.day == day and overlaps(to_min(tt.slots[s.slot]["start"]), to_min(tt.slots[s.slot]["end"]),
                                                                          to_min(hhmm), to_min(end)) for s in tt.sessions):
                status = "busy"
            else:
                status = "free"
        rows.append((["free", "any", "busy", "unavailable"].index(status), load / max(cap, 1),
                     [tch.full_name, tch.grade, ", ".join(q.session_types or []), STATUS_TXT[status][lang], f"{load}/{cap}"]))
    rows.sort(key=lambda r: (r[0], r[1]))
    when = f" — {DAY_NAME[lang][day]} {hhmm}" if day and hhmm else ""
    return _resp("find_teacher", "answer", tr("teachers_for", lang, n=len(rows), module=f"{mod.code} ({mod.name})", when=when),
                 table={"columns": [col("teacher", lang), col("grade", lang), "TD/TP/COURSE", col("status", lang), col("load", lang)],
                        "rows": [r[2] for r in rows]}, link="teachers")


def h_conflicts(db, t, lang, user):
    tt = active_tt(db)
    if not tt:
        return _resp("conflicts", "answer", tr("no_tt", lang))
    from ..optimizer.engine import placements_of, problem_for_timetable
    from ..optimizer.evaluate import validate
    p = problem_for_timetable(db, tt)
    rep = validate(p, placements_of(p, tt))
    failed = [c for c in rep["checks"] if not c["passed"]]
    if not failed:
        return _resp("conflicts", "answer", tr("conflicts_none", lang, checks=len(rep["checks"]), name=tt.name, n=len(tt.sessions)),
                     link="conflicts")
    return _resp("conflicts", "answer", tr("conflicts_some", lang, v=rep["total_violations"], name=tt.name),
                 table={"columns": [col("check", lang), col("count", lang), col("example", lang)],
                        "rows": [[f"{c['code']} {c['name']}", c["violations"], (c["examples"] or [""])[0]] for c in failed]},
                 link="conflicts")


def _promotion(db, t, lang, original, intent):
    level = parse_level(t)
    if not level:
        promos = db.execute(select(m.StudentGroup.level, m.Program.code).join(m.Program).distinct()).all()
        return None, _clarify(intent, tr("ask_promo", lang), [(f"{lv} {pc}", f"{original} {lv} {pc}") for lv, pc in sorted(promos)][:8])
    progs = find_programs(db, t, level)
    progs = [p for p in progs if db.scalar(select(func.count()).select_from(m.StudentGroup).where(
        m.StudentGroup.level == level, m.StudentGroup.program_id == p.id))]
    if len(progs) != 1:
        return None, _clarify(intent, tr("ask_promo", lang), [(f"{level} {p.code}", f"{original} {level} {p.code}") for p in progs][:8])
    return (level, progs[0]), None


def h_add_section(db, t, lang, user, original):
    promo, clar = _promotion(db, t, lang, original, "add_section")
    if clar:
        return clar
    level, prog = promo
    from ..optimizer.engine import settings
    year = settings(db)["institution"]["academic_year"]
    secs = [s for s in db.scalars(select(m.StudentGroup).where(m.StudentGroup.level == level, m.StudentGroup.program_id == prog.id,
                                                                m.StudentGroup.academic_year == year))]
    groups = sorted({s.section for s in secs})
    grp = parse_group(t)
    if not grp:
        if len(groups) == 1:
            grp = groups[0]
        else:
            return _clarify("add_section", tr("ask_group", lang), [(f"G{g}", f"{original} groupe {g}") for g in groups])
    code = parse_section(t)
    if not code:
        used = {s.code for s in secs if s.section == grp}
        code = next(c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in used)
    if any(s.section == grp and s.code == code for s in secs):
        return _resp("add_section", "error", tr("section_exists", lang, label=f"{level}-{prog.code} G{grp}-{code}"))
    caps = [s.capacity for s in secs if s.capacity]
    cap = max(caps) if caps else 40
    semester = secs[0].semester if secs else m.LEVEL_SEMESTERS[level][0]
    params = {"level": level, "program_id": prog.id, "group": grp, "code": code, "capacity": cap, "semester": semester,
              "year": year, "department_id": prog.department_id}
    return _resp("add_section", "preview", tr("preview_add_section", lang, code=code, group=f"G{grp}", promo=f"{level} {prog.code}", cap=cap),
                 action=_pending("add_section", params, user.id, CONFIRM_LABEL[lang]))


def h_distribute(db, t, lang, user, original):
    promo, clar = _promotion(db, t, lang, original, "distribute")
    if clar:
        return clar
    level, prog = promo
    k = parse_number(t, ["sections", "section", "اقسام", "قسم"]) or None
    if not k:
        return _clarify("distribute", tr("ask_sections", lang), [(str(n), f"{original} {n} sections") for n in (2, 3, 4, 6)])
    from ..optimizer.engine import settings
    from . import sections as svc
    year = settings(db)["institution"]["academic_year"]
    existing = svc.promotion_sections(db, level, prog.id, year)
    n_groups = len({s.section for s in existing}) or 1
    g_req = parse_number(t, ["groupes", "groups", "groupe", "افواج", "فوج"])
    if g_req:
        n_groups = g_req
    if k % n_groups:
        n_groups = 1
    per = k // n_groups
    n_students = db.scalar(select(func.count()).select_from(m.Student).where(m.Student.group_id.in_([s.id for s in existing])))
    cap = max([s.capacity or 0 for s in existing] + [math.ceil(max(n_students, 1) / k)])
    prev = svc.distribution_preview(db, level, prog.id, year, n_groups, per, cap)
    rows = [[f"G{r['group']}-{r['section']}", r["students"], f"{r['first']} … {r['last']}"] for r in prev["sections"]]
    params = {"level": level, "program_id": prog.id, "year": year, "n_groups": n_groups, "n_sections": per, "cap": cap}
    return _resp("distribute", "preview", tr("preview_distribute", lang, n=prev["total_students"], promo=f"{level} {prog.code}", k=k, cap=cap),
                 table={"columns": [col("section", lang), col("students", lang), col("range", lang)], "rows": rows},
                 warnings=prev["warnings"], action=_pending("distribute", params, user.id, CONFIRM_LABEL[lang]))


def h_regenerate(db, t, lang, user, original):
    tt = active_tt(db)
    if parse_group(t) or parse_section(t):
        rows, q = resolve_sections(db, t)
        if not rows:
            opts = sorted({f"{s.level}-{s.program.code} G{s.section}" for s in db.scalars(
                select(m.StudentGroup).options(selectinload(m.StudentGroup.program)))})
            return _resp("regenerate", "error", tr("group_not_found", lang, q=q, opts=", ".join(opts[:10])))
        promos = {(r.level, r.program_id, r.section) for r in rows}
        if len(promos) > 1:
            return _clarify("regenerate", tr("ambiguous_group", lang),
                            sorted({(f"{r.level}-{r.program.code} G{r.section}", f"{original} {r.level} {r.program.code}") for r in rows})[:8])
        if not tt:
            return _resp("regenerate", "answer", tr("no_tt", lang))
        target = f"{rows[0].level}-{rows[0].program.code} G{rows[0].section}" + (f"-{rows[0].code}" if len(rows) == 1 else "")
        params = {"free_group_ids": [r.id for r in rows], "reference_timetable_id": tt.id, "time_limit": 20,
                  "name": f"{target} – re-optimised", "weights_override": {"stability": 60}}
        return _resp("regenerate", "preview", tr("preview_regen_group", lang, target=target, name=tt.name),
                     action=_pending("regenerate", params, user.id, CONFIRM_LABEL[lang]))
    params = {"time_limit": 30}
    return _resp("regenerate", "preview", tr("preview_regen_all", lang, limit=30),
                 action=_pending("regenerate", params, user.id, CONFIRM_LABEL[lang]))


def h_room_for_session(db, t, lang, user, original):
    rtype = parse_room_type(t) or "TD_ROOM"
    rows_sec, _ = resolve_sections(db, t)
    size = 0
    aud = ""
    if rows_sec and (parse_section(t) or parse_group(t)):
        size = sum(s.size for s in rows_sec) if rtype == "LECTURE_HALL" else max(s.size for s in rows_sec)
        aud = {"fr": f" pour {size} étudiants", "en": f" for {size} students", "ar": f" لـ {size} طالب"}[lang if lang in ("fr", "en", "ar") else "fr"]
    did = db.scalar(select(m.Department.id).order_by(m.Department.id))
    rooms = [r for r in db.scalars(select(m.Room).where(m.Room.type == rtype, m.Room.is_available.is_(True)))
             if (r.department_id == did or r.is_shared) and r.capacity >= size]
    if rtype in ("TP_ROOM",):
        rooms = [r for r in rooms if "computers" in (r.equipment or [])] or rooms
    tt = active_tt(db)
    n_slots = len(tt.days) * len(tt.slots) if tt else 0
    used = {}
    if tt:
        for s in tt.sessions:
            if s.room_id:
                used[s.room_id] = used.get(s.room_id, 0) + 1
    rooms.sort(key=lambda r: (r.capacity - size, used.get(r.id, 0)))
    rows = [[r.code, r.capacity, ", ".join(r.equipment or []), (n_slots - used.get(r.id, 0)) if tt else "—"] for r in rooms[:10]]
    if not rows:
        return _resp("room_for_session", "answer", tr("no_free_rooms", lang, type=f" {ROOM_TYPE_TXT[rtype][lang]}", day="", date="", time=""))
    return _resp("room_for_session", "answer", tr("rooms_for_session", lang, type=ROOM_TYPE_TXT[rtype][lang], aud=aud),
                 table={"columns": [col("room", lang), col("capacity", lang), col("equipment", lang), col("free_slots", lang)], "rows": rows},
                 link="rooms")


def h_replacement(db, t, lang, user, original):
    rows_sec, _ = resolve_sections(db, t)
    mods = find_modules(db, t)
    if not rows_sec or not (parse_section(t) or parse_group(t)) or not mods:
        return _clarify("replacement", tr("ask_replacement", lang), [])
    mod = mods[0]
    sec = next((s for s in rows_sec if s.level == mod.level and (mod.program_id is None or s.program_id == mod.program_id)), None)
    if sec is None:
        return _clarify("replacement", tr("ask_replacement", lang), [])
    stype = parse_session_type(t) or "TD"
    teacher = None
    tt = active_tt(db)
    if tt:  # the teacher of this unit in the active timetable
        s0 = next((s for s in tt.sessions if s.module_id == mod.id and s.session_type == stype and any(g.id == sec.id for g in s.groups)), None)
        teacher = s0.teacher if s0 else None
    if teacher is None:
        q = next((q for q in db.scalars(select(m.TeacherQualification).where(m.TeacherQualification.module_id == mod.id))
                  if stype in (q.session_types or [])), None)
        teacher = q.teacher if q else None
    if teacher is None:
        return _resp("replacement", "answer", tr("no_teacher", lang, module=mod.code))
    day, hhmm = parse_day(t), parse_time(t)
    pref = next_date(day) if day else date.today() + timedelta(days=1)
    from ..optimizer import replacement as rep
    from ..optimizer.engine import settings
    teacher = db.scalar(select(m.Teacher).where(m.Teacher.id == teacher.id).options(selectinload(m.Teacher.qualifications)))
    res = rep.search(db, settings(db), teacher, mod, sec, stype, pref, hhmm, 90, 7, 5)
    if res["errors"] or not res["alternatives"]:
        return _resp("replacement", "answer", tr("no_replacement", lang, why="; ".join(res["errors"]) or "—"))
    a = res["alternatives"][0]
    params = {"teacher_id": teacher.id, "module_id": mod.id, "group_id": sec.id, "session_type": stype,
              "preferred_date": pref.isoformat(), "preferred_time": hhmm, "date": a["date"], "start": a["start"],
              "room_id": a["room_id"], "duration_min": 90}
    table = {"columns": ["Date", "⏱", col("room", lang), "%"],
             "rows": [[f"{DAY_NAME[lang][x['weekday']]} {x['date']}", f"{x['start']}–{x['end']}", x["room"], x["suitability"]]
                      for x in res["alternatives"]]}
    return _resp("replacement", "preview", tr("preview_replacement", lang, date=a["date"], start=a["start"], end=a["end"],
                                                room=a["room"], score=a["suitability"]) + f" ({teacher.full_name}, {mod.code} {stype}, {group_label(sec)})",
                 table=table, action=_pending("replacement", params, user.id, CONFIRM_LABEL[lang]))


def detect(t: str) -> str:
    if has(t, W["help"]) and len(t) < 40:
        return "help"
    if has(t, W["conflict"]):
        return "conflicts"
    if has(t, W["replacement"]):
        return "replacement"
    if has(t, W["distribute"]) and (has(t, W["student"]) or has(t, W["section"])):
        return "distribute"
    if has(t, W["add"]) and has(t, W["section"]):
        return "add_section"
    if has(t, W["regen"]) and (has(t, W["timetable"]) or parse_group(t)):
        return "regenerate"
    if has(t, W["count"]):
        return "count"
    if has(t, W["teacher"]) and (has(t, W["find"]) or has(t, W["free"]) or find_modules_hint(t)):
        return "find_teacher"
    if has(t, W["room"]) and (has(t, W["suitable"]) or (has(t, W["find"]) and not parse_time(t))):
        return "room_for_session"
    if has(t, W["room"]):
        return "free_rooms"
    return "unknown"


def find_modules_hint(t: str) -> bool:
    return has(t, ["module", "matiere", "مقياس"])


def handle(db: Session, text: str, lang: str, user) -> dict:
    lang = lang if lang in ("fr", "en", "ar") else "fr"
    t = normalize(text or "")[:500]
    # Conversational layer is intentionally local: finite phrase detectors plus
    # the same database-backed previews and one-use confirmations as this service.
    from . import assistant_dialogue as dialogue
    if dialogue.is_greeting(t):
        return dialogue.greet_response(lang)
    if dialogue.is_thanks(t):
        return dialogue.thanks_response(lang)
    state = dialogue.get_state(user.id)
    if dialogue.is_affirmative(t) and state.get("last_action_id"):
        action_id = state["last_action_id"]
        state["last_action_id"] = None
        return confirm(db, action_id, lang, user)
    if dialogue.is_negative_or_next(t) and state.get("alternatives"):
        nxt = dialogue.next_alternative(user.id, lang, _pending, CONFIRM_LABEL)
        if nxt:
            return nxt
    elif dialogue.is_negative_or_next(t) and state.get("last_action_id"):
        dialogue.clear_action(user.id)
        return _resp("cancel", "answer", {"fr": "D'accord, action annulée.", "en": "Okay, action cancelled.",
                                             "ar": "حسنًا، تم إلغاء العملية."}[lang])
    if not t:
        return h_help(db, "", lang, user)

    # Continue the room creation prompt when the user answers with only a code.
    partial = state.get("partial")
    if partial:
        pending_question = dialogue.pop_partial(user.id)
    else:
        pending_question = None
    if pending_question and pending_question.get("intent") == "add_room" and re.fullmatch(r"[A-Za-z0-9_-]{2,15}", text.strip()):
        data = pending_question["data"]
        room_type_words = {"LECTURE_HALL": "amphi", "TP_ROOM": "TP", "LAB": "labo", "TD_ROOM": "TD"}
        completed = f"ajoute salle {text.strip()} capacité {data.get('cap', 35)} {room_type_words.get(data.get('type'), 'TD')}"
        return dialogue.preview_add_room(db, normalize(completed), lang, user, completed, _pending, parse_room_type, CONFIRM_LABEL)

    # Read and manage the entities covered by the local dialogue extension.
    # Every write still returns a preview; confirm() executes it once.
    show_verbs = ["liste", "lister", "affiche", "afficher", "montre", "montrer", "list", "show", "display", "اعرض", "اظهر", "وريني"]
    room_words = ["salle", "salles", "room", "rooms", "قاعه", "قاعات"]
    if has(t, show_verbs) and has(t, room_words) and not has(t, ["libre", "libres", "free", "available", "disponible", "شاغره", "فارغه", "متاحه"]):
        return dialogue.list_rooms(db, lang)
    if has(t, show_verbs) and has(t, ["programme", "program", "specialite", "filiere", "برنامج", "تخصص"]):
        return dialogue.list_programs(db, lang)
    if has(t, show_verbs) and has(t, ["groupe", "group", "section", "فوج", "افواج", "قسم", "اقسام"]):
        return dialogue.list_groups(db, lang)
    if has(t, show_verbs) and has(t, ["enseignant", "teacher", "professeur", "استاذ", "اساتذه"]):
        return dialogue.list_teachers(db, lang)
    if has(t, show_verbs) and has(t, ["module", "matiere", "مقياس", "مقاييس"]):
        return dialogue.list_modules(db, lang)

    from . import assistant_conversation as conversation
    conversational_answer = conversation.respond(t, lang, state)
    if conversational_answer:
        return conversational_answer

    original = text.strip()
    if has(t, ["supprime", "supprimer", "delete", "remove", "احذف", "حذف"]) and has(t, ["salle", "room", "قاعه"]):
        return dialogue.preview_delete_room(db, t, lang, user, original, _pending, active_tt, CONFIRM_LABEL)
    if has(t, ["modifie", "modifier", "change", "update", "edit", "غير", "تغيير", "عدل", "تعديل"]) and has(t, ["salle", "room", "قاعه"]):
        return dialogue.preview_update_room(db, t, lang, user, original, _pending, parse_room_type, CONFIRM_LABEL)
    if has(t, ["ajoute", "ajouter", "cree", "creer", "add", "create", "انشئ", "اضف"]) and has(t, ["salle", "room", "قاعه"]):
        return dialogue.preview_add_room(db, t, lang, user, original, _pending, parse_room_type, CONFIRM_LABEL)
    if has(t, ["ajoute", "ajouter", "cree", "creer", "add", "create", "انشئ", "اضف"]) and has(t, ["programme", "program", "specialite", "filiere", "برنامج", "تخصص"]):
        return dialogue.preview_add_program(db, t, lang, user, original, _pending, CONFIRM_LABEL)
    if has(t, ["ajoute", "ajouter", "cree", "creer", "add", "create", "انشئ", "اضف"]) and has(t, ["enseignant", "professeur", "teacher", "استاذ"]):
        return dialogue.preview_add_teacher(db, t, lang, user, original, _pending, CONFIRM_LABEL)
    if has(t, ["ajoute", "ajouter", "cree", "creer", "add", "create", "انشئ", "اضف"]) and has(t, ["groupe", "group", "section", "فوج", "قسم"]):
        res = h_add_section(db, t, lang, user, original)
        if res.get("action") and user.role != "viewer":
            dialogue.remember_action(user.id, res["action"].get("id"))
        return res
    if has(t, ["deplace", "deplacer", "move", "echange", "echanger", "swap", "switch", "انقل", "بدل", "تبديل"]):
        return dialogue.preview_move_or_swap(db, t, lang, user, original, _pending, active_tt, parse_day, parse_time,
                                              resolve_sections, find_modules, DAY_NAME, CONFIRM_LABEL)
    intent = detect(t)
    handlers = {"free_rooms": h_free_rooms, "find_teacher": h_find_teacher, "add_section": h_add_section,
                "distribute": h_distribute, "regenerate": h_regenerate, "room_for_session": h_room_for_session,
                "replacement": h_replacement}
    if intent in handlers:
        res = handlers[intent](db, t, lang, user, text.strip())
    elif intent == "count":
        res = h_count(db, t, lang, user)
    elif intent == "conflicts":
        res = h_conflicts(db, t, lang, user)
    else:
        res = h_help(db, t, lang, user)
    if res.get("action") and user.role != "viewer":
        dialogue.remember_action(user.id, res["action"].get("id"))
    if res.get("action") and user.role == "viewer":
        res.pop("action")
        res["warnings"] = (res.get("warnings") or []) + [tr("forbidden", lang)]
    res["understood"] = {"day": parse_day(t), "time": parse_time(t), "level": parse_level(t), "group": parse_group(t),
                         "section": parse_section(t), "room_type": parse_room_type(t)}
    return res


def confirm(db: Session, action_id: str, lang: str, user) -> dict:
    lang = lang if lang in ("fr", "en", "ar") else "fr"
    act = _PENDING.pop(action_id, None)
    if not act or act["expires"] < time.time() or act["user_id"] != user.id:
        return _resp("confirm", "error", tr("expired", lang))
    if user.role == "viewer":
        return _resp("confirm", "error", tr("forbidden", lang))
    p = act["params"]
    from .audit import audit
    from . import assistant_dialogue as dialogue
    if dialogue.get_state(user.id).get("last_action_id") == action_id:
        dialogue.clear_action(user.id)
    try:
        if act["kind"] == "add_section":
            exists = db.scalar(select(m.StudentGroup).where(m.StudentGroup.level == p["level"], m.StudentGroup.program_id == p["program_id"],
                                                            m.StudentGroup.academic_year == p["year"], m.StudentGroup.section == p["group"],
                                                            m.StudentGroup.code == p["code"]))
            if exists:
                return _resp("confirm", "error", tr("section_exists", lang, label=group_label(exists)))
            sec = m.StudentGroup(department_id=p["department_id"], program_id=p["program_id"], level=p["level"], semester=p["semester"],
                                 section=p["group"], code=p["code"], size=0, capacity=p["capacity"], academic_year=p["year"])
            db.add(sec)
            db.flush()
            audit(db, user, "assistant_add_section", "section", sec.id, {"label": group_label(sec)})
            db.commit()
            return _resp("confirm", "done", tr("done_add_section", lang, label=group_label(sec)), link="sections")
        if act["kind"] == "distribute":
            from . import sections as svc
            res = svc.distribution_apply(db, p["level"], p["program_id"], p["year"], p["n_groups"], p["n_sections"], p["cap"])
            audit(db, user, "assistant_distribute", "sections", p["level"], {"moved": res["moved_students"]})
            db.commit()
            return _resp("confirm", "done", tr("done_distribute", lang, moved=res["moved_students"]), link="sections")
        if act["kind"] == "regenerate":
            from .. import database
            from ..optimizer.engine import jobs, settings
            params = {k: v for k, v in p.items() if k != "weights_override"}
            if p.get("weights_override"):
                params["weights"] = {**settings(db)["weights"], **p["weights_override"]}
            params["username"] = user.username
            job = jobs.submit(params, database.SessionLocal)
            return _resp("confirm", "job", tr("done_job", lang), job_id=job.id, link="generator")
        if act["kind"] == "replacement":
            from .. import schemas as sc
            from ..routers.operations import replacement_confirm
            r = replacement_confirm(sc.ReplacementConfirmIn(**p), db=db, user=user)  # re-validates the slot
            return _resp("confirm", "done", tr("done_replacement", lang, date=r["date"], start=r["start"], room=r["room"]),
                         link="replacements")
        custom = dialogue.execute_custom_action(db, act["kind"], p, lang, user)
        if custom:
            return custom
    except HTTPException as exc:
        db.rollback()
        d = exc.detail
        why = d if isinstance(d, str) else (d.get("message", "") + " " + "; ".join(str(v) for v in d.get("violations", [])))
        return _resp("confirm", "error", tr("failed", lang, why=why))
    return _resp("confirm", "error", tr("expired", lang))
