import asyncio
from contextlib import asynccontextmanager
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.routes import auth, devices, events, health, motor, ops, production, rfid, users
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.realtime import realtime_broker
from app.mqtt.client import mqtt_service
from app.workers.background import run_background_workers

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    loop = asyncio.get_running_loop()
    realtime_broker.attach_loop(loop)
    stop_event = asyncio.Event()

    mqtt_service.start()
    worker_task = asyncio.create_task(run_background_workers(stop_event))
    logger.info("CNC Cloud API started on %s:%s", settings.app_host, settings.app_port)
    try:
        yield
    finally:
        stop_event.set()
        try:
            await asyncio.wait_for(worker_task, timeout=5.0)
        except asyncio.TimeoutError:
            worker_task.cancel()
        mqtt_service.stop()
        logger.info("CNC Cloud API shutdown completed")


def create_app() -> FastAPI:
    application = FastAPI(
        title="Sistema CNC em Nuvem — API",
        description=(
            "API central de integracao entre dispositivos ESP32 (MQTT), "
            "PostgreSQL e interface ERP React/Vite para supervisao de Ordens de Producao por RFID."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
    )

    @application.middleware("http")
    async def attach_request_id(request: Request, call_next):
        request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response

    register_exception_handlers(application)

    # Health check na raiz e no prefixo da API
    application.include_router(health.router)
    api_prefix = settings.api_prefix.rstrip("/")
    application.include_router(health.router, prefix=api_prefix)
    application.include_router(auth.router, prefix=api_prefix)
    application.include_router(users.router, prefix=api_prefix)
    application.include_router(ops.router, prefix=api_prefix)
    application.include_router(rfid.router, prefix=api_prefix)
    application.include_router(production.router, prefix=api_prefix)
    application.include_router(devices.router, prefix=api_prefix)
    application.include_router(motor.router, prefix=api_prefix)
    application.include_router(events.router, prefix=api_prefix)

    return application


app = create_app()
