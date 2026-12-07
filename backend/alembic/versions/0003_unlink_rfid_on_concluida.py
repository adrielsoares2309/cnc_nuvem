"""Unlink uid_rfid from already concluded OPs so tags can be reused

Revision ID: 0003_unlink_rfid_on_concluida
Revises: 0002_widen_motor_sentido
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0003_unlink_rfid_on_concluida"
down_revision: Union[str, None] = "0002_widen_motor_sentido"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE ordens_producao
        SET uid_rfid = NULL
        WHERE status = 'CONCLUIDA' AND uid_rfid IS NOT NULL;
        """
    )


def downgrade() -> None:
    # Nao e possivel restaurar automaticamente UIDs ja liberados apos conclusao
    pass
