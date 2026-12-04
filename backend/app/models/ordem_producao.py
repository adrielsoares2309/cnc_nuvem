from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.comando_dispositivo import ComandoDispositivo
    from app.models.evento_parada import EventoParada
    from app.models.evento_rfid import EventoRfid
    from app.models.resultado_producao import ResultadoProducao


class OrdemProducao(Base):
    __tablename__ = "ordens_producao"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    numero_op: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    produto: Mapped[str] = mapped_column(String(150), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantidade_planejada: Mapped[int] = mapped_column(Integer, nullable=False)
    uid_rfid: Mapped[str | None] = mapped_column(String(32), nullable=True)

    motor_passos_por_volta: Mapped[int | None] = mapped_column(Integer, nullable=True)
    motor_microsteps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    motor_velocidade: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    motor_aceleracao: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    motor_sentido: Mapped[str | None] = mapped_column(String(20), nullable=True)

    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'PENDENTE'"))
    criada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    atualizada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    resultados: Mapped[list["ResultadoProducao"]] = relationship(
        back_populates="ordem", passive_deletes="all"
    )
    paradas: Mapped[list["EventoParada"]] = relationship(
        back_populates="ordem", passive_deletes="all"
    )
    eventos_rfid: Mapped[list["EventoRfid"]] = relationship(
        back_populates="ordem", passive_deletes="all"
    )
    comandos: Mapped[list["ComandoDispositivo"]] = relationship(
        back_populates="ordem", passive_deletes="all"
    )

    __table_args__ = (
        CheckConstraint("quantidade_planejada > 0", name="ck_ordens_qtd_planejada"),
        CheckConstraint(
            "motor_passos_por_volta IS NULL OR motor_passos_por_volta > 0",
            name="ck_ordens_motor_passos",
        ),
        CheckConstraint(
            "motor_microsteps IS NULL OR motor_microsteps > 0",
            name="ck_ordens_motor_microsteps",
        ),
        CheckConstraint(
            "motor_velocidade IS NULL OR motor_velocidade >= 0",
            name="ck_ordens_motor_velocidade",
        ),
        CheckConstraint(
            "motor_aceleracao IS NULL OR motor_aceleracao >= 0",
            name="ck_ordens_motor_aceleracao",
        ),
        CheckConstraint(
            "motor_sentido IS NULL OR motor_sentido IN ('HORARIO', 'ANTI_HORARIO')",
            name="ck_ordens_motor_sentido",
        ),
        CheckConstraint(
            "status IN ('PENDENTE', 'EM_ANDAMENTO', 'CONCLUIDA', 'CANCELADA')",
            name="ck_ordens_status",
        ),
        Index(
            "uq_ordens_uid_rfid",
            "uid_rfid",
            unique=True,
            postgresql_where=text("uid_rfid IS NOT NULL"),
        ),
        Index("ix_ordens_status", "status"),
    )
