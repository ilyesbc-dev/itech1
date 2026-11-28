"""Universal smart import of existing department files – 100 % local.

Pipeline
 1. File detection     – real type from signatures/content, not only the extension
 2. Structure analysis – sheets/tables, header row, column types, sample rows
 3. Semantic mapping   – FR / EN / AR synonyms → Slotify fields; manual mapping always possible
 4. Validation         – required fields, types, emails, duplicates (in file and in database),
                         unknown modules/programs/sections, formula injection
 5. Preview            – detected type, structure, mapping, per-row status, warnings
 6. Safe import        – one transaction, existing records untouched unless overwrite is authorised

Supported: XLSX, XLS, ODS, CSV, TSV, TXT, DOCX, text PDF, JSON, XML, PNG/JPG (OCR, only if the local
Tesseract engine is installed). Old binary .DOC files are detected and explained (no reliable local parser).
Nothing is ever sent to an external service.
"""
from __future__ import annotations

import csv
import io
import json
import re
import shutil
import unicodedata
import zipfile

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from .. import models as m
from .. import schemas as sc

MAX_UNZIPPED = 50 * 1024 * 1024
KNOWN_EXT = {"xlsx", "xls", "ods", "csv", "tsv", "txt", "docx", "doc", "pdf", "json", "xml", "png", "jpg", "jpeg", ""}
BINARY_EXT = {"xlsx", "xls", "ods", "docx", "doc", "pdf", "png", "jpg", "jpeg"}
FORMULA_PREFIX = ("=", "+", "-", "@", "\t", "\r")
FORMATS = {"xlsx": "Excel (XLSX)", "xls": "Excel 97-2003 (XLS)", "ods": "OpenDocument (ODS)", "csv": "CSV",
           "tsv": "TSV", "txt": "Text", "docx": "Word (DOCX)", "pdf": "PDF", "json": "JSON", "xml": "XML",
           "image": "Image (OCR)"}


def is_formula(v: str) -> bool:
    """Spreadsheet formula / DDE injection detection (+213 555... phone numbers are allowed)."""
    if not v or not v.startswith(FORMULA_PREFIX):
        return False
    return not re.fullmatch(r"[+\-][0-9 .()]*", v)


def norm(s: str) -> str:
    """Accent-insensitive Latin + normalised Arabic (hamza forms, taa marbuta, diacritics)."""
    s = str(s).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    s = re.sub(r"[ً-ْٰـ]", "", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    out = []
    for ch in unicodedata.normalize("NFKD", s):
        if "؀" <= ch <= "ۿ":
            out.append(ch)
        elif not unicodedata.combining(ch):
            out.append(ch.lower())
    return re.sub(r"[^a-z0-9؀-ۿ]+", " ", "".join(out)).strip()


SYNONYMS = {
    "teacher": {
        "first_name": ["prenom", "first name", "firstname", "given name", "الاسم", "الاسم الاول"],
        "last_name": ["nom", "last name", "lastname", "surname", "family name", "nom de famille", "اللقب", "اسم العائله", "لقب"],
        "full_name": ["nom complet", "nom et prenom", "nom prenom", "full name", "enseignant", "teacher", "professor",
                      "الاسم الكامل", "الاستاذ", "الاسم واللقب"],
        "email": ["email", "e mail", "mail", "courriel", "adresse mail", "البريد الالكتروني", "البريد"],
        "phone": ["telephone", "tel", "phone", "mobile", "portable", "الهاتف", "رقم الهاتف"],
        "grade": ["grade", "rank", "titre", "academic rank", "الرتبه"],
        "specialty": ["specialite", "specialty", "speciality", "domaine", "التخصص"],
        "weekly_hours": ["charge horaire", "heures", "weekly hours", "hours", "charge", "volume horaire", "الحجم الساعي"],
        "authorized_levels": ["niveaux", "levels", "niveaux autorises", "authorized levels", "المستويات"],
        "modules": ["modules", "matieres", "modules enseignes", "qualified modules", "subjects", "المقاييس"],
        "max_groups": ["max groupes", "max groups", "nombre max de groupes"],
    },
    "module": {
        "code": ["code", "code module", "module code", "ref", "reference", "الرمز", "رمز المقياس"],
        "name": ["intitule", "module", "nom du module", "title", "name", "matiere", "libelle", "subject", "المقياس", "اسم المقياس"],
        "level": ["niveau", "level", "annee", "year of study", "المستوي", "السنه"],
        "semester": ["semestre", "semester", "السداسي"],
        "n_course": ["cours", "course", "c", "nb cours", "courses", "lectures", "lecture", "محاضره", "المحاضرات"],
        "n_td": ["td", "nb td", "tutorials", "tutorial", "اعمال موجهه"],
        "n_tp": ["tp", "nb tp", "labs", "practicals", "practical", "اعمال تطبيقيه"],
        "n_online": ["en ligne", "online", "distanciel", "عن بعد"],
        "program": ["filiere", "specialite", "program", "programme", "specialty", "التخصص", "الشعبه"],
    },
    "group": {
        "program": ["filiere", "specialite", "program", "programme", "specialty", "التخصص", "الشعبه"],
        "level": ["niveau", "level", "annee", "المستوي", "السنه"],
        "semester": ["semestre", "semester", "السداسي"],
        "group": ["groupe", "group", "cohorte", "promotion group", "الفوج", "المجموعه"],
        "code": ["section", "groupe td", "class group", "sous groupe", "code section", "td group", "القسم"],
        "size": ["effectif", "size", "students", "nombre etudiants", "nb etudiants", "number of students", "عدد الطلبه", "العدد"],
        "capacity": ["capacite", "capacity", "capacite max", "max", "السعه"],
        "academic_year": ["annee universitaire", "academic year", "السنه الجامعيه"],
    },
    "student": {
        "matricule": ["matricule", "student id", "registration number", "num etudiant", "numero etudiant", "n inscription",
                      "numero d inscription", "id", "رقم التسجيل", "المعرف", "رقم الطالب", "الرقم"],
        "last_name": ["nom", "last name", "lastname", "surname", "family name", "nom de famille", "اللقب", "اسم العائله", "لقب"],
        "first_name": ["prenom", "first name", "firstname", "given name", "الاسم", "الاسم الاول"],
        "full_name": ["nom complet", "nom et prenom", "nom prenom", "full name", "etudiant", "student", "الاسم الكامل", "الاسم واللقب"],
        "level": ["niveau", "level", "annee", "المستوي", "السنه"],
        "program": ["filiere", "specialite", "program", "programme", "specialty", "التخصص", "الشعبه"],
        "group": ["groupe", "group", "cohorte", "الفوج", "المجموعه"],
        "section": ["section", "groupe td", "class group", "sous groupe", "td group", "القسم"],
    },
    "room": {
        "code": ["code", "salle", "room", "code salle", "room id", "القاعه", "رمز القاعه"],
        "name": ["nom", "name", "designation", "libelle", "الاسم"],
        "type": ["type", "type de salle", "room type", "النوع"],
        "capacity": ["capacite", "capacity", "places", "seats", "nombre de places", "السعه"],
        "equipment": ["equipements", "equipment", "materiel", "التجهيزات"],
        "building": ["bloc", "batiment", "building", "الجناح", "المبني"],
        "floor": ["etage", "floor", "الطابق"],
    },
}
REQUIRED = {"teacher": [{"last_name", "first_name"}, {"full_name"}], "module": [{"name", "level"}],
            "group": [{"code", "size"}, {"code", "level"}], "student": [{"matricule", "last_name"}, {"matricule", "full_name"}],
            "room": [{"code", "capacity"}]}
ENTITY_FIELDS = {e: list(f) for e, f in SYNONYMS.items()}

ROOM_TYPE_WORDS = {"amphi": "LECTURE_HALL", "lecture": "LECTURE_HALL", "مدرج": "LECTURE_HALL", "td": "TD_ROOM",
                   "tp": "TP_ROOM", "machine": "TP_ROOM", "computer": "TP_ROOM", "lab": "LAB", "labo": "LAB",
                   "مخبر": "LAB", "bureau": "TEACHER_OFFICE", "office": "TEACHER_OFFICE", "admin": "ADMIN_OFFICE"}


# ------------------------------------------------------------------ 1. detection
def sniff(filename: str, data: bytes) -> str:
    limits = config.load_config()["limits"]
    if len(data) > limits["max_upload_bytes"]:
        raise HTTPException(413, f"File exceeds {limits['max_upload_bytes'] // 1024 // 1024} MB")
    if not data:
        raise HTTPException(422, "Empty file")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if ext not in KNOWN_EXT:
        raise HTTPException(415, f"Unsupported file type .{ext}. Supported: XLSX, XLS, ODS, CSV, TSV, TXT, DOCX, PDF, "
                                 "JSON, XML, PNG/JPG")
    head = data[:8]
    if head.startswith(b"MZ") or head.startswith(b"\x7fELF"):
        raise HTTPException(415, "Executable files are rejected")
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos = z.infolist()
                if sum(i.file_size for i in infos) > MAX_UNZIPPED:
                    raise HTTPException(413, "Archive expands beyond the allowed size (zip-bomb protection)")
                names = [i.filename for i in infos]
                if any(n.endswith("vbaProject.bin") for n in names):
                    raise HTTPException(415, "Macro-enabled documents are rejected")
                if any(n.startswith("xl/") for n in names):
                    return "xlsx"
                if any(n.startswith("word/") for n in names):
                    return "docx"
                if "mimetype" in names:
                    mt = z.read("mimetype").decode("ascii", "ignore")
                    if "spreadsheet" in mt:
                        return "ods"
                    raise HTTPException(415, f"OpenDocument type '{mt}' is not supported: save it as .ods or .xlsx")
        except zipfile.BadZipFile:
            raise HTTPException(415, "Corrupted archive / Office document")
        raise HTTPException(415, "ZIP archive that is not an Office document")
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):  # OLE2 container
        if b"W\x00o\x00r\x00k\x00b\x00o\x00o\x00k" in data[:200000] or ext == "xls":
            return "xls"
        raise HTTPException(415, "Old binary Word (.doc) cannot be read reliably offline: open it in Word and "
                                 "save it as .docx, then import again")
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff"):
        return "image"
    if b"\x00" in data[:4096]:
        raise HTTPException(415, "Unrecognised binary file. Supported: XLSX, XLS, ODS, CSV, TSV, TXT, DOCX, PDF, "
                                 "JSON, XML, PNG/JPG")
    if ext in BINARY_EXT:
        raise HTTPException(415, f"The content does not match the .{ext} extension (file renamed or corrupted)")
    text = _decode(data).lstrip("﻿ \r\n\t")
    if text[:1] in "[{":
        try:
            json.loads(text)
            return "json"
        except ValueError:
            pass
    if text.startswith("<"):
        return "xml"
    first = text.split("\n", 1)[0]
    if ext == "tsv" or first.count("\t") >= 1 and first.count("\t") >= first.count(";") and first.count("\t") >= first.count(","):
        return "tsv"
    if ext in ("csv",) or first.count(";") or first.count(","):
        return "csv"
    return "txt"


def validate_file(filename: str, data: bytes) -> str:
    """Backward-compatible wrapper returning an extension-like type."""
    return "." + sniff(filename, data)


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1256", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _split_line(line: str) -> list[str]:
    for sep in ("|", ";", "\t"):
        if line.count(sep) >= 1:
            return [c.strip() for c in line.strip().strip("|").split(sep)]
    return [c.strip() for c in re.split(r"\s{2,}", line.strip())]


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    return "" if s.lower() == "nan" else s


# ------------------------------------------------------------------ 2. extraction
def extract_tables(kind: str, data: bytes) -> list[dict]:
    """Return [{"name": sheet/table name, "rows": [[str]]}]."""
    kind = kind.lstrip(".")
    tables: list[dict] = []
    if kind == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        for ws in wb.worksheets:
            tables.append({"name": ws.title, "rows": [[_cell(v) for v in r] for r in ws.iter_rows(values_only=True)]})
        wb.close()
    elif kind in ("xls", "ods"):
        import pandas as pd
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=str,
                               engine="xlrd" if kind == "xls" else "odf")
        for name, df in sheets.items():
            tables.append({"name": str(name), "rows": [[_cell(v) for v in row] for row in df.itertuples(index=False)]})
    elif kind in ("csv", "tsv", "txt"):
        text = _decode(data)
        if kind == "tsv":
            rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter="\t")]
        else:
            try:
                dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
                rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialect)]
            except csv.Error:
                rows = [_split_line(line) for line in text.splitlines() if line.strip()]
        tables.append({"name": kind.upper(), "rows": rows})
    elif kind == "docx":
        import docx
        d = docx.Document(io.BytesIO(data))
        for i, t in enumerate(d.tables, 1):
            tables.append({"name": f"Table {i}", "rows": [[c.text.strip() for c in row.cells] for row in t.rows]})
        para = [_split_line(p.text) for p in d.paragraphs if any(s in p.text for s in ("|", ";", "\t"))]
        if para:
            tables.append({"name": "Paragraphs", "rows": para})
    elif kind == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > 100:
            raise HTTPException(413, "PDF has too many pages (max 100)")
        lines = []
        for page in reader.pages:
            lines.extend((page.extract_text() or "").splitlines())
        rows = [r for r in (_split_line(line) for line in lines if line.strip()) if len(r) >= 2]
        if not rows:
            raise HTTPException(422, "No text layer in this PDF (scanned document). Export the page as PNG/JPG to use "
                                     "local OCR, or provide the original Excel/Word file")
        tables.append({"name": "PDF", "rows": rows})
    elif kind == "json":
        obj = json.loads(_decode(data))
        if isinstance(obj, dict):
            lists = {k: v for k, v in obj.items() if isinstance(v, list)}
            obj_lists = lists or {"data": [obj]}
        else:
            obj_lists = {"data": obj}
        for name, items in obj_lists.items():
            recs = [x for x in items if isinstance(x, dict)]
            if recs:
                keys = list(dict.fromkeys(k for r in recs for k in r))
                tables.append({"name": name, "rows": [keys] + [[_cell(r.get(k)) if not isinstance(r.get(k), list)
                                                               else ", ".join(map(str, r.get(k))) for k in keys] for r in recs]})
    elif kind == "xml":
        text = _decode(data)
        if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
            raise HTTPException(415, "XML with DTD/entities is rejected (XXE / entity-expansion protection)")
        import xml.etree.ElementTree as ET
        root = ET.fromstring(text)
        best = None
        for parent in root.iter():
            kids = list(parent)
            if len(kids) >= 1 and all(len(list(k)) > 0 or k.attrib for k in kids):
                tags = {k.tag for k in kids}
                if len(tags) == 1 and (best is None or len(kids) > len(list(best))):
                    best = parent
        if best is not None:
            recs = [{**k.attrib, **{c.tag: (c.text or "").strip() for c in k}} for k in best]
            keys = list(dict.fromkeys(x for r in recs for x in r))
            tables.append({"name": best.tag, "rows": [keys] + [[_cell(r.get(x)) for x in keys] for r in recs]})
    elif kind == "image":
        if not shutil.which("tesseract"):
            raise HTTPException(422, "Image import needs the local OCR engine Tesseract (optional, not installed on this "
                                     "PC). Install Tesseract with French/Arabic data, or import the original file")
        import pytesseract
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > 40_000_000:
            raise HTTPException(413, "Image too large")
        text = pytesseract.image_to_string(img, lang="fra+eng+ara" if _has_langs() else "eng", timeout=60)
        rows = [r for r in (_split_line(line) for line in text.splitlines() if line.strip()) if len(r) >= 2]
        if not rows:
            raise HTTPException(422, "OCR found no table in this image")
        tables.append({"name": "OCR", "rows": rows})
    else:
        raise HTTPException(415, f"Unsupported format {kind}")
    limit = config.load_config()["limits"]["max_import_rows"]
    if sum(len(t["rows"]) for t in tables) > limit:
        raise HTTPException(413, f"More than {limit} rows")
    for t in tables:
        width = max((len(r) for r in t["rows"]), default=0)
        t["rows"] = [r + [""] * (width - len(r)) for r in t["rows"] if any(c.strip() for c in r)]
    return [t for t in tables if t["rows"]]


def _has_langs() -> bool:
    try:
        import pytesseract
        langs = set(pytesseract.get_languages(config=""))
        return {"fra", "ara"} <= langs
    except Exception:
        return False


# ------------------------------------------------------------------ 3. semantic mapping
def _match_header(cells: list[str], entity: str) -> dict[int, str]:
    mapping: dict[int, str] = {}
    syn = SYNONYMS[entity]
    normed = {f: [norm(w) for w in ws] for f, ws in syn.items()}
    for i, c in enumerate(cells):
        n = norm(c)
        if not n:
            continue
        best = next((f for f, ws in normed.items() if f not in mapping.values() and (n in ws or n == f.replace("_", " "))), None)
        if best is None:
            best = next((f for f, ws in normed.items() if f not in mapping.values()
                         and any(len(w) > 3 and (w in n or n in w and len(n) > 3) for w in ws)), None)
        if best:
            mapping[i] = best
    return mapping


def _satisfies(entity: str, fields: set[str]) -> bool:
    return any(req <= fields for req in REQUIRED[entity])


def detect(table: list[list[str]]) -> tuple[str | None, int, dict[int, str], float]:
    best = (None, 0, {}, 0.0)
    for hi, row in enumerate(table[:10]):
        for entity, syn in SYNONYMS.items():
            mp = _match_header(row, entity)
            if not _satisfies(entity, set(mp.values())):
                continue
            score = len(mp) / len(syn) + (0.15 if entity == "student" and "matricule" in mp.values() else 0)
            if score > best[3]:
                best = (entity, hi, mp, score)
    return best


def column_profile(rows: list[list[str]], hi: int) -> list[dict]:
    body = rows[hi + 1:hi + 51]
    prof = []
    for i, h in enumerate(rows[hi] if rows else []):
        vals = [r[i] for r in body if i < len(r) and r[i]]
        kind = "empty" if not vals else "number" if all(re.fullmatch(r"-?\d+([.,]\d+)?", v) for v in vals) else \
            "email" if all("@" in v for v in vals) else "text"
        prof.append({"index": i, "header": h, "type": kind, "filled": len(vals), "samples": vals[:3]})
    return prof


# ------------------------------------------------------------------ 4. row mapping & validation
def _level(v: str) -> str:
    v = norm(v).replace(" ", "").upper()
    for lv in m.LEVELS:
        if lv in v:
            return lv
    return {"1": "L1", "2": "L2", "3": "L3"}.get(v[-1:], v) if v else v


def _int(v, default=0):
    try:
        return int(float(str(v).replace(",", ".")))
    except (ValueError, TypeError):
        return default


def _split_full(name: str) -> tuple[str, str]:
    parts = name.split()
    return (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (name, "")


def map_row(entity: str, raw: dict, db: Session) -> dict:
    if entity in ("teacher", "student") and raw.get("full_name") and not raw.get("last_name"):
        raw["last_name"], first = _split_full(raw["full_name"])
        raw.setdefault("first_name", first)
        if not raw.get("first_name"):
            raw["first_name"] = first
    if entity == "teacher":
        levels = [l for l in (_level(x) for x in re.split(r"[,;/ ]+", raw.get("authorized_levels", ""))) if l in m.LEVELS]
        grade = raw.get("grade", "").strip()
        g_match = next((g for g in m.GRADES if norm(g) == norm(grade)), grade or "MAA")
        return {"first_name": raw.get("first_name", ""), "last_name": raw.get("last_name", ""),
                "email": raw.get("email", "").lower(), "phone": raw.get("phone", ""), "grade": g_match,
                "specialty": raw.get("specialty", ""), "authorized_levels": levels,
                "weekly_hours": float(_int(raw.get("weekly_hours"), 12)) if raw.get("weekly_hours") else 12.0,
                "max_groups": _int(raw.get("max_groups"), 6) if raw.get("max_groups") else 6,
                "modules": [x.strip().upper() for x in re.split(r"[,;/]+", raw.get("modules", "")) if x.strip()]}
    if entity == "module":
        level = _level(raw.get("level", ""))
        sem = raw.get("semester", "").upper().replace(" ", "")
        sem = sem if sem.startswith("S") else f"S{sem}" if sem else (m.LEVEL_SEMESTERS.get(level, ["S1"])[0])
        code = raw.get("code") or re.sub(r"[^A-Z0-9]", "", raw.get("name", "").upper())[:8]
        return {"code": code.upper(), "name": raw.get("name", ""), "level": level, "semester": sem,
                "n_course": _int(raw.get("n_course"), 1), "n_td": _int(raw.get("n_td"), 1),
                "n_tp": _int(raw.get("n_tp"), 0), "n_online": _int(raw.get("n_online"), 0),
                "program": raw.get("program", "").upper()}
    if entity == "group":
        level = _level(raw.get("level", ""))
        sem = raw.get("semester", "").upper().replace(" ", "")
        sem = sem if sem.startswith("S") else f"S{sem}" if sem else m.LEVEL_SEMESTERS.get(level, ["S1"])[0]
        code = re.sub(r"^(SECTION|SEC|S)\s*", "", raw.get("code", "").upper()).strip() or "A"
        grp = re.sub(r"^(GROUPE|GROUP|G)\s*", "", raw.get("group", "").upper()).strip() or "1"
        year = raw.get("academic_year") or _setting_year(db)
        out = {"program": raw.get("program", "").upper(), "level": level, "semester": sem, "section": grp,
               "code": code, "size": _int(raw.get("size")), "academic_year": year.replace("-", "/")}
        if raw.get("capacity"):
            out["capacity"] = _int(raw.get("capacity"))
        return out
    if entity == "student":
        return {"matricule": re.sub(r"\s+", "", raw.get("matricule", "")), "last_name": raw.get("last_name", "").strip(),
                "first_name": raw.get("first_name", "").strip() or "-", "level": _level(raw.get("level", "")),
                "program": raw.get("program", "").upper(),
                "group": re.sub(r"^(GROUPE|GROUP|G)\s*", "", raw.get("group", "").upper()).strip(),
                "section": re.sub(r"^(SECTION|SEC|S)\s*", "", raw.get("section", "").upper()).strip()}
    if entity == "room":
        t = raw.get("type", "")
        rtype = t.upper() if t.upper() in m.ROOM_TYPES else next(
            (v for k, v in ROOM_TYPE_WORDS.items() if k in norm(t) or k in norm(raw.get("code", ""))), "TD_ROOM")
        eq = [re.sub(r"[^a-z0-9_]", "_", norm(x)).strip("_") for x in re.split(r"[,;/]+", raw.get("equipment", "")) if x.strip()]
        return {"code": raw.get("code", "").upper().replace(" ", "-"), "name": raw.get("name") or raw.get("code", ""),
                "type": rtype, "capacity": _int(raw.get("capacity")), "equipment": eq,
                "building": raw.get("building") or "A", "floor": _int(raw.get("floor"), 0)}
    raise HTTPException(422, "Unknown entity")


def _setting_year(db: Session) -> str:
    from ..optimizer.engine import settings
    return settings(db)["institution"]["academic_year"]


def _program_id(db: Session, dept_id: int, code: str | None) -> int | None:
    if not code:
        return None
    code = code.upper()
    pid = db.scalar(select(m.Program.id).where(m.Program.department_id == dept_id, m.Program.code == code))
    if pid:
        return pid
    for p in db.scalars(select(m.Program).where(m.Program.department_id == dept_id)):  # name match
        if norm(p.name) == norm(code):
            return p.id
    return None


def resolve_student_section(db: Session, dept_id: int, row: dict, default_section_id: int | None) -> tuple[int | None, str]:
    if not row.get("section") and default_section_id:
        return default_section_id, ""
    q = select(m.StudentGroup).where(m.StudentGroup.department_id == dept_id)
    if row.get("level"):
        q = q.where(m.StudentGroup.level == row["level"])
    pid = _program_id(db, dept_id, row.get("program"))
    if row.get("program") and pid:
        q = q.where(m.StudentGroup.program_id == pid)
    if row.get("group"):
        q = q.where(m.StudentGroup.section == row["group"])
    if row.get("section"):
        q = q.where(m.StudentGroup.code == row["section"])
    cands = list(db.scalars(q))
    if len(cands) == 1:
        return cands[0].id, ""
    if not cands:
        return None, "no matching section – create it in Groups & Sections or choose a default section"
    if default_section_id and default_section_id in {c.id for c in cands}:
        return default_section_id, ""
    return None, f"ambiguous section ({len(cands)} matches) – add level/program/group columns or choose a default section"


def check_row(entity: str, row: dict, db: Session, dept_id: int, default_section_id: int | None = None
              ) -> tuple[str, list[str], int | None]:
    errors = []
    for k, v in row.items():
        if isinstance(v, str) and is_formula(v):
            errors.append(f"{k}: spreadsheet formulas are not accepted")
    existing = None
    try:
        if entity == "teacher":
            sc.TeacherIn(**{k: v for k, v in row.items() if k != "modules"})
            existing = db.scalar(select(m.Teacher.id).where(m.Teacher.email == row["email"]))
            known = set(db.scalars(select(m.Module.code).where(m.Module.department_id == dept_id)))
            missing = [c for c in row.get("modules", []) if c not in known]
            if missing:
                errors.append(f"unknown module codes: {', '.join(missing)}")
        elif entity == "module":
            prog_id = _program_id(db, dept_id, row.get("program"))
            if row.get("program") and prog_id is None and row["program"] not in ("COMMON", "TC", "TRONC COMMUN", ""):
                errors.append(f"unknown program {row['program']}")
            sc.ModuleIn(**{k: v for k, v in row.items() if k != "program"} | {"program_id": prog_id})
            existing = db.scalar(select(m.Module.id).where(m.Module.department_id == dept_id, m.Module.code == row["code"]))
        elif entity == "group":
            prog_id = _program_id(db, dept_id, row.get("program"))
            if prog_id is None:
                errors.append(f"unknown program '{row.get('program')}' – create it in Academic Structure first")
                prog_id = 0
            sc.GroupIn(**{k: v for k, v in row.items() if k != "program"} | {"program_id": prog_id})
            existing = db.scalar(select(m.StudentGroup.id).where(
                m.StudentGroup.program_id == prog_id, m.StudentGroup.level == row["level"],
                m.StudentGroup.section == row["section"], m.StudentGroup.code == row["code"],
                m.StudentGroup.academic_year == row["academic_year"]))
        elif entity == "student":
            if not re.fullmatch(r"[A-Za-z0-9_\-/]{3,30}", row.get("matricule", "")):
                errors.append("matricule: invalid or missing registration number")
            if not row.get("last_name"):
                errors.append("last_name: required")
            sid, why = resolve_student_section(db, dept_id, row, default_section_id)
            if why:
                errors.append(f"section: {why}")
            row["_section_id"] = sid
            existing = db.scalar(select(m.Student.id).where(m.Student.matricule == row.get("matricule")))
        elif entity == "room":
            sc.RoomIn(**row)
            existing = db.scalar(select(m.Room.id).where(m.Room.department_id == dept_id, m.Room.code == row["code"]))
    except ValidationError as exc:
        for e in exc.errors():
            errors.append(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}")
    status = "error" if errors else ("exists" if existing else "new")
    return status, errors, existing


UNIQUE_KEY = {"teacher": "email", "module": "code", "room": "code", "student": "matricule"}


def _mark_duplicates(entity: str, rows: list[dict]) -> None:
    key = UNIQUE_KEY.get(entity)
    if entity == "group":
        keyf = lambda d: (d.get("program"), d.get("level"), d.get("section"), d.get("code"))  # noqa: E731
    elif key:
        keyf = lambda d: (d.get(key) or "").lower()  # noqa: E731
    else:
        return
    seen: dict = {}
    for i, r in enumerate(rows):
        k = keyf(r["data"])
        if k and k in seen:
            r["errors"].append(f"duplicate of row {seen[k] + 1} in this file")
            r["status"] = "error"
        else:
            seen[k] = i


# ------------------------------------------------------------------ 5. preview
def preview(filename: str, data: bytes, db: Session, dept_id: int, force_entity: str | None = None,
            mapping: dict | None = None, header_row: int | None = None, table_index: int | None = None,
            default_section_id: int | None = None) -> dict:
    kind = sniff(filename, data)
    tables = extract_tables(kind, data)
    results = []
    for ti, tab in enumerate(tables):
        table = tab["rows"]
        manual = mapping is not None and (table_index is None or table_index == ti)
        if manual and force_entity in SYNONYMS:
            entity, hi = force_entity, header_row or 0
            mp = {int(k): v for k, v in mapping.items() if v in SYNONYMS[entity]}
            score = 1.0
        else:
            entity, hi, mp, score = detect(table)
            if force_entity in SYNONYMS and entity != force_entity:
                cand = max(((h, _match_header(table[h], force_entity)) for h in range(min(10, len(table)))),
                           key=lambda x: len(x[1]), default=(0, {}))
                if cand[1]:
                    entity, hi, mp = force_entity, cand[0], cand[1]
                    score = len(mp) / len(SYNONYMS[force_entity])
        base = {"table": ti, "name": tab["name"], "header_row": hi, "headers": table[hi] if table else [],
                "profile": column_profile(table, hi), "raw_sample": table[hi + 1:hi + 6], "n_rows": max(0, len(table) - hi - 1)}
        if not entity or not mp:
            results.append(base | {"entity": force_entity, "rows": [], "mapping": {}, "fields": ENTITY_FIELDS.get(force_entity or "", []),
                                   "message": "No recognisable header row – choose the entity and map the columns manually"})
            continue
        missing_req = None if _satisfies(entity, set(mp.values())) else sorted(min(REQUIRED[entity], key=len) - set(mp.values()))
        rows = []
        for r in table[hi + 1:]:
            raw = {mp[i]: (r[i] if i < len(r) else "") for i in mp}
            mapped = map_row(entity, raw, db)
            status, errors, existing = check_row(entity, mapped, db, dept_id, default_section_id)
            sid = mapped.pop("_section_id", None)
            rows.append({"data": mapped, "status": status, "errors": errors, "existing_id": existing, "section_id": sid})
        _mark_duplicates(entity, rows)
        results.append(base | {
            "entity": entity, "confidence": round(score, 2), "mapping": {str(i): f for i, f in mp.items()},
            "fields": ENTITY_FIELDS[entity], "missing_required": missing_req,
            "columns": {table[hi][i]: f for i, f in mp.items() if i < len(table[hi])},
            "ignored_columns": [c for i, c in enumerate(table[hi]) if i not in mp and c],
            "rows": rows, "summary": {s: sum(1 for x in rows if x["status"] == s) for s in ("new", "exists", "error")}})
    return {"filename": filename, "format": kind, "format_label": FORMATS.get(kind, kind), "tables": results,
            "entities": list(SYNONYMS)}


# ------------------------------------------------------------------ 6. safe import
def commit(entity: str, rows: list[dict], overwrite: bool, db: Session, dept_id: int,
           default_section_id: int | None = None) -> dict:
    created = updated = skipped = 0
    errors, report = [], []
    seen = set()
    key = UNIQUE_KEY.get(entity)
    for i, row in enumerate(rows):
        _, errs, _ = check_row(entity, dict(row), db, dept_id, default_section_id)
        if key and (row.get(key) or "").lower() in seen:
            errs.append(f"duplicate of an earlier row ({row.get(key)})")
        seen.add((row.get(key) or "").lower() if key else i)
        if errs:
            errors.append({"row": i + 1, "errors": errs})
    if errors:
        raise HTTPException(422, {"message": "Fix the highlighted rows before saving", "rows": errors})
    touched_sections: set[int] = set()
    try:
        for i, row in enumerate(rows):
            row = dict(row)
            _, _, existing = check_row(entity, row, db, dept_id, default_section_id)
            if existing and not overwrite:
                skipped += 1
                report.append({"row": i + 1, "result": "skipped (exists)"})
                continue
            if entity == "teacher":
                data = {k: v for k, v in row.items() if k != "modules"}
                t = db.get(m.Teacher, existing) if existing else m.Teacher(department_id=dept_id, **data)
                if existing:
                    for k, v in data.items():
                        setattr(t, k, v)
                db.add(t)
                db.flush()
                if row.get("modules"):
                    t.qualifications.clear()
                    db.flush()
                    for code in row["modules"]:
                        mid = db.scalar(select(m.Module.id).where(m.Module.department_id == dept_id, m.Module.code == code))
                        types = ["COURSE", "TD", "TP", "ONLINE"] if t.grade in ("Professeur", "MCA", "MCB") else ["TD", "TP", "ONLINE"]
                        t.qualifications.append(m.TeacherQualification(module_id=mid, session_types=types))
            elif entity == "module":
                data = {k: v for k, v in row.items() if k != "program"}
                data["program_id"] = _program_id(db, dept_id, row.get("program"))
                data.setdefault("room_requirements", {})
                obj = db.get(m.Module, existing) if existing else m.Module(department_id=dept_id, **data)
                if existing:
                    for k, v in data.items():
                        setattr(obj, k, v)
                db.add(obj)
            elif entity == "group":
                data = {k: v for k, v in row.items() if k != "program"}
                data["program_id"] = _program_id(db, dept_id, row.get("program"))
                obj = db.get(m.StudentGroup, existing) if existing else m.StudentGroup(department_id=dept_id, **data)
                if existing:
                    for k, v in data.items():
                        setattr(obj, k, v)
                db.add(obj)
            elif entity == "student":
                sid = row.pop("_section_id")
                data = {"matricule": row["matricule"], "last_name": row["last_name"], "first_name": row["first_name"]}
                st = db.get(m.Student, existing) if existing else m.Student(group_id=sid, **data)
                if existing:
                    touched_sections.add(st.group_id)
                    for k, v in data.items():
                        setattr(st, k, v)
                    st.group_id = sid
                db.add(st)
                touched_sections.add(sid)
            elif entity == "room":
                obj = db.get(m.Room, existing) if existing else m.Room(department_id=dept_id, **row)
                if existing:
                    for k, v in row.items():
                        setattr(obj, k, v)
                db.add(obj)
            if existing:
                updated += 1
                report.append({"row": i + 1, "result": "updated"})
            else:
                created += 1
                report.append({"row": i + 1, "result": "created"})
        db.flush()
        if touched_sections:
            from .sections import sync_sizes
            sync_sizes(db, touched_sections)
    except Exception:
        db.rollback()
        raise
    return {"created": created, "updated": updated, "skipped": skipped, "report": report}
