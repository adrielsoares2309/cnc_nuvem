from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.ordem_producao import OrdemProducao


class ResultadoProducao(Base):
    __tablename__ = "resultados_producao"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    op_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ordens_producao.id", ondelete="RESTRICT"), nullable=False
    )
    inicio_periodo: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fim_periodo: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quantidade_aprovada: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    quantidade_refugada: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    tempo_produtivo_segundos: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    ordem: Mapped["OrdemProducao"] = relationship(back_populates="resultados")

    __table_args__ = (
        CheckConstraint("quantidade_aprovada >= 0", name="ck_resultados_qtd_aprovada"),
        CheckConstraint("quantidade_refugada >= 0", name="ck_resultados_qtd_refugada"),
        CheckConstraint("tempo_produtivo_segundos >= 0", name="ck_resultados_tempo_produtivo"),
        CheckConstraint(
            "fim_periodo IS NULL OR fim_periodo > inicio_periodo",
            name="ck_resultados_periodo",
        ),
        Index("ix_resultados_op_inicio", "op_id", "inicio_periodo"),
    )
