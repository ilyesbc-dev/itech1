"""Tiny hand-built instances for exercising the solver and validator without a database."""
from app.optimizer.problem import GroupD, Problem, RoomD, SlotD, TeacherD, UnitD

SLOTS = [SlotD(0, "08:00", "09:30"), SlotD(1, "09:30", "11:00"), SlotD(2, "14:00", "15:30"), SlotD(3, "15:30", "17:00")]
DAYS = ["SAT", "SUN", "MON", "TUE", "WED", "THU"]


def instance(n_groups=2, td_room_cap=40, teacher_blocked=None, sessions_per_group=6, n_td_rooms=2):
    rooms = {1: RoomD(1, "AMPHI", "LECTURE_HALL", 200, {"projector"}, 1, False)}
    for i in range(n_td_rooms):
        rooms[10 + i] = RoomD(10 + i, f"TD{i}", "TD_ROOM", td_room_cap, set(), 1, False)
    groups = {g: GroupD(g, f"G{g}", 30, "L1", 1, "A") for g in range(1, n_groups + 1)}
    teachers = {
        1: TeacherD(1, "Prof A", 1, set(), {100: {"COURSE"}}, 20, 10),
        2: TeacherD(2, "Dr B", 1, set(), {101: {"TD"}}, 20, 10, blocked=set(teacher_blocked or [])),
        3: TeacherD(3, "Dr C", 1, {"L2"}, {101: {"TD"}}, 20, 10),  # not authorised for L1
    }
    units = {}
    units["C"] = UnitD("C", 100, "MOD1", "Module 1", "COURSE", "L1", list(groups), 30 * n_groups, 2,
                       "LECTURE_HALL", {"projector"}, [1], [1])
    for g in groups:
        k = f"TD{g}"
        units[k] = UnitD(k, 101, "MOD2", "Module 2", "TD", "L1", [g], 30, sessions_per_group - 2, "TD_ROOM", set(),
                         [2], [r for r in rooms if rooms[r].type == "TD_ROOM" and rooms[r].capacity >= 30])
    return Problem(1, DAYS, SLOTS, "08:00", "17:00", rooms, teachers, groups, units, rest_policy="prefer",
                   preferred_rest_days=["SAT"])
