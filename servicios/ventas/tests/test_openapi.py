from app.config import Settings
from app.main import create_app


def test_sales_paths_are_documented():
    app = create_app(Settings(
        database_url="postgresql+psycopg://unused:unused@localhost/unused",
        jwt_secret="test-secret-for-jwt-signing-only-123456",
    ))
    paths = app.openapi()["paths"]
    assert "/ventas" in paths
    assert "/ventas/{id}" in paths
    assert "post" in paths["/ventas"]
    assert "get" in paths["/ventas/{id}"]
