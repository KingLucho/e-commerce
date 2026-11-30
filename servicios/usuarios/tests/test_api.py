from sqlalchemy import create_engine, text
import json

import jwt


def _user(nombre="Ada", email="Ada@example.com", password="  clave segura  ", **fields):
    return {"nombre": nombre, "email": email, "password": password, **fields}


def test_create_normalizes_and_never_returns_password_or_country(test_client, test_settings):
    response = test_client.post("/usuarios", json=_user("  Ada Lovelace  ", pais=" España "))
    assert response.status_code == 201
    user = response.json()
    assert user["nombre"] == "Ada Lovelace"
    assert user["email"] == "ada@example.com"
    assert user["fecha_registro"].endswith("Z")
    assert "pais" not in user
    assert "password" not in user and "password_hash" not in user

    engine = create_engine(test_settings.database_url)
    try:
        with engine.connect() as connection:
            password_hash = connection.execute(
                text("SELECT password_hash FROM usuarios WHERE id = :id"), {"id": user["id"]}
            ).scalar_one()
        assert password_hash.startswith("scrypt$16384$8$1$")
        assert "  clave segura  " not in password_hash
    finally:
        engine.dispose()


def test_get_list_and_pagination(test_client):
    first = test_client.post("/usuarios", json=_user("Uno", "uno@example.com")).json()
    test_client.post("/usuarios", json=_user("Dos", "dos@example.com"))
    assert test_client.get(f"/usuarios/{first['id']}").json()["pais"] is None

    page = test_client.get("/usuarios", params={"page": 1, "size": 1}).json()
    assert page["page"] == 1 and page["size"] == 1 and page["total"] == 2
    assert [item["id"] for item in page["items"]] == [1]
    outside = test_client.get("/usuarios", params={"page": 99}).json()
    assert outside == {"items": [], "page": 99, "size": 20, "total": 2}
    assert test_client.get("/usuarios?page=1&size=51").status_code == 422
    assert test_client.get("/usuarios?unexpected=1").status_code == 422


def test_update_partial_country_null_and_upsert_uses_generated_id(test_client):
    created = test_client.post("/usuarios", json=_user(pais="España")).json()
    updated = test_client.put(f"/usuarios/{created['id']}", json={"nombre": " Grace "})
    assert updated.status_code == 200
    assert updated.json()["nombre"] == "Grace"
    assert updated.json()["pais"] == "España"
    assert test_client.put(
        f"/usuarios/{created['id']}", json={"pais": None}
    ).json()["pais"] == "España"

    upsert = test_client.put("/usuarios/100", json=_user("Nuevo", "nuevo@example.com"))
    assert upsert.status_code == 201
    assert upsert.json()["id"] != 100
    assert upsert.json()["pais"] is None


def test_email_conflicts_and_input_validation(test_client):
    test_client.post("/usuarios", json=_user(email="existente@example.com"))
    assert test_client.post(
        "/usuarios", json=_user(email=" EXISTENTE@example.com ")
    ).status_code == 409

    invalid = [
        _user(nombre="   "),
        _user(nombre="x" * 101),
        _user(email="not-an-email"),
        _user(email="x" * 145 + "@example.com"),
        _user(password="short"),
        _user(pais="  "),
        _user(pais="x" * 51),
        {**_user(), "extra": True},
    ]
    for body in invalid:
        assert test_client.post("/usuarios", json=body).status_code == 422

    rejected_password = "hidden7"
    password_response = test_client.post(
        "/usuarios", json=_user(password=rejected_password)
    )
    assert password_response.status_code == 422
    assert rejected_password not in password_response.text

    user_id = test_client.get("/usuarios").json()["items"][0]["id"]
    for body in ({}, {"nombre": None}, {"email": None}, {"password": None}, {"pais": " "}):
        assert test_client.put(f"/usuarios/{user_id}", json=body).status_code == 422
    assert test_client.put("/usuarios/2147483647", json={"nombre": "Solo"}).status_code == 422
    assert test_client.get("/usuarios/2147483647").status_code == 404
    for user_id in ("0", "-1", "2147483648"):
        assert test_client.get(f"/usuarios/{user_id}").status_code == 422


def test_login_issues_hs256_token_for_valid_credentials_and_rejects_invalid(test_client):
    created = test_client.post("/usuarios", json=_user(email="login@example.com", password="clave segura"))
    user_id = created.json()["id"]
    response = test_client.post(
        "/usuarios/login", json={"email": " LOGIN@example.com ", "password": "clave segura"}
    )
    assert response.status_code == 200
    token_data = response.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["expires_in"] == 1800
    assert token_data["usuario_id"] == user_id
    claims = jwt.decode(
        token_data["access_token"], "test-secret-for-jwt-signing-only-123456", algorithms=["HS256"]
    )
    assert claims["sub"] == str(user_id)
    assert claims["exp"] - claims["iat"] == 1800

    invalid = test_client.post(
        "/usuarios/login", json={"email": "login@example.com", "password": "incorrecta"}
    )
    assert invalid.status_code == 401
    assert "password" not in invalid.text


def test_request_log_contains_required_fields_without_password(test_client, caplog):
    with caplog.at_level("INFO", logger="ecommerce.request"):
        response = test_client.post(
            "/usuarios/login", json={"email": "nobody@example.com", "password": "password-hidden"}
        )
    assert response.status_code == 401
    event_text = next(record.message for record in caplog.records if record.name == "ecommerce.request")
    event = json.loads(event_text)
    assert set(event) == {"timestamp", "servicio", "endpoint", "metodo", "status_code", "duracion_ms"}
    assert event["servicio"] == "usuarios" and event["status_code"] == 401
    assert "password-hidden" not in event_text and "nobody@example.com" not in event_text


def test_login_cors_preflight_is_allowed_and_logged(test_client, caplog):
    with caplog.at_level("INFO", logger="ecommerce.request"):
        response = test_client.options(
            "/usuarios/login",
            headers={
                "Origin": "http://localhost:8080",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:8080"
    event = json.loads(next(record.message for record in caplog.records if record.name == "ecommerce.request"))
    assert event["metodo"] == "OPTIONS" and event["status_code"] == 200
