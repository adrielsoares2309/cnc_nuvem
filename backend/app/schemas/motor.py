from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DispositivoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    tipo: str
    status: str
    status_origem: str | None
    last_seen_at: datetime | None
    last_boot_id: str | None
    last_sequence_number: int | None
    ultimo_payload: dict[str, Any] | None
    criado_em: datetime
    atualizado_em: datetime


class MotorConfigUpdateRequest(BaseModel):
    op_id: int
    device_id: str | None = Field(default=None, min_length=1, max_length=80)
    motor_passos_por_volta: int = Field(gt=0, le=100000)
    motor_microsteps: int = Field(default=1, gt=0, le=256)
    motor_velocidade: Decimal = Field(ge=0, le=100000)
    motor_aceleracao: Decimal = Field(default=Decimal("0"), ge=0, le=100000)
    motor_sentido: Literal["HORARIO", "ANTI_HORARIO"] = "HORARIO"


class MotorStopRequest(BaseModel):
    op_id: int | None = None
    device_id: str | None = Field(default=None, min_length=1, max_length=80)
    reason: str = Field(default="PARADA_MANUAL", min_length=1, max_length=160)


class ComandoDispositivoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    command_id: str
    op_id: int | None
    numero_op: str | None = None
    device_id: str
    config_version: int
    command_type: str
    topic: str
    payload_json: dict[str, Any]
    status: str
    tentativas: int
    ack_message: str | None
    created_by_user_id: int | None
    published_at: datetime | None
    acked_at: datetime | None
    criado_em: datetime
    atualizado_em: datetime


class MotorConfigStateOut(BaseModel):
    op_id: int | None = None
    numero_op: str | None = None
    device_id: str
    motor_passos_por_volta: int | None = None
    motor_microsteps: int | None = None
    motor_velocidade: Decimal | None = None
    motor_aceleracao: Decimal | None = None
    motor_sentido: str | None = None
    ultimo_comando: ComandoDispositivoOut | None = None
