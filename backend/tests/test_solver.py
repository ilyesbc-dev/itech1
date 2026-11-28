"""Hard-constraint tests of the CP-SAT engine and the independent validator (synthetic data)."""
from app.optimizer.baseline import greedy_schedule
from app.optimizer.diagnostics import precheck
from app.optimizer.evaluate import Placement, evaluate, validate
from app.optimizer.teacher_assignment import assign_teachers
from app.optimizer.timetable_solver import SolveConfig, solve_timetable
from app.services.settings_defaults import DEFAULT_WEIGHTS
from tests.synthetic import instance


def solve(p, **kw):
    a = assign_teachers(p, time_limit=5, workers=2)
    cfg = SolveConfig(weights=DEFAULT_WEIGHTS, time_limit=kw.pop("time_limit", 8), workers=2, **kw)
    return a, solve_timetable(p, a["assignment"], cfg)


def check(rep, code):
    return next(c for c in rep["checks"] if c["code"] == code)


def test_optimal_schedule_is_valid():
    p = instance()
    a, r = solve(p)
    assert r["status"] in ("OPTIMAL", "FEASIBLE")
    rep = validate(p, r["placements"])
    assert rep["passed"], [c for c in rep["checks"] if not c["passed"]]
    # teacher / group / room collisions
    for code in ("H1", "H2", "H3", "H12"):
        assert check(rep, code)["passed"]
    # evaluator reproduces the solver objective exactly
    ev = evaluate(p, r["placements"], DEFAULT_WEIGHTS)
    assert ev["weighted_objective"] == r["objective"]


def test_level_authorisation_respected():
    p = instance()
    a, r = solve(p)
    assert all(pl.teacher_id != 3 for pl in r["placements"])  # teacher 3 only authorised for L2
    assert check(validate(p, r["placements"]), "H6")["passed"]


def test_teacher_availability_respected():
    blocked = list(range(0, 12))  # SAT, SUN, MON entirely unavailable
    p = instance(teacher_blocked=blocked)
    a, r = solve(p)
    assert all(pl.t not in blocked for pl in r["placements"] if pl.teacher_id == 2)
    assert check(validate(p, r["placements"]), "H13")["passed"]


def test_five_study_days_and_rest_day():
    p = instance()
    a, r = solve(p)
    S = len(p.slots)
    for g in p.groups:
        days = {pl.t // S for pl in r["placements"] if g in p.units[pl.unit_key].group_ids}
        assert len(days) == 5
    assert check(validate(p, r["placements"]), "H9")["passed"]


def test_no_friday_in_time_grid():
    p = instance()
    assert "FRI" not in p.days
    a, r = solve(p)
    assert all(p.days[pl.t // len(p.slots)] != "FRI" for pl in r["placements"])


def test_room_capacity_infeasibility_is_explained():
    p = instance(td_room_cap=20)  # TD rooms smaller than the 30-student groups
    for u in p.units.values():
        if u.type == "TD":
            u.room_candidates = []
    a, r = solve(p, time_limit=4)
    issues = precheck(p, a)
    assert any("exceeds the largest" in i["message"] for i in issues)
    assert r["status"] in ("PARTIAL", "INFEASIBLE")
    assert r["unscheduled"]
    assert not check(validate(p, r["placements"]), "H11")["passed"]  # honestly reported, never hidden


def test_strict_mode_reports_infeasible():
    p = instance(td_room_cap=20)
    for u in p.units.values():
        if u.type == "TD":
            u.room_candidates = []
    a = assign_teachers(p, time_limit=3, workers=2)
    r = solve_timetable(p, a["assignment"], SolveConfig(weights={}, time_limit=4, workers=2, strict=True))
    assert r["status"] == "INFEASIBLE" and not r["placements"]


def test_validator_detects_injected_collisions():
    p = instance()
    a, r = solve(p)
    pls = list(r["placements"])
    # teacher + group + room collision: duplicate a TD session at the same time with the same teacher
    td = next(pl for pl in pls if p.units[pl.unit_key].type == "TD")
    other = next(pl for pl in pls if p.units[pl.unit_key].type == "TD" and pl.unit_key != td.unit_key)
    pls[pls.index(other)] = Placement(other.unit_key, other.occurrence, td.teacher_id, td.room_id, td.t)
    rep = validate(p, pls)
    assert not check(rep, "H1")["passed"]
    assert not check(rep, "H3")["passed"]


def test_validator_detects_capacity_qualification_and_friday():
    p = instance()
    p.days = p.days + ["FRI"]
    a, r = solve(p)
    td = next(pl for pl in r["placements"] if p.units[pl.unit_key].type == "TD")
    bad = [Placement(td.unit_key, td.occurrence, 1, 1, 6 * 4 + 1)]  # teacher 1 not qualified for TD, Friday
    p.rooms[1].capacity = 10
    rep = validate(p, bad)
    assert not check(rep, "H5")["passed"]
    assert not check(rep, "H8")["passed"]
    assert not check(rep, "H4")["passed"]
    assert not check(rep, "H7")["passed"]  # lecture hall used for a TD


def test_optimised_beats_or_matches_greedy_baseline():
    p = instance(n_groups=3, n_td_rooms=3)
    a, r = solve(p, time_limit=10)
    base, _ = greedy_schedule(p, a["assignment"])
    e_opt = evaluate(p, r["placements"], DEFAULT_WEIGHTS)
    e_base = evaluate(p, base, DEFAULT_WEIGHTS)
    assert e_opt["scheduled"] >= e_base["scheduled"]
    if e_base["scheduled"] == e_opt["scheduled"]:
        assert e_opt["weighted_objective"] <= e_base["weighted_objective"]
