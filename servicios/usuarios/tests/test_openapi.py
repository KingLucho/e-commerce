from app.config import Settings
from app.main import create_app


def test_openapi_documents_user_routes_and_contract_fields(test_settings):
    app = create_app(Settings(
        database_url=test_settings.database_url.render_as_string(hide_password=False),
        jwt_secret="test-secret-for-jwt-signing-only-123456",
    ))
    schema = app.openapi()
    paths = schema["paths"]
    assert {"post", "get"} <= set(paths["/usuarios"])
    assert {"get", "put"} <= set(paths["/usuarios/{id}"])
    post_schema = paths["/usuarios"]["post"]
    assert "201" in post_schema["responses"]
    assert "409" in post_schema["responses"]
    assert post_schema["responses"]["422"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "HTTPValidationError"
    )
    update_schema = paths["/usuarios/{id}"]["put"]
    assert "201" in update_schema["responses"]
    assert "409" in update_schema["responses"]
    assert "404" in paths["/usuarios/{id}"]["get"]["responses"]
    update_input = schema["components"]["schemas"]["UserUpdate"]["properties"]
    assert update_input["nombre"]["type"] == "string"
    assert update_input["email"]["type"] == "string"
    assert update_input["password"]["type"] == "string"
    country_types = {part.get("type") for part in update_input["pais"]["anyOf"]}
    assert country_types == {"string", "null"}
    assert schema["components"]["schemas"]["UserCreatedResponse"]["properties"].keys() == {
        "id", "nombre", "email", "fecha_registro"
    }
    assert "password" not in str(schema["components"]["schemas"]["UserResponse"])
