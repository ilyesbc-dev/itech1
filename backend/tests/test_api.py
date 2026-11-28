"""End-to-end tests through the HTTP API on the seeded synthetic department."""
import io
import json

from openpyxl import Workbook

from tests.conftest import login


def test_generated_timetable_satisfies_hard_constraints(timetable):
    st = timetable["stats"]
    assert st["validation"]["hard_constraints_ok"], st["validation"]
    assert st["validation"]["conflicts"] == 0
    assert st["scheduled_sessions"] > 0
    assert st["solver"]["decision_variables"] > 1000
    assert st["trace"], "solver progress must be recorded"
    ev, base = st["evaluation"], st["baseline"]["evaluation"]
    if ev["scheduled"] >= base["scheduled"]:
        assert ev["weighted_objective"] <= base["weighted_objective"] or ev["scheduled"] > base["scheduled"]


def test_manual_move_into_collision_is_rejected(client, admin, timetable):
    tid = timetable["id"]
    sessions = timetable["sessions"]
    s0 = sessions[3]
    gids = {g["id"] for g in s0["groups"]}
    other = next(x for x in sessions if x["id"] != s0["id"] and gids & {g["id"] for g in x["groups"]}
                 and (x["day"], x["slot"]) != (s0["day"], s0["slot"]))
    r = client.patch(f"/api/timetables/{tid}/sessions/{s0['id']}", headers=admin,
                     json={"day": other["day"], "slot": other["slot"]})
    assert r.status_code == 409
    codes = {v["code"] for v in r.json()["detail"]["violations"]}
    assert "H2" in codes
    r = client.patch(f"/api/timetables/{tid}/sessions/{s0['id']}", headers=admin, json={"day": "FRI", "slot": 0})
    assert r.status_code == 422


def test_alternatives_are_valid_moves(client, admin, timetable):
    tid = timetable["id"]
    s = timetable["sessions"][10]
    alts = client.get(f"/api/timetables/{tid}/sessions/{s['id']}/alternatives", headers=admin).json()
    if alts["moves"]:
        mv = alts["moves"][0]
        r = client.patch(f"/api/timetables/{tid}/sessions/{s['id']}", headers=admin,
                         json={"day": mv["day"], "slot": mv["slot"], "room_id": mv["room_id"]})
        assert r.status_code == 200
        assert r.json()["validation"]["hard_constraints_ok"]


def test_rbac_and_host_protection(client):
    viewer = login(client, "viewer", "Viewer@2026")
    r = client.post("/api/programs", headers=viewer, json={"code": "X1", "name": "Xx", "cycle": "LICENCE",
                                                           "levels": ["L1"]})
    assert r.status_code == 403
    assert client.get("/api/teachers").status_code == 401
    assert client.get("/api/health", headers={"host": "attacker.example"}).status_code == 400
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"},
                    headers={"origin": "http://evil.example"})
    assert r.status_code == 403


def test_office_capacity_three_teachers(client, admin):
    teachers = client.get("/api/teachers", headers=admin).json()
    office = next(t["office_id"] for t in teachers if t["office_id"])
    n = sum(1 for t in teachers if t["office_id"] == office)
    assert n <= 3
    free = next(t for t in teachers if t["office_id"] != office)
    body = {k: free[k] for k in ("first_name", "last_name", "email", "phone", "grade", "specialty",
                                 "authorized_levels", "max_groups", "weekly_hours", "unavailability", "avoid")}
    body["office_id"] = office
    r = client.put(f"/api/teachers/{free['id']}", headers=admin, json=body)
    assert (r.status_code == 409) == (n >= 3)


def test_xss_and_input_validation(client, admin):
    r = client.post("/api/programs", headers=admin, json={"code": "XSS", "name": "<script>alert(1)</script>",
                                                          "cycle": "LICENCE", "levels": ["L1"]})
    assert r.status_code == 422
    r = client.post("/api/programs", headers=admin, json={"code": "MX", "name": "Master X", "cycle": "LICENCE",
                                                          "levels": ["M1"]})
    assert r.status_code == 422


def test_import_preview_and_formula_injection(client, admin):
    csv_data = ("Nom;Prénom;Email;Grade;Spécialité;Modules\n"
                "Testeur;Alice;alice.t@univ-demo.example;MCB;Algorithmique;ASD1\n"
                "=HYPERLINK(\"http://x\");Bob;bob@univ-demo.example;MAA;Maths;ANA1\n").encode()
    r = client.post("/api/import/preview", headers=admin, files={"file": ("enseignants.csv", csv_data, "text/csv")})
    assert r.status_code == 200, r.text
    t = r.json()["tables"][0]
    assert t["entity"] == "teacher"
    assert t["rows"][0]["status"] == "new"
    assert t["rows"][1]["status"] == "error"
    r = client.post("/api/import/commit", headers=admin,
                    json={"entity": "teacher", "rows": [t["rows"][0]["data"]]})
    assert r.status_code == 200 and r.json()["created"] == 1
    # same record again: skipped without overwrite authorisation
    r = client.post("/api/import/commit", headers=admin, json={"entity": "teacher", "rows": [t["rows"][0]["data"]]})
    assert r.json()["skipped"] == 1


def test_import_file_type_validation(client, admin):
    r = client.post("/api/import/preview", headers=admin, files={"file": ("rooms.xlsx", b"not a zip", "application/x")})
    assert r.status_code == 415
    r = client.post("/api/import/preview", headers=admin, files={"file": ("x.exe", b"MZ", "application/x")})
    assert r.status_code == 415
    wb = Workbook()
    ws = wb.active
    ws.append(["Salle", "Capacité", "Type", "Equipements"])
    ws.append(["TD-99", 40, "TD", "projector"])
    ws.append(["TD-98", "=1+1", "TD", ""])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post("/api/import/preview", headers=admin, files={"file": ("salles.xlsx", buf.getvalue(), "application/x")})
    t = r.json()["tables"][0]
    assert t["entity"] == "room" and t["rows"][0]["status"] == "new" and t["rows"][1]["status"] == "error"


def test_exam_plan_has_no_collisions(client, admin):
    r = client.post("/api/exams/plans", headers=admin, json={
        "name": "Test session", "academic_year": "2026/2027", "period": "odd", "levels": ["L1", "L2"],
        "start_date": "2027-01-09", "end_date": "2027-01-20", "time_limit": 10})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["validation"]["passed"], p["validation"]
    assert p["stats"]["exams_scheduled"] == p["stats"]["exams_total"]
    inv = client.get(f"/api/exams/plans/{p['id']}/invigilators", headers=admin).json()
    for t in inv:
        slots = [(d["date"], d["start"]) for d in t["duties"]]
        assert len(slots) == len(set(slots))  # no simultaneous invigilation
    r = client.get(f"/api/export/attendance?fmt=pdf&plan_id={p['id']}", headers=admin)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_replacement_alternatives_respect_occupancy(client, admin, timetable):
    s = timetable["sessions"][0]
    body = {"teacher_id": s["teacher_id"], "module_id": s["module_id"], "group_id": s["groups"][0]["id"],
            "session_type": s["type"], "preferred_date": "2026-12-02", "preferred_time": "08:00"}
    r = client.post("/api/replacements/search", headers=admin, json=body).json()
    assert not r["errors"]
    busy = {(x["day"], timetable["slots"][x["slot"]]["start"]) for x in timetable["sessions"]
            if x["teacher_id"] == s["teacher_id"]}
    from datetime import date
    from app.optimizer.replacement import weekday_code
    for a in r["alternatives"]:
        assert a["weekday"] != "FRI"
        assert (weekday_code(date.fromisoformat(a["date"])), a["start"]) not in busy
    a0 = r["alternatives"][0]
    r = client.post("/api/replacements", headers=admin, json=body | {"date": a0["date"], "start": a0["start"],
                                                                     "room_id": a0["room_id"]})
    assert r.status_code == 200, r.text
    # the same slot is now taken: confirming again must fail
    r = client.post("/api/replacements", headers=admin, json=body | {"date": a0["date"], "start": a0["start"],
                                                                     "room_id": a0["room_id"]})
    assert r.status_code == 409


def test_exports_all_formats(client, admin, timetable):
    for fmt, magic in (("pdf", b"%PDF"), ("xlsx", b"PK"), ("docx", b"PK"), ("csv", b"\xef\xbb\xbf")):
        r = client.get(f"/api/export/timetable?fmt={fmt}&kind=group", headers=admin)
        assert r.status_code == 200 and r.content.startswith(magic)
        assert len(r.headers["x-content-sha256"]) == 64
    v = client.post("/api/security/verify-document", headers=admin, files={"file": ("x.pdf", r.content, "x")}).json()
    assert v["known"]


def test_integrity_detects_tampering(client, admin):
    from app import config
    from app.services import integrity
    assert client.post("/api/security/integrity/verify", headers=admin).json()["status"] == "ok"
    with open(config.CONFIG_FILE, "a") as f:
        f.write(" ")
    st = client.post("/api/security/integrity/verify", headers=admin).json()
    assert st["status"] == "tampered"
    r = client.post("/api/programs", headers=admin, json={"code": "LCK", "name": "Locked", "cycle": "LICENCE",
                                                          "levels": ["L1"]})
    assert r.status_code == 423  # writes blocked, never silently resealed
    r = client.post("/api/security/integrity/reseal", headers=admin,
                    json={"note": "test edit reviewed", "confirm": "I have reviewed the integrity report"})
    assert r.json()["status"] == "ok"
    assert not integrity.is_locked()


def test_legitimate_writes_do_not_trigger_alerts(client, admin):
    for i in range(3):
        client.post("/api/programs", headers=admin, json={"code": f"OK{i}", "name": f"Prog {i}", "cycle": "MASTER",
                                                          "levels": ["M1"]})
    assert client.post("/api/security/integrity/verify", headers=admin).json()["status"] == "ok"


def test_ramadan_preserves_assignments(client, admin, timetable):
    from tests.conftest import wait_job
    client.post(f"/api/timetables/{timetable['id']}/activate", headers=admin)
    r = client.post("/api/ramadan/generate?time_limit=15", headers=admin)
    assert r.status_code == 200, r.text
    s = wait_job(client, admin, r.json()["id"])
    rt = client.get(f"/api/timetables/{s['timetable_id']}", headers=admin).json()
    assert rt["mode"] == "ramadan" and rt["stats"]["validation"]["hard_constraints_ok"]
    normal = {(x["unit_key"]): x["teacher_id"] for x in timetable["sessions"]}
    for x in rt["sessions"]:
        if x["unit_key"] in normal:
            assert x["teacher_id"] == normal[x["unit_key"]]
    assert rt["slots"][0]["start"] == "09:00"
