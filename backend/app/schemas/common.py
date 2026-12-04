import re

UID_HEX_PATTERN = re.compile(r"^[0-9A-F]{4,32}$")

OP_STATUS_VALUES = ("PENDENTE", "EM_ANDAMENTO", "CONCLUIDA", "CANCELADA")
MOTOR_SENTIDO_VALUES = ("HORARIO", "ANTI_HORARIO")
PERFIL_VALUES = ("OPERADOR", "GESTOR", "ADMIN")
MOTIVOS_PARADA_OFICIAIS = (
    "FALTA_MATERIAL",
    "AJUSTE_DE_MAQUINA",
    "FALHA_EQUIPAMENTO",
    "MANUTENCAO",
    "FALTA_OPERADOR",
    "PARADA_PROGRAMADA",
    "OUTRO",
)


def normalize_uid_rfid(raw_uid: str | None) -> str | None:
    """Normaliza UID RFID hexadecimal preservando zeros a esquerda (maiusculo, sem separadores)."""
    if raw_uid is None:
        return None
    cleaned = re.sub(r"[\s:\-]+", "", raw_uid.strip()).upper()
    if not cleaned:
        return None
    if not UID_HEX_PATTERN.match(cleaned) or len(cleaned) % 2 != 0:
        raise ValueError(
            "UID RFID invalido: informe entre 4 e 32 caracteres hexadecimais (0-9, A-F) em quantidade par."
        )
    return cleaned
