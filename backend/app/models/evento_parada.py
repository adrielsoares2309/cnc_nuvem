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


class EventoParada(Base):
    __tablename__ = "eventos_parada"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    op_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ordens_producao.id", ondelete="RESTRICT"), nullable=False
    )
    inicio_parada: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fim_parada: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motivo: Mapped[str] = mapped_column(String(100), nullable=False)
    observacao: Mapped[str | None] = mapped_column(Text, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    ordem: Mapped["OrdemProducao"] = relationship(back_populates="paradas")

    __table_args__ = (
        CheckConstraint(
            "fim_parada IS NULL OR fim_parada > inicio_parada",
            name="ck_paradas_periodo",
        ),
        Index("ix_paradas_op_inicio", "op_id", "inicio_parada"),
    )
