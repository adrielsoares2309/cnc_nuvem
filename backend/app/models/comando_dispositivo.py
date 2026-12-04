from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.ordem_producao import OrdemProducao


class ComandoDispositivo(Base):
    __tablename__ = "comandos_dispositivo"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    command_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    op_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ordens_producao.id", ondelete="RESTRICT"), nullable=True
    )
    device_id: Mapped[str] = mapped_column(String(80), nullable=False)
    config_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    command_type: Mapped[str] = mapped_column(
        String(40), nullable=False, server_default=text("'MOTOR_CONFIG'")
    )
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'PENDING'")
    )
    tentativas: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    ack_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    ordem: Mapped["OrdemProducao | None"] = relationship(back_populates="comandos")

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'PUBLISHED', 'APPLIED', 'REJECTED', 'TIMEOUT', 'FAILED')",
            name="ck_comandos_status",
        ),
        CheckConstraint("tentativas >= 0", name="ck_comandos_tentativas"),
        Index("ix_comandos_status", "status", "criado_em"),
        Index("ix_comandos_device", "device_id", "criado_em"),
    )
