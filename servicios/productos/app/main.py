from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import Base
from app.models import Producto  # noqa: F401 - registra el modelo en Base.metadata
from app.request_logging import log_request
from app.routers.productos import create_router


def create_app(settings: Settings) -> FastAPI:
    engine = create_engine(settings.database_url)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=True,
        expire_on_commit=False,
    )

    def get_db():
        with session_factory() as session:
            yield session

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        Base.metadata.create_all(bind=engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Servicio Productos", version="1.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.web_origins.split(",") if origin.strip()],
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def request_logging(request, call_next):
        return await log_request(request, call_next, "productos")

    app.include_router(create_router(get_db))

    @app.get("/health", tags=["Salud"])
    def health() -> dict[str, str]:
        return {"status": "healthy", "service": "productos"}

    return app


def build_app() -> FastAPI:
    """Entrypoint used by Uvicorn's --factory option."""
    return create_app(Settings())
