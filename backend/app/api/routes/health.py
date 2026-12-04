from fastapi import APIRouter

from app.database.session import check_database_health
from app.mqtt.client import mqtt_service

router = APIRouter(tags=["Saude"])


@router.get("/health")
def health_check() -> dict:
    db_ok = check_database_health()
    mqtt_ok = mqtt_service.is_connected
    status_value = "ok" if db_ok else "degraded"
    return {
        "status": status_value,
        "database": "connected" if db_ok else "disconnected",
        "mqtt": "connected" if mqtt_ok else "disconnected",
    }
