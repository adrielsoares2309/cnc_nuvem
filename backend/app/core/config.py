from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8001, alias="APP_PORT")
    api_prefix: str = Field(default="/api/v1", alias="API_PREFIX")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    database_url: str = Field(
        default="postgresql+psycopg://cnc_user:cnc_user@127.0.0.1:5432/cnc_cloud",
        alias="DATABASE_URL",
    )

    mqtt_enabled: bool = Field(default=True, alias="MQTT_ENABLED")
    mqtt_host: str = Field(default="127.0.0.1", alias="MQTT_HOST")
    mqtt_port: int = Field(default=1883, alias="MQTT_PORT")
    mqtt_client_id: str = Field(default="cnc-backend-api", alias="MQTT_CLIENT_ID")
    mqtt_username: str = Field(default="", alias="MQTT_USERNAME")
    mqtt_password: str = Field(default="", alias="MQTT_PASSWORD")
    mqtt_keepalive: int = Field(default=30, alias="MQTT_KEEPALIVE")
    mqtt_topic_prefix: str = Field(default="producao/dispositivos", alias="MQTT_TOPIC_PREFIX")
    mqtt_legacy_rfid_topic: str = Field(default="senai/adriel/rfid", alias="MQTT_LEGACY_RFID_TOPIC")
    mqtt_legacy_rfid_device_id: str = Field(default="rfid-01", alias="MQTT_LEGACY_RFID_DEVICE_ID")
    mqtt_default_motor_device_id: str = Field(default="motor-01", alias="MQTT_DEFAULT_MOTOR_DEVICE_ID")

    device_offline_timeout_seconds: int = Field(default=45, alias="DEVICE_OFFLINE_TIMEOUT_SECONDS")
    motor_command_timeout_seconds: int = Field(default=30, alias="MOTOR_COMMAND_TIMEOUT_SECONDS")
    rfid_dedup_window_seconds: int = Field(default=2, alias="RFID_DEDUP_WINDOW_SECONDS")
    outbox_poll_interval_seconds: float = Field(default=1.0, alias="OUTBOX_POLL_INTERVAL_SECONDS")

    jwt_secret_key: str = Field(default="change-me-in-env", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(default=480, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")

    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://10.129.226.20:5173",
        alias="CORS_ORIGINS",
    )

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
