"""Default department settings (all configurable from Settings & Security)."""
from __future__ import annotations

from ..models import STUDY_DAYS


def compute_slots(opening: str, closing: str, session_minutes: int, break_minutes: int = 0,
                  lunch_start: str | None = None, lunch_end: str | None = None) -> list[dict]:
    """Recalculate the daily time slots from opening/closing hours and durations."""
    def tm(s: str) -> int:
        h, mm = s.split(":")
        return int(h) * 60 + int(mm)

    def fm(v: int) -> str:
        return f"{v // 60:02d}:{v % 60:02d}"

    if session_minutes < 30 or session_minutes > 240:
        raise ValueError("Session duration must be between 30 and 240 minutes")
    cur, end = tm(opening), tm(closing)
    ls, le = (tm(lunch_start), tm(lunch_end)) if lunch_start and lunch_end else (None, None)
    out = []
    while cur + session_minutes <= end and len(out) < 12:
        if ls is not None and cur < le and cur + session_minutes > ls:
            cur = le
            continue
        out.append({"start": fm(cur), "end": fm(cur + session_minutes)})
        cur += session_minutes + break_minutes
    return out


DEFAULT_WEIGHTS = {
    "student_gaps": 10,
    "teacher_gaps": 4,
    "daily_balance": 6,
    "consecutive": 5,
    "heavy_days": 3,
    "room_changes": 2,
    "unused_capacity": 1,
    "time_preference": 3,
    "teacher_preferences": 5,
    "rest_day": 8,
    "stability": 20,
}

WEIGHT_INFO = {
    "student_gaps": "Idle slots between two sessions of a student group",
    "teacher_gaps": "Idle slots between two sessions of a teacher",
    "daily_balance": "Sessions above the balanced daily load of a group",
    "consecutive": "Sessions beyond the allowed run of back-to-back sessions",
    "heavy_days": "Group days with more sessions than the comfortable maximum",
    "room_changes": "Additional rooms a group must move to within one day",
    "unused_capacity": "Empty seats (per 10 seats) – favours best-fit rooms",
    "time_preference": "Early-morning / late-afternoon sessions",
    "teacher_preferences": "Sessions placed in a teacher's 'avoid' periods",
    "rest_day": "Groups studying on a non-preferred rest day",
    "stability": "Changes vs. a reference timetable (Ramadan / re-optimisation)",
}

DEFAULTS = {
    "institution": {
        "university": "Université de Démonstration (synthetic data)",
        "faculty": "Faculté des Sciences Exactes",
        "department": "Département d'Informatique",
        "academic_year": "2026/2027",
        "current_period": "odd",
        "semester_start": "2026-09-19",
    },
    "timeslots_normal": {
        "days": STUDY_DAYS,
        "opening": "08:00",
        "closing": "17:00",
        "session_minutes": 90,
        "slots": [
            {"start": "08:00", "end": "09:30"},
            {"start": "09:30", "end": "11:00"},
            {"start": "14:00", "end": "15:30"},
            {"start": "15:30", "end": "17:00"},
        ],
        "slot_penalty": [1, 0, 0, 2],
    },
    "timeslots_ramadan": {
        "days": STUDY_DAYS,
        "opening": "09:00",
        "closing": "14:30",
        "session_minutes": 60,
        "break_minutes": 10,
        "slots": compute_slots("09:00", "14:30", 60, 10),
        "slot_penalty": [0, 0, 0, 1],
        "start_date": "2027-02-08",
        "end_date": "2027-03-09",
    },
    "rest_day": {"policy": "prefer", "preferred": ["SAT"]},
    "weights": DEFAULT_WEIGHTS,
    "limits": {"max_daily_sessions": 4, "comfortable_daily_sessions": 3, "max_consecutive": 3},
    "exam": {"slots": [{"start": "09:00", "end": "10:30"}, {"start": "11:00", "end": "12:30"},
                       {"start": "13:30", "end": "15:00"}],
             "seat_ratio": 0.5, "invigilators_per_room": 2, "max_exams_per_day": 1},
}
