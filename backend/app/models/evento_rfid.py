from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.ordem_producao import OrdemProducao


class EventoRfid(Base):
    __tablename__ = "eventos_rfid"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    message_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    device_id: Mapped[str] = mapped_column(String(80), nullable=False)
    uid_rfid: Mapped[str] = mapped_column(String(32), nullable=False)
    op_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ordens_producao.id", ondelete="RESTRICT"), nullable=True
    )
    resultado: Mapped[str] = mapped_column(String(32), nullable=False)
    detalhe: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    ordem: Mapped["OrdemProducao | None"] = relationship(back_populates="eventos_rfid")

    __table_args__ = (
        CheckConstraint(
            "resultado IN ('OP_IDENTIFICADA', 'TAG_NAO_CADASTRADA', 'OP_INCOMPATIVEL')",
            name="ck_eventos_rfid_resultado",
        ),
        Index("ix_eventos_rfid_received", "received_at"),
        Index("ix_eventos_rfid_uid", "uid_rfid"),
    )
