"""jobs.courses: cursos da vaga calculados na ingestão

Revision ID: 0006_job_courses
Revises: 0005_company_logos
Create Date: 2026-11-30 03:00:00.000000

Base das landing pages /estagio/<curso>. Calcular na consulta (unaccent + regex na
descrição) levava ~45s. A migration preenche as vagas existentes.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.services.courses import encode_courses, match_courses

revision: str = "0006_job_courses"
down_revision: Union[str, None] = "0005_company_logos"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("courses", sa.String(length=500), nullable=True))

    bind = op.get_bind()
    jobs = sa.table(
        "jobs",
        sa.column("id", sa.Uuid()),
        sa.column("title", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("courses", sa.String()),
    )
    rows = bind.execute(sa.select(jobs.c.id, jobs.c.title, jobs.c.description)).all()
    for job_id, title, description in rows:
        value = encode_courses(match_courses(title, description))
        if value:
            bind.execute(sa.update(jobs).where(jobs.c.id == job_id).values(courses=value))


def downgrade() -> None:
    op.drop_column("jobs", "courses")
