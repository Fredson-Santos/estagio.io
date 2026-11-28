"""last_seen_at em jobs e remoção das tabelas users/tracked_jobs

Revision ID: 0004_last_seen
Revises: 0003_v1
Create Date: 2026-11-28 20:00:00.000000

- jobs.last_seen_at: última vez que o scraper confirmou a vaga na origem.
  Backfill com scraped_at para que vagas antigas não confirmadas possam expirar.
- users / tracked_jobs: nunca usadas (o tracker do frontend usa localStorage).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import Enum as SQLEnum

revision: str = "0004_last_seen"
down_revision: Union[str, None] = "0003_v1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE jobs SET last_seen_at = scraped_at WHERE last_seen_at IS NULL")

    op.drop_index("ix_tracked_jobs_user_id", table_name="tracked_jobs")
    op.drop_table("tracked_jobs")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TYPE IF EXISTS trackingstatus")


def downgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("plan", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table(
        "tracked_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("external_url", sa.String(length=1000), nullable=True),
        sa.Column("external_title", sa.String(length=255), nullable=True),
        sa.Column("external_company", sa.String(length=255), nullable=True),
        sa.Column("external_logo", sa.String(length=1000), nullable=True),
        sa.Column(
            "status",
            SQLEnum(
                "SAVED", "APPLIED", "INTERVIEW", "OFFER", "HIRED", "REJECTED",
                name="trackingstatus",
            ),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("tracked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tracked_jobs_user_id", "tracked_jobs", ["user_id"])
    op.drop_column("jobs", "last_seen_at")
