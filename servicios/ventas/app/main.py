from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import Base
from app.models import IncidenciaCompensacion, Venta, VentaItem  # noqa: F401
from app.request_logging import log_request
from app.routers.ventas import create_router


def create_app(settings: Settings, productos_transport: httpx.BaseTransport | None = None) -> FastAPI:
    engine = create_engine(settings.database_url)
    session_factory = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)
    products_client = httpx.Client(base_url=settings.productos_api_url.rstrip("/"), timeout=5.0,
                                   transport=productos_transport)

    def get_db():
        with session_factory() as session:
            yield session

    def get_products_client() -> httpx.Client:
        return products_client

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        Base.metadata.create_all(bind=engine)
        try:
            yield
        finally:
            products_client.close()
            engine.dispose()

    app = FastAPI(title="Servicio Ventas", version="1.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.web_origins.split(",") if origin.strip()],
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.middleware("http")
    async def request_logging(request, call_next):
        return await log_request(request, call_next, "ventas")

    app.include_router(create_router(get_db, get_products_client, settings.jwt_secret))

    @app.get("/health", tags=["Salud"])
    def health() -> dict[str, str]:
        return {"status": "healthy", "service": "ventas"}

    return app


def build_app() -> FastAPI:
    return create_app(Settings())
