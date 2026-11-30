from app.config import Settings
from app.main import create_app


def test_openapi_documents_money_as_string_with_fixed_decimal_pattern(test_settings):
    app = create_app(Settings(database_url=str(test_settings.database_url)))
    schema = app.openapi()
    price_schema = schema["components"]["schemas"]["ProductCreate"]["properties"]["precio"]

    assert price_schema["type"] == "string"
    assert price_schema["pattern"] == r"^[0-9]{1,8}(?:\.[0-9]{1,2})?$"
    assert price_schema["examples"] == ["19", "19.9", "19.99", "00000019.99"]


def test_openapi_documents_money_output_and_utc_datetime(test_settings):
    app = create_app(Settings(database_url=str(test_settings.database_url)))
    schema = app.openapi()
    product_schema = schema["components"]["schemas"]["ProductResponse"]["properties"]

    assert product_schema["precio"]["type"] == "string"
    assert "2 decimales" in product_schema["precio"]["description"]
    timestamp = product_schema["fecha_creacion"]
    assert timestamp["type"] == "string"
    assert timestamp["format"] == "date-time"
    assert timestamp["examples"] == ["2026-09-28T14:30:00Z", "2026-09-28T14:30:00.123456Z"]


def test_openapi_lists_product_endpoints_and_expected_errors(test_settings):
    app = create_app(Settings(database_url=str(test_settings.database_url)))
    schema = app.openapi()
    paths = schema["paths"]
    assert {"post", "get"} <= set(paths["/productos"])
    assert "get" in paths["/productos/{id}"]
    assert "put" in paths["/productos/{id}/stock"]
    assert "409" in paths["/productos/{id}/stock"]["put"]["responses"]
    assert "404" in paths["/productos/{id}"]["get"]["responses"]
