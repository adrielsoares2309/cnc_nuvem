from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    usuario: str = Field(min_length=1, max_length=80)
    senha: str = Field(min_length=1, max_length=256)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    usuario: str
    perfil: Literal["OPERADOR", "GESTOR", "ADMIN"]
    ativo: bool
    criada_em: datetime
    atualizada_em: datetime


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserSummary


class LogoutResponse(BaseModel):
    message: str = "Sessao encerrada."
