"""Pydantic request schemas – every state-changing endpoint validates its input here."""
from __future__ import annotations

import re
import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import GRADES, LEVELS, ROOM_TYPES, SESSION_TYPES, STUDY_DAYS

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
SAFE_TEXT = re.compile(r"^[^<>{}\x00-\x1f]*$")  # no markup / control characters (XSS defence in depth)

Level = Literal["L1", "L2", "L3", "M1", "M2"]
SessionType = Literal["COURSE", "TD", "TP", "ONLINE"]
RoomType = Literal["LECTURE_HALL", "TD_ROOM", "TP_ROOM", "LAB", "TEACHER_OFFICE", "ADMIN_OFFICE"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _safe(v: str) -> str:
    if v is not None and not SAFE_TEXT.match(v):
        raise ValueError("contains forbidden characters (< > { } or control characters)")
    return v


def _intervals(v: dict) -> dict:
    out = {}
    for day, ivs in (v or {}).items():
        if day not in STUDY_DAYS + ["FRI"]:
            raise ValueError(f"unknown day {day}")
        clean = []
        for iv in ivs:
            if len(iv) != 2 or not HHMM.match(iv[0]) or not HHMM.match(iv[1]) or iv[0] >= iv[1]:
                raise ValueError(f"invalid interval {iv}")
            clean.append([iv[0], iv[1]])
        if clean:
            out[day] = clean
    return out


class TextModel(Strict):
    @field_validator("*", mode="before")
    @classmethod
    def _no_markup(cls, v):
        if isinstance(v, str):
            return _safe(v.strip())
        return v


class ProgramIn(TextModel):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(min_length=2, max_length=200)
    cycle: Literal["LICENCE", "MASTER"]
    levels: list[Level] = Field(min_length=1)


class GroupIn(TextModel):
    program_id: int
    level: Level
    semester: str = Field(pattern=r"^S[1-6]$")
    section: str = Field(default="A", max_length=10, pattern=r"^[A-Za-z0-9]+$")
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_\-]+$")
    size: int = Field(ge=0, le=1000)
    capacity: int | None = Field(default=None, ge=1, le=1000)
    academic_year: str = Field(pattern=r"^\d{4}/\d{4}$")


class StudentIn(TextModel):
    group_id: int
    matricule: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_\-]+$")
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)


class Qualification(Strict):
    module_id: int
    session_types: list[SessionType] = Field(min_length=1)


class TeacherIn(TextModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    phone: str = Field(default="", max_length=30, pattern=r"^[0-9+ ().\-]*$")
    grade: str
    specialty: str = Field(default="", max_length=120)
    authorized_levels: list[Level] = []
    max_groups: int = Field(default=6, ge=0, le=50)
    weekly_hours: float = Field(default=12, ge=0, le=40)
    unavailability: dict = {}
    avoid: dict = {}
    office_id: int | None = None
    qualifications: list[Qualification] | None = None

    @field_validator("grade")
    @classmethod
    def _grade(cls, v):
        if v not in GRADES:
            raise ValueError(f"grade must be one of {GRADES}")
        return v

    @field_validator("unavailability", "avoid")
    @classmethod
    def _iv(cls, v):
        return _intervals(v)


class RoomRequirement(Strict):
    type: RoomType | None = None
    equipment: list[str] = []


class ModuleIn(TextModel):
    program_id: int | None = None
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(min_length=2, max_length=200)
    level: Level
    semester: str = Field(pattern=r"^S[1-6]$")
    n_course: int = Field(default=1, ge=0, le=6)
    n_td: int = Field(default=1, ge=0, le=6)
    n_tp: int = Field(default=0, ge=0, le=6)
    n_online: int = Field(default=0, ge=0, le=6)
    room_requirements: dict[SessionType, RoomRequirement] = {}
    coefficient: int = Field(default=1, ge=1, le=10)
    exam_duration_min: int = Field(default=90, ge=30, le=240)
    teachers: list[dict] | None = None  # [{"teacher_id": 1, "session_types": [...]}]


class RoomIn(TextModel):
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(min_length=1, max_length=120)
    type: RoomType
    capacity: int = Field(ge=1, le=2000)
    equipment: list[str] = []
    building: str = Field(default="A", max_length=40)
    floor: int = Field(default=0, ge=-3, le=50)
    is_available: bool = True
    is_shared: bool = False
    unavailability: dict = {}

    @field_validator("unavailability")
    @classmethod
    def _iv(cls, v):
        return _intervals(v)

    @field_validator("equipment")
    @classmethod
    def _eq(cls, v):
        for e in v:
            if not re.match(r"^[a-z0-9_]{2,40}$", e):
                raise ValueError(f"invalid equipment tag {e}")
        return sorted(set(v))


class ReservationIn(TextModel):
    room_id: int
    date: dt.date | None = None
    day: str | None = None
    start: str = Field(pattern=HHMM.pattern)
    end: str = Field(pattern=HHMM.pattern)
    purpose: str = Field(default="", max_length=200)


class GenerateIn(Strict):
    name: str | None = Field(default=None, max_length=160)
    period: Literal["odd", "even"] | None = None
    mode: Literal["normal", "ramadan"] = "normal"
    time_limit: float = Field(default=30, ge=2, le=600)
    workers: int | None = Field(default=None, ge=1, le=16)
    weights: dict[str, int] | None = None
    rest_policy: Literal["prefer", "fixed", "free"] | None = None
    preferred_rest_days: list[str] | None = None
    strict: bool = False
    warm_start: bool = True
    counterfactual: bool = True
    activate: bool = True
    reference_timetable_id: int | None = None

    @field_validator("weights")
    @classmethod
    def _w(cls, v):
        if v is None:
            return v
        for k, val in v.items():
            if not 0 <= val <= 1000:
                raise ValueError("weights must be between 0 and 1000")
        return v

    @field_validator("preferred_rest_days")
    @classmethod
    def _days(cls, v):
        if v and any(d not in STUDY_DAYS for d in v):
            raise ValueError("rest days must be study days (Friday is always off)")
        return v


class MoveIn(Strict):
    day: str
    slot: int = Field(ge=0, le=20)
    room_id: int | None = None
    teacher_id: int | None = None


class ReplacementSearchIn(Strict):
    teacher_id: int
    module_id: int
    group_id: int
    session_type: SessionType
    preferred_date: dt.date
    preferred_time: str | None = Field(default=None, pattern=HHMM.pattern)
    duration_min: int = Field(default=90, ge=30, le=240)
    window_days: int = Field(default=7, ge=0, le=30)


class ReplacementConfirmIn(ReplacementSearchIn):
    date: dt.date
    start: str = Field(pattern=HHMM.pattern)
    room_id: int | None = None
    reason: str = Field(default="", max_length=300)


class ExamPlanIn(Strict):
    name: str = Field(min_length=2, max_length=160)
    academic_year: str = Field(pattern=r"^\d{4}/\d{4}$")
    period: Literal["odd", "even"]
    levels: list[Level] = list(LEVELS)
    group_ids: list[int] | None = None
    module_ids: list[int] | None = None
    start_date: dt.date
    end_date: dt.date
    excluded_dates: list[dt.date] = []
    duration_min: int | None = Field(default=None, ge=30, le=240)
    seat_ratio: float = Field(default=0.5, gt=0.1, le=1.0)
    invigilators_per_room: int = Field(default=2, ge=1, le=5)
    max_exams_per_day: int = Field(default=1, ge=1, le=3)
    max_invigilations_per_day: int = Field(default=2, ge=1, le=4)
    time_limit: float = Field(default=20, ge=2, le=300)


class RamadanConfigIn(Strict):
    opening: str = Field(pattern=HHMM.pattern)
    closing: str = Field(pattern=HHMM.pattern)
    session_minutes: int = Field(ge=30, le=180)
    break_minutes: int = Field(default=10, ge=0, le=60)
    start_date: dt.date
    end_date: dt.date


class LoginIn(Strict):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class UserIn(TextModel):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[a-zA-Z0-9_.\-]+$")
    full_name: str = Field(default="", max_length=120)
    role: Literal["admin", "planner", "viewer"]
    password: str | None = Field(default=None, min_length=8, max_length=200)
    is_active: bool = True


class PasswordIn(Strict):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


class ResealIn(TextModel):
    note: str = Field(min_length=5, max_length=200)
    confirm: Literal["I have reviewed the integrity report"]


ROOM_TYPE_LIST = ROOM_TYPES
SESSION_TYPE_LIST = SESSION_TYPES


class DistributeIn(Strict):
    level: Level
    program_id: int
    academic_year: str = Field(pattern=r"^\d{4}/\d{4}$")
    n_groups: int = Field(ge=1, le=20)
    n_sections: int = Field(ge=1, le=26)  # sections per group
    max_capacity: int = Field(ge=1, le=1000)
    order: Literal["alphabetical", "matricule"] = "alphabetical"


class MoveStudentsIn(Strict):
    student_ids: list[int] = Field(min_length=1, max_length=2000)
    target_section_id: int
