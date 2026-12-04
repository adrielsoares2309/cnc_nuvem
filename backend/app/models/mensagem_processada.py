from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class MensagemProcessada(Base):
    __tablename__ = "mensagens_processadas"

    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    device_id: Mapped[str] = mapped_column(String(80), nullable=False)
    boot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sequence_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        Index(
            "uq_mensagens_device_boot_seq",
            "device_id",
            "boot_id",
            "sequence_number",
            unique=True,
            postgresql_where=text("boot_id IS NOT NULL AND sequence_number IS NOT NULL"),
        ),
    )
