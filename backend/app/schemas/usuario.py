from typing import Literal

from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=150)
    usuario: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    senha: str = Field(min_length=6, max_length=128)
    perfil: Literal["OPERADOR", "GESTOR", "ADMIN"]
    ativo: bool = True


class UserUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=150)
    perfil: Literal["OPERADOR", "GESTOR", "ADMIN"] | None = None
    ativo: bool | None = None
    senha: str | None = Field(default=None, min_length=6, max_length=128)
