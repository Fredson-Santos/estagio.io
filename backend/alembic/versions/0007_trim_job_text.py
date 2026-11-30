"""tira espaços do início e do fim de título e empresa

Revision ID: 0007_trim_job_text
Revises: 0006_job_courses
Create Date: 2026-11-30 12:00:00.000000

Fontes mandavam " PagBank" e títulos com espaço no fim: aparecia na tela e bagunçava a
ordenação por empresa. A ingestão passou a limpar os textos; aqui limpa o que já está gravado.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007_trim_job_text"
down_revision: Union[str, None] = "0006_job_courses"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE jobs SET company = trim(company) WHERE company <> trim(company)")
    op.execute("UPDATE jobs SET title = trim(title) WHERE title <> trim(title)")


def downgrade() -> None:
    # Não há como restaurar os espaços removidos (e não há motivo para isso)
    pass
