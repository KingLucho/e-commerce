import os

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import Settings
from app.main import create_app
from tests.settings import TestSettings


@pytest.fixture
def clear_test_db_environment(monkeypatch):
    for name in tuple(os.environ):
        if name.casefold().startswith("test_db_"):
            monkeypatch.delenv(name, raising=False)


@pytest.fixture
def test_settings(clear_test_db_environment):
    return TestSettings()


@pytest.fixture
def test_client(test_settings):
    settings = Settings(
        database_url=test_settings.database_url.render_as_string(hide_password=False),
        productos_api_url="http://productos.test",
        jwt_secret="test-secret-for-jwt-signing-only-123456",
    )
    active_handler = {"handler": lambda request: httpx.Response(503)}

    def dispatch(request):
        return active_handler["handler"](request)

    app = create_app(settings, productos_transport=httpx.MockTransport(dispatch))
    with TestClient(app) as client:
        cleanup_engine = create_engine(settings.database_url)
        try:
            with cleanup_engine.begin() as connection:
                connection.execute(text(
                    "TRUNCATE TABLE incidencias_compensacion, ventas_items, ventas RESTART IDENTITY CASCADE"
                ))
            yield client, active_handler, settings.database_url
        finally:
            cleanup_engine.dispose()
