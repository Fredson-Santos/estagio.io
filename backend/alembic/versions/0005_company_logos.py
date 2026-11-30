"""company_logos: logos hospedados pelo site

Revision ID: 0005_company_logos
Revises: 0004_last_seen
Create Date: 2026-11-30 00:00:00.000000

A Abler entrega o logo como link S3 assinado que expira em 15 minutos. O scraper baixa
o arquivo na coleta e o site passa a servi-lo em /logos/<hash>.<ext>.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_company_logos"
down_revision: Union[str, None] = "0004_last_seen"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "company_logos",
        sa.Column("hash", sa.String(length=32), nullable=False),
        sa.Column("content_type", sa.String(length=50), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("hash"),
    )
    # Links S3 assinados já expiraram (validade de 15 min): só geram imagem quebrada.
    # Sem logo, o site mostra as iniciais; a próxima coleta grava o logo hospedado.
    op.execute("UPDATE jobs SET company_logo = NULL WHERE company_logo LIKE '%X-Amz-Expires=%'")


def downgrade() -> None:
    op.drop_table("company_logos")
