from app.core.config import get_settings


def topic_prefix() -> str:
    return get_settings().mqtt_topic_prefix.rstrip("/")


def topic_motor_config_set(device_id: str) -> str:
    return f"{topic_prefix()}/{device_id}/config/set"


def topic_motor_commands(device_id: str) -> str:
    return f"{topic_prefix()}/{device_id}/comandos"


def topic_event_ack(device_id: str) -> str:
    return f"{topic_prefix()}/{device_id}/eventos/ack"


def subscription_topics() -> list[tuple[str, int]]:
    prefix = topic_prefix()
    topics: list[tuple[str, int]] = [
        (f"{prefix}/+/eventos", 1),
        (f"{prefix}/+/metricas", 1),
        (f"{prefix}/+/config/ack", 1),
        (f"{prefix}/+/status", 0),
        (f"{prefix}/+/availability", 1),
    ]
    legacy = get_settings().mqtt_legacy_rfid_topic.strip()
    if legacy:
        topics.append((legacy, 0))
    return topics


def extract_device_id_from_topic(topic: str) -> tuple[str | None, str | None]:
    """
    Extrai (device_id, subtopic) de topicos no formato:
    producao/dispositivos/{device_id}/{subtopic...}
    """
    prefix = topic_prefix() + "/"
    if not topic.startswith(prefix):
        return None, None
    rest = topic[len(prefix) :]
    parts = rest.split("/", 1)
    if len(parts) < 2 or not parts[0]:
        return None, None
    return parts[0], parts[1]
