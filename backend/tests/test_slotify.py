"""Tests for Slotify additions: sections & distribution, assistant, smart import, safe migration."""
import json
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

from app.services.sections import plan_distribution
from tests.conftest import login, wait_job


def test_plan_distribution_balanced_and_capacity():
    plan = plan_distribution(240, 1, 4, 60)
    assert [s for _, _, s in plan] == [60, 60, 60, 60]
    plan = plan_distribution(134, 2, 2, 40)
    sizes = [s for _, _, s in plan]
    assert sum(sizes) == 134 and max(sizes) - min(sizes) <= 1 and max(sizes) <= 40
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        plan_distribution(250, 1, 4, 60)


def test_sections_tree_and_distribution(client, admin):
    tree = client.get("/api/sections/tree", headers=admin).json()
    l1 = next(p for p in tree if p["level"] == "L1")
    assert len(l1["groups"]) == 2 and l1["students"] == 134
    body = {"level": "L1", "program_id": l1["program_id"], "academic_year": l1["academic_year"],
            "n_groups": 2, "n_sections": 3, "max_capacity": 30}
    prev = client.post("/api/sections/distribute/preview", headers=admin, json=body).json()
    assert prev["total_students"] == 134 and len(prev["sections"]) == 6
    assert sum(s["students"] for s in prev["sections"]) == 134
    res = client.post("/api/sections/distribute/apply", headers=admin, json=body)
    assert res.status_code == 200, res.text
    tree = client.get("/api/sections/tree", headers=admin).json()
    l1 = next(p for p in tree if p["level"] == "L1")
    secs = [s for g in l1["groups"] for s in g["sections"]]
    assert len(secs) == 6 and sum(s["enrolled"] for s in secs) == 134
    assert all(s["enrolled"] == s["size"] <= 30 for s in secs)
    # move a student respecting capacity
    studs = client.get(f"/api/students?section_id={secs[0]['id']}", headers=admin).json()["students"]
    r = client.post("/api/sections/move", headers=admin, json={"student_ids": [studs[0]["id"]], "target_section_id": secs[1]["id"]})
    assert r.status_code in (200, 409)
    # cannot exceed capacity
    many = [s["id"] for s in client.get(f"/api/students?section_id={secs[2]['id']}", headers=admin).json()["students"]]
    r = client.post("/api/sections/move", headers=admin, json={"student_ids": many, "target_section_id": secs[3]["id"]})
    assert r.status_code == 409
    # timetable generation stays valid with the new sections (shared lectures per group)
    j = client.post("/api/timetables/generate", headers=admin, json={"time_limit": 20, "activate": False}).json()
    s = wait_job(client, admin, j["id"])
    tt = client.get(f"/api/timetables/{s['timetable_id']}", headers=admin).json()
    assert tt["stats"]["validation"]["hard_constraints_ok"]
    l1_course = [x for x in tt["sessions"] if x["level"] == "L1" and x["type"] == "COURSE"]
    assert l1_course and all(len(x["groups"]) == 3 for x in l1_course)  # a lecture is shared by the 3 sections of its group


def test_section_delete_safeguards(client, admin):
    tree = client.get("/api/sections/tree", headers=admin).json()
    sec = tree[0]["groups"][0]["sections"][0]
    r = client.delete(f"/api/sections/{sec['id']}", headers=admin)
    assert r.status_code == 409  # not empty


def test_assistant_reads_real_data_and_requires_confirmation(client, admin):
    r = client.post("/api/assistant/query", headers=admin, json={"text": "Combien d'étudiants sont inscrits en L1 ?", "lang": "fr"}).json()
    assert r["intent"] == "count_students" and "134" in r["message"]
    r = client.post("/api/assistant/query", headers=admin, json={"text": "كم عدد الطلبة المسجلين في L1؟", "lang": "ar"}).json()
    assert r["intent"] == "count_students" and "134" in r["message"]
    r = client.post("/api/assistant/query", headers=admin, json={"text": "Show free rooms on Friday at 10am", "lang": "en"}).json()
    assert "holiday" in r["message"]
    r = client.post("/api/assistant/query", headers=admin, json={"text": "Affiche les salles libres", "lang": "fr"}).json()
    assert r["status"] == "clarify" and r["options"]
    before = client.get("/api/sections/tree", headers=admin).json()
    r = client.post("/api/assistant/query", headers=admin, json={"text": "Ajoute une section Z au groupe 1 de L2", "lang": "fr"}).json()
    # 'Z' is beyond A-H: the assistant picks the next free letter instead of inventing one
    assert r["status"] == "preview" and r["action"]
    after = client.get("/api/sections/tree", headers=admin).json()
    assert before == after  # nothing changed before confirmation
    viewer = login(client, "viewer", "Viewer@2026")
    c = client.post("/api/assistant/confirm", headers=viewer, json={"action_id": r["action"]["id"], "lang": "fr"}).json()
    assert c["status"] == "error"  # not the owner / read-only
    r = client.post("/api/assistant/query", headers=admin, json={"text": "Ajoute une section au groupe 1 de L2", "lang": "fr"}).json()
    c = client.post("/api/assistant/confirm", headers=admin, json={"action_id": r["action"]["id"], "lang": "fr"}).json()
    assert c["status"] == "done"
    c2 = client.post("/api/assistant/confirm", headers=admin, json={"action_id": r["action"]["id"], "lang": "fr"}).json()
    assert c2["status"] == "error"  # single use


def test_smart_import_arabic_students_and_manual_mapping(client, admin):
    tree = client.get("/api/sections/tree", headers=admin).json()
    target = tree[-1]["groups"][0]["sections"][0]
    csv = "رقم التسجيل,اللقب,الاسم\nAR0001,بن علي,أمين\nAR0002,حداد,سارة\nAR0002,حداد,سارة\n".encode()
    r = client.post("/api/import/preview", headers=admin, files={"file": ("etudiants.csv", csv, "text/csv")},
                    data={"default_section_id": str(target["id"])}).json()
    t = r["tables"][0]
    assert t["entity"] == "student" and t["summary"] == {"new": 2, "exists": 0, "error": 1}
    rows = [x["data"] for x in t["rows"] if x["status"] == "new"]
    c = client.post("/api/import/commit", headers=admin, json={"entity": "student", "rows": rows,
                                                               "default_section_id": target["id"]})
    assert c.status_code == 200 and c.json()["created"] == 2
    weird = "Col A;Col B;Col C\nXYZ-1;Salle bizarre;55\n".encode()
    r = client.post("/api/import/preview", headers=admin, files={"file": ("w.csv", weird, "text/csv")}).json()
    assert r["tables"][0]["entity"] is None and r["tables"][0]["headers"] == ["Col A", "Col B", "Col C"]
    r = client.post("/api/import/preview", headers=admin, files={"file": ("w.csv", weird, "text/csv")},
                    data={"entity": "room", "mapping": json.dumps({"0": "code", "1": "name", "2": "capacity"}), "header_row": "0"}).json()
    assert r["tables"][0]["summary"]["new"] == 1
    r = client.post("/api/import/preview", headers=admin, files={"file": ("x.json", json.dumps([{"Room ID": "TD-77", "Seats": 30}]).encode(), "application/json")}).json()
    assert r["format"] == "json" and r["tables"][0]["entity"] == "room"
    r = client.post("/api/import/preview", headers=admin, files={"file": ("e.xml", b'<!DOCTYPE x [<!ENTITY a "b">]><x/>', "text/xml")})
    assert r.status_code == 415


def test_migration_preserves_legacy_data(tmp_path):
    """Build a database at revision 0001 (previous product), fill it, upgrade to head: nothing is lost."""
    from alembic import command
    from alembic.config import Config
    from app import config
    legacy = tmp_path / "uniplan.db"
    cfg = Config(str(config.BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(config.BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{legacy}")
    command.upgrade(cfg, "0001")
    con = sqlite3.connect(legacy)
    con.executescript("""
        INSERT INTO departments (id, code, name, faculty, university) VALUES (1, 'INFO', 'Info', 'F', 'U');
        INSERT INTO programs (id, department_id, code, name, cycle, levels) VALUES (1, 1, 'MI', 'MI', 'LICENCE', '["L1"]');
        INSERT INTO student_groups (id, department_id, program_id, level, semester, section, code, size, academic_year)
            VALUES (1, 1, 1, 'L1', 'S1', 'A', 'G1', 2, '2026/2027'), (2, 1, 1, 'L1', 'S1', 'A', 'G2', 1, '2026/2027');
        INSERT INTO students (id, group_id, matricule, first_name, last_name) VALUES
            (1, 1, 'M1', 'a', 'b'), (2, 1, 'M2', 'c', 'd'), (3, 2, 'M3', 'e', 'f');
        INSERT INTO timetables (id, department_id, name, period, academic_year, mode, status, is_active, slots, days,
            weights, stats, created_at) VALUES (1, 1, 't', 'odd', '2026/2027', 'normal', 'FEASIBLE', 1, '[]', '[]', '{}', '{}', '2026-11-01');
        INSERT INTO teachers (id, department_id, first_name, last_name, email, phone, grade, specialty, authorized_levels,
            max_groups, weekly_hours, unavailability, avoid) VALUES (1, 1, 'x', 'y', 'x@y.example', '', 'MAA', '', '[]', 6, 12, '{}', '{}');
        INSERT INTO modules (id, department_id, code, name, level, semester, n_course, n_td, n_tp, n_online,
            room_requirements, coefficient, exam_duration_min) VALUES (1, 1, 'ASD1', 'ASD', 'L1', 'S1', 1, 1, 0, 0, '{}', 1, 90);
        INSERT INTO scheduled_sessions (id, timetable_id, module_id, teacher_id, session_type, unit_key, occurrence,
            day, slot, origin) VALUES (1, 1, 1, 1, 'TD', 'k', 0, 'SUN', 0, 'optimizer');
        INSERT INTO scheduled_session_groups (session_id, group_id) VALUES (1, 1), (1, 2);
    """)
    con.commit()
    tables = ("student_groups", "students", "scheduled_session_groups", "scheduled_sessions", "timetables")
    counts = {t: con.execute(f"select count(*) from {t}").fetchone()[0] for t in tables}
    con.close()
    command.upgrade(cfg, "head")
    con = sqlite3.connect(legacy)
    assert {t: con.execute(f"select count(*) from {t}").fetchone()[0] for t in tables} == counts
    assert con.execute("pragma foreign_key_check").fetchall() == []
    assert "capacity" in [r[1] for r in con.execute("pragma table_info(student_groups)")]
    assert con.execute("select version_num from alembic_version").fetchone()[0] == "0002"
