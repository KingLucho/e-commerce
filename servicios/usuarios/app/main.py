from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import Base
from app.models import Usuario  # noqa: F401 - registra el modelo en Base.metadata
from app.request_logging import log_request
from app.routers.usuarios import create_router


def create_app(settings: Settings) -> FastAPI:
    engine = create_engine(settings.database_url)
    session_factory = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)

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

    app = FastAPI(title="Servicio Usuarios", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.web_origins.split(",") if origin.strip()],
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        return await log_request(request, call_next, "usuarios")

    app.include_router(create_router(get_db, settings.jwt_secret))

    @app.exception_handler(RequestValidationError)
    async def validation_error_without_input(_: Request, exc: RequestValidationError):
        # FastAPI includes rejected input in 422 details; omit it so passwords or
        # complete request bodies cannot be reflected back to clients.
        errors = [{key: value for key, value in error.items() if key != "input"} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})

    @app.get("/health", tags=["Salud"])
    def health() -> dict[str, str]:
        return {"status": "healthy", "service": "usuarios"}

    return app


def build_app() -> FastAPI:
    return create_app(Settings())
