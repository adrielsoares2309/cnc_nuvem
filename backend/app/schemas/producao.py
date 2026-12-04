from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


MotivoParadaLiteral = Literal[
    "FALTA_MATERIAL",
    "AJUSTE_DE_MAQUINA",
    "FALHA_EQUIPAMENTO",
    "MANUTENCAO",
    "FALTA_OPERADOR",
    "PARADA_PROGRAMADA",
    "OUTRO",
]


class ResultadoProducaoCreate(BaseModel):
    inicio_periodo: datetime
    fim_periodo: datetime | None = None
    quantidade_aprovada: int = Field(default=0, ge=0)
    quantidade_refugada: int = Field(default=0, ge=0)
    tempo_produtivo_segundos: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_dates(self) -> "ResultadoProducaoCreate":
        if self.fim_periodo is not None and self.fim_periodo <= self.inicio_periodo:
            raise ValueError("fim_periodo deve ser posterior a inicio_periodo.")
        return self


class ResultadoProducaoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    op_id: int
    inicio_periodo: datetime
    fim_periodo: datetime | None
    quantidade_aprovada: int
    quantidade_refugada: int
    quantidade_total: int = 0
    tempo_produtivo_segundos: int
    criado_em: datetime

    @model_validator(mode="after")
    def compute_total(self) -> "ResultadoProducaoOut":
        self.quantidade_total = self.quantidade_aprovada + self.quantidade_refugada
        return self


class EventoParadaCreate(BaseModel):
    op_id: int
    inicio_parada: datetime | None = None
    fim_parada: datetime | None = None
    motivo: MotivoParadaLiteral
    observacao: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self) -> "EventoParadaCreate":
        if (
            self.inicio_parada is not None
            and self.fim_parada is not None
            and self.fim_parada <= self.inicio_parada
        ):
            raise ValueError("fim_parada deve ser posterior a inicio_parada.")
        return self


class EventoParadaClose(BaseModel):
    fim_parada: datetime | None = None
    observacao: str | None = Field(default=None, max_length=2000)


class EventoParadaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    op_id: int
    inicio_parada: datetime
    fim_parada: datetime | None
    motivo: str
    observacao: str | None
    duracao_segundos: int | None = None
    criado_em: datetime

    @model_validator(mode="after")
    def compute_duration(self) -> "EventoParadaOut":
        if self.fim_parada is not None:
            self.duracao_segundos = int((self.fim_parada - self.inicio_parada).total_seconds())
        else:
            self.duracao_segundos = None
        return self


class ParadaPorMotivoOut(BaseModel):
    motivo: str
    quantidade_paradas: int
    total_segundos: int


class OpMetricsOut(BaseModel):
    op_id: int
    numero_op: str
    produto: str
    status: str
    quantidade_planejada: int
    quantidade_aprovada: int
    quantidade_refugada: int
    quantidade_total: int
    atingimento_pct: float | None
    indice_refugo_pct: float | None
    tempo_produtivo_segundos: int
    tempo_parado_segundos: int
    paradas_em_andamento: int
    tempo_ciclo_medio_segundos: float | None
    disponibilidade_pct: float | None = None
    disponibilidade_observacao: str = (
        "Indisponivel: calendario produtivo / tempo programado nao configurado."
    )
    paradas_por_motivo: list[ParadaPorMotivoOut]


class ProductionSummaryOut(BaseModel):
    total_ops: int
    ops_pendentes: int
    ops_em_andamento: int
    ops_concluidas: int
    ops_canceladas: int
    quantidade_planejada_total: int
    quantidade_aprovada_total: int
    quantidade_refugada_total: int
    quantidade_produzida_total: int
    indice_refugo_pct: float | None
    tempo_produtivo_segundos_total: int
    tempo_parado_segundos_total: int
    paradas_em_andamento: int
    dispositivos_online: int
    dispositivos_total: int
