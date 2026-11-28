"""SQLAlchemy ORM models. Every resource carries a department_id so the
single-department workspace can grow into a multi-department installation."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

LEVELS = ["L1", "L2", "L3", "M1", "M2"]
LEVEL_SEMESTERS = {
    "L1": ["S1", "S2"], "L2": ["S3", "S4"], "L3": ["S5", "S6"],
    "M1": ["S1", "S2"], "M2": ["S3", "S4"],
}
SESSION_TYPES = ["COURSE", "TD", "TP", "ONLINE"]
TEACHING_ROOM_TYPES = ["LECTURE_HALL", "TD_ROOM", "TP_ROOM", "LAB"]
ROOM_TYPES = TEACHING_ROOM_TYPES + ["TEACHER_OFFICE", "ADMIN_OFFICE"]
GRADES = ["Professeur", "MCA", "MCB", "MAA", "MAB", "Doctorant", "Vacataire"]
ALL_DAYS = ["SAT", "SUN", "MON", "TUE", "WED", "THU", "FRI"]
STUDY_DAYS = ["SAT", "SUN", "MON", "TUE", "WED", "THU"]  # Friday is always a holiday
OFFICE_MAX_TEACHERS = 3


def _now() -> datetime:
    return datetime.utcnow()


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    faculty: Mapped[str] = mapped_column(String(200), default="")
    university: Mapped[str] = mapped_column(String(200), default="")


class Program(Base):
    """An academic program / specialty (e.g. Licence ISIL, Master IA)."""
    __tablename__ = "programs"
    __table_args__ = (UniqueConstraint("department_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    cycle: Mapped[str] = mapped_column(String(10))  # LICENCE | MASTER
    levels: Mapped[list] = mapped_column(JSON, default=list)


class StudentGroup(Base):
    __tablename__ = "student_groups"
    __table_args__ = (UniqueConstraint("program_id", "level", "academic_year", "section", "code",
                                       name="uq_student_groups_section"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="RESTRICT"))
    level: Mapped[str] = mapped_column(String(4))
    semester: Mapped[str] = mapped_column(String(4))
    section: Mapped[str] = mapped_column(String(10), default="A")
    code: Mapped[str] = mapped_column(String(20))  # e.g. G1
    size: Mapped[int] = mapped_column(Integer)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)  # maximum students in this section
    academic_year: Mapped[str] = mapped_column(String(9))
    program: Mapped[Program] = relationship()
    students: Mapped[list["Student"]] = relationship(back_populates="group", cascade="all, delete-orphan")


class Student(Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("student_groups.id", ondelete="CASCADE"))
    matricule: Mapped[str] = mapped_column(String(30), unique=True)
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    group: Mapped[StudentGroup] = relationship(back_populates="students")


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("department_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(20))
    capacity: Mapped[int] = mapped_column(Integer)
    equipment: Mapped[list] = mapped_column(JSON, default=list)
    building: Mapped[str] = mapped_column(String(40), default="A")
    floor: Mapped[int] = mapped_column(Integer, default=0)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False)  # usable by other departments
    unavailability: Mapped[dict] = mapped_column(JSON, default=dict)  # {"SAT": [["08:00","11:00"]]}


class Teacher(Base):
    __tablename__ = "teachers"
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    phone: Mapped[str] = mapped_column(String(30), default="")
    grade: Mapped[str] = mapped_column(String(20))
    specialty: Mapped[str] = mapped_column(String(120), default="")
    authorized_levels: Mapped[list] = mapped_column(JSON, default=list)
    max_groups: Mapped[int] = mapped_column(Integer, default=6)
    weekly_hours: Mapped[float] = mapped_column(Float, default=12.0)  # teaching capacity
    unavailability: Mapped[dict] = mapped_column(JSON, default=dict)  # hard
    avoid: Mapped[dict] = mapped_column(JSON, default=dict)  # soft preferences
    office_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    qualifications: Mapped[list["TeacherQualification"]] = relationship(
        back_populates="teacher", cascade="all, delete-orphan")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Module(Base):
    __tablename__ = "modules"
    __table_args__ = (UniqueConstraint("department_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    program_id: Mapped[int | None] = mapped_column(ForeignKey("programs.id", ondelete="RESTRICT"), nullable=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    level: Mapped[str] = mapped_column(String(4))
    semester: Mapped[str] = mapped_column(String(4))
    n_course: Mapped[int] = mapped_column(Integer, default=1)
    n_td: Mapped[int] = mapped_column(Integer, default=1)
    n_tp: Mapped[int] = mapped_column(Integer, default=0)
    n_online: Mapped[int] = mapped_column(Integer, default=0)
    # {"COURSE": {"type": "LECTURE_HALL", "equipment": ["projector"]}, "TD": {...}, "TP": {...}}
    room_requirements: Mapped[dict] = mapped_column(JSON, default=dict)
    coefficient: Mapped[int] = mapped_column(Integer, default=1)
    exam_duration_min: Mapped[int] = mapped_column(Integer, default=90)
    program: Mapped[Program | None] = relationship()
    qualifications: Mapped[list["TeacherQualification"]] = relationship(
        back_populates="module", cascade="all, delete-orphan")


class TeacherQualification(Base):
    __tablename__ = "teacher_qualifications"
    __table_args__ = (UniqueConstraint("teacher_id", "module_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id", ondelete="CASCADE"))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    session_types: Mapped[list] = mapped_column(JSON, default=lambda: ["COURSE", "TD", "TP", "ONLINE"])
    teacher: Mapped[Teacher] = relationship(back_populates="qualifications")
    module: Mapped[Module] = relationship(back_populates="qualifications")


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict | list | str | int | float | None] = mapped_column(JSON)


class Timetable(Base):
    __tablename__ = "timetables"
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160))
    period: Mapped[str] = mapped_column(String(10))  # odd | even
    academic_year: Mapped[str] = mapped_column(String(9))
    mode: Mapped[str] = mapped_column(String(10), default="normal")  # normal | ramadan | baseline
    status: Mapped[str] = mapped_column(String(20))  # OPTIMAL | FEASIBLE | PARTIAL | INFEASIBLE
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    source_timetable_id: Mapped[int | None] = mapped_column(
        ForeignKey("timetables.id", ondelete="SET NULL"), nullable=True)
    slots: Mapped[list] = mapped_column(JSON)  # snapshot [{"start":"08:00","end":"09:30"}]
    days: Mapped[list] = mapped_column(JSON)
    weights: Mapped[dict] = mapped_column(JSON, default=dict)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    sessions: Mapped[list["ScheduledSession"]] = relationship(
        back_populates="timetable", cascade="all, delete-orphan")


class ScheduledSession(Base):
    __tablename__ = "scheduled_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    timetable_id: Mapped[int] = mapped_column(ForeignKey("timetables.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id", ondelete="RESTRICT"))
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=True)
    session_type: Mapped[str] = mapped_column(String(10))
    unit_key: Mapped[str] = mapped_column(String(80))
    occurrence: Mapped[int] = mapped_column(Integer, default=0)
    day: Mapped[str] = mapped_column(String(3))
    slot: Mapped[int] = mapped_column(Integer)
    origin: Mapped[str] = mapped_column(String(12), default="optimizer")  # optimizer|manual|baseline
    timetable: Mapped[Timetable] = relationship(back_populates="sessions")
    module: Mapped[Module] = relationship()
    teacher: Mapped[Teacher] = relationship()
    room: Mapped[Room | None] = relationship()
    groups: Mapped[list[StudentGroup]] = relationship(secondary="scheduled_session_groups")


class ScheduledSessionGroup(Base):
    __tablename__ = "scheduled_session_groups"
    session_id: Mapped[int] = mapped_column(
        ForeignKey("scheduled_sessions.id", ondelete="CASCADE"), primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True)


class UnscheduledSession(Base):
    __tablename__ = "unscheduled_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    timetable_id: Mapped[int] = mapped_column(ForeignKey("timetables.id", ondelete="CASCADE"), index=True)
    unit_key: Mapped[str] = mapped_column(String(80))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    session_type: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(Text, default="")


class RoomReservation(Base):
    __tablename__ = "room_reservations"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    date: Mapped[date | None] = mapped_column(Date, nullable=True)  # one-off reservation
    day: Mapped[str | None] = mapped_column(String(3), nullable=True)  # weekly reservation
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
    purpose: Mapped[str] = mapped_column(String(200), default="")
    replacement_id: Mapped[int | None] = mapped_column(
        ForeignKey("replacement_sessions.id", ondelete="CASCADE"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ReplacementSession(Base):
    __tablename__ = "replacement_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    timetable_id: Mapped[int | None] = mapped_column(ForeignKey("timetables.id", ondelete="SET NULL"), nullable=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id", ondelete="CASCADE"))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    group_id: Mapped[int] = mapped_column(ForeignKey("student_groups.id", ondelete="CASCADE"))
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    session_type: Mapped[str] = mapped_column(String(10))
    date: Mapped[date] = mapped_column(Date)
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
    score: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(12), default="confirmed")
    reason: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    teacher: Mapped[Teacher] = relationship()
    module: Mapped[Module] = relationship()
    group: Mapped[StudentGroup] = relationship()
    room: Mapped[Room | None] = relationship()


class ExamPlan(Base):
    __tablename__ = "exam_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160))
    academic_year: Mapped[str] = mapped_column(String(9))
    period: Mapped[str] = mapped_column(String(10))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20))
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    exams: Mapped[list["ExamSession"]] = relationship(back_populates="plan", cascade="all, delete-orphan")


class ExamSession(Base):
    __tablename__ = "exam_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("exam_plans.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
    plan: Mapped[ExamPlan] = relationship(back_populates="exams")
    module: Mapped[Module] = relationship()
    allocations: Mapped[list["ExamRoomAllocation"]] = relationship(
        back_populates="exam", cascade="all, delete-orphan")
    invigilations: Mapped[list["ExamInvigilation"]] = relationship(
        back_populates="exam", cascade="all, delete-orphan")


class ExamRoomAllocation(Base):
    __tablename__ = "exam_room_allocations"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id", ondelete="CASCADE"), index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="RESTRICT"))
    group_id: Mapped[int] = mapped_column(ForeignKey("student_groups.id", ondelete="CASCADE"))
    n_students: Mapped[int] = mapped_column(Integer)
    student_ids: Mapped[list] = mapped_column(JSON, default=list)
    exam: Mapped[ExamSession] = relationship(back_populates="allocations")
    room: Mapped[Room] = relationship()
    group: Mapped[StudentGroup] = relationship()


class ExamInvigilation(Base):
    __tablename__ = "exam_invigilations"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id", ondelete="CASCADE"), index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="RESTRICT"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(12), default="invigilator")
    exam: Mapped[ExamSession] = relationship(back_populates="invigilations")
    teacher: Mapped[Teacher] = relationship()
    room: Mapped[Room] = relationship()


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    role: Mapped[str] = mapped_column(String(12))  # admin | planner | viewer
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 of the bearer token
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=_now, server_default=func.current_timestamp())
    username: Mapped[str] = mapped_column(String(60), default="system")
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(40), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class SecurityEvent(Base):
    __tablename__ = "security_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=_now)
    severity: Mapped[str] = mapped_column(String(10))  # info | warning | critical
    event: Mapped[str] = mapped_column(String(60))
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class ExportRecord(Base):
    __tablename__ = "export_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=_now)
    filename: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(40))
    fmt: Mapped[str] = mapped_column(String(6))
    sha256: Mapped[str] = mapped_column(String(64))
    username: Mapped[str] = mapped_column(String(60), default="")
