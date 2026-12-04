from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import normalize_uid_rfid
from app.schemas.ordem_producao import OrdemProducaoOut
from app.schemas.producao import OpMetricsOut


class RfidAssociationCreate(BaseModel):
    op_id: int
    uid_rfid: str = Field(min_length=4, max_length=64)

    @field_validator("uid_rfid")
    @classmethod
    def validate_uid(cls, v: str) -> str:
        normalized = normalize_uid_rfid(v)
        if not normalized:
            raise ValueError("UID RFID obrigatorio.")
        return normalized


class EventoRfidOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: str | None
    device_id: str
    uid_rfid: str
    op_id: int | None
    numero_op: str | None = None
    produto: str | None = None
    resultado: str
    detalhe: str | None
    occurred_at: datetime | None
    received_at: datetime


class RfidLookupOut(BaseModel):
    uid_rfid: str
    associada: bool
    ordem: OrdemProducaoOut | None = None
    metricas: OpMetricsOut | None = None


class CurrentProcessOut(BaseModel):
    estado: str  # AGUARDANDO_LEITURA | OP_IDENTIFICADA | TAG_NAO_CADASTRADA | OP_INCOMPATIVEL
    evento_rfid: EventoRfidOut | None = None
    ordem: OrdemProducaoOut | None = None
    metricas: OpMetricsOut | None = None
    ultimo_comando_motor: dict | None = None
