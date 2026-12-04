from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import normalize_uid_rfid


class OrdemProducaoCreate(BaseModel):
    numero_op: str = Field(min_length=1, max_length=50)
    produto: str = Field(min_length=1, max_length=150)
    descricao: str | None = Field(default=None, max_length=2000)
    quantidade_planejada: int = Field(gt=0)
    uid_rfid: str | None = Field(default=None, max_length=64)

    motor_passos_por_volta: int | None = Field(default=None, gt=0, le=100000)
    motor_microsteps: int | None = Field(default=None, gt=0, le=256)
    motor_velocidade: Decimal | None = Field(default=None, ge=0, le=100000)
    motor_aceleracao: Decimal | None = Field(default=None, ge=0, le=100000)
    motor_sentido: Literal["HORARIO", "ANTI_HORARIO"] | None = None

    @field_validator("numero_op", "produto")
    @classmethod
    def strip_required(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Campo obrigatorio nao pode ser vazio.")
        return cleaned

    @field_validator("uid_rfid")
    @classmethod
    def validate_uid(cls, v: str | None) -> str | None:
        return normalize_uid_rfid(v)


class OrdemProducaoUpdate(BaseModel):
    produto: str | None = Field(default=None, min_length=1, max_length=150)
    descricao: str | None = Field(default=None, max_length=2000)
    quantidade_planejada: int | None = Field(default=None, gt=0)
    uid_rfid: str | None = Field(default=None, max_length=64)
    status: Literal["PENDENTE", "EM_ANDAMENTO", "CONCLUIDA", "CANCELADA"] | None = None

    motor_passos_por_volta: int | None = Field(default=None, gt=0, le=100000)
    motor_microsteps: int | None = Field(default=None, gt=0, le=256)
    motor_velocidade: Decimal | None = Field(default=None, ge=0, le=100000)
    motor_aceleracao: Decimal | None = Field(default=None, ge=0, le=100000)
    motor_sentido: Literal["HORARIO", "ANTI_HORARIO"] | None = None

    @field_validator("uid_rfid")
    @classmethod
    def validate_uid(cls, v: str | None) -> str | None:
        return normalize_uid_rfid(v)


class OrdemProducaoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero_op: str
    produto: str
    descricao: str | None
    quantidade_planejada: int
    uid_rfid: str | None
    motor_passos_por_volta: int | None
    motor_microsteps: int | None
    motor_velocidade: Decimal | None
    motor_aceleracao: Decimal | None
    motor_sentido: str | None
    status: str
    criada_em: datetime
    atualizada_em: datetime


class PaginatedOrdemProducao(BaseModel):
    items: list[OrdemProducaoOut]
    total: int
    page: int
    page_size: int
