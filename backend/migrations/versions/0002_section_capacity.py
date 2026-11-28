"""sections: maximum capacity per section; a section code is unique within its group

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28

The table is rebuilt in batch mode (SQLite cannot drop an unnamed UNIQUE constraint in place).
All rows are copied; ids and foreign keys are preserved. A backup is taken by the application
before any migration runs.
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _table(with_capacity: bool, unique_cols: tuple) -> sa.Table:
    cols = [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("programs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("level", sa.String(length=4), nullable=False),
        sa.Column("semester", sa.String(length=4), nullable=False),
        sa.Column("section", sa.String(length=10), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
    ]
    if with_capacity:
        cols.append(sa.Column("capacity", sa.Integer(), nullable=True))
    cols.append(sa.Column("academic_year", sa.String(length=9), nullable=False))
    return sa.Table("student_groups", sa.MetaData(), *cols, sa.UniqueConstraint(*unique_cols, name="uq_student_groups_section"))


def upgrade():
    old = _table(False, ("program_id", "level", "academic_year", "code"))
    with op.batch_alter_table("student_groups", copy_from=old, recreate="always") as batch:
        batch.drop_constraint("uq_student_groups_section", type_="unique")
        batch.add_column(sa.Column("capacity", sa.Integer(), nullable=True))
        batch.create_unique_constraint("uq_student_groups_section",
                                       ["program_id", "level", "academic_year", "section", "code"])


def downgrade():
    new = _table(True, ("program_id", "level", "academic_year", "section", "code"))
    with op.batch_alter_table("student_groups", copy_from=new, recreate="always") as batch:
        batch.drop_constraint("uq_student_groups_section", type_="unique")
        batch.drop_column("capacity")
        batch.create_unique_constraint("uq_student_groups_section", ["program_id", "level", "academic_year", "code"])
