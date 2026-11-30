import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import Settings
from app.main import create_app
from tests.settings import TestSettings as TestConfig


@pytest.fixture
def clear_test_db_environment(monkeypatch):
    for name in tuple(os.environ):
        if name.casefold().startswith("test_db_"):
            monkeypatch.delenv(name, raising=False)


@pytest.fixture
def test_client(clear_test_db_environment):
    settings = TestConfig()
    app = create_app(
        Settings(
            database_url=settings.database_url.render_as_string(hide_password=False),
            jwt_secret="test-secret-for-jwt-signing-only-123456",
        )
    )
    with TestClient(app) as client:
        cleanup_engine = create_engine(settings.database_url)
        try:
            with cleanup_engine.begin() as connection:
                connection.execute(text("TRUNCATE TABLE usuarios RESTART IDENTITY CASCADE"))
            yield client
        finally:
            cleanup_engine.dispose()


@pytest.fixture
def test_settings(clear_test_db_environment):
    return TestConfig()


@pytest.fixture
def settings_env_text():
    return (
        "TEST_DB_HOST=127.0.0.1\n"
        "TEST_DB_PORT=15433\n"
        "TEST_DB_NAME=usuarios_test_db\n"
        "TEST_DB_USER=usuarios_test_app\n"
        "TEST_DB_PASSWORD=local-test-password\n"
    )
