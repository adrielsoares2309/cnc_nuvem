"""Widen ordens_producao.motor_sentido from VARCHAR(10) to VARCHAR(20) to support ANTI_HORARIO (12 chars)

Revision ID: 0002_widen_motor_sentido
Revises: 0001_initial_schema
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_widen_motor_sentido"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "ordens_producao",
        "motor_sentido",
        existing_type=sa.String(length=10),
        type_=sa.String(length=20),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "ordens_producao",
        "motor_sentido",
        existing_type=sa.String(length=20),
        type_=sa.String(length=10),
        existing_nullable=True,
    )
