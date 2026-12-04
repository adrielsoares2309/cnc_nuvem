from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Dispositivo(Base):
    __tablename__ = "dispositivos"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    device_id: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    tipo: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'DESCONHECIDO'"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'UNKNOWN'"))
    status_origem: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_boot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_sequence_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    ultimo_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    __table_args__ = (
        CheckConstraint(
            "tipo IN ('RFID', 'PRODUCAO', 'MOTOR', 'HIBRIDO', 'DESCONHECIDO')",
            name="ck_dispositivos_tipo",
        ),
        CheckConstraint(
            "status IN ('ONLINE', 'OFFLINE', 'UNKNOWN')",
            name="ck_dispositivos_status",
        ),
    )
