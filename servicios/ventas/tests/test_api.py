from datetime import datetime, timedelta, timezone
import json

import httpx
import jwt
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import IncidenciaCompensacion, Venta

JWT_SECRET = "test-secret-for-jwt-signing-only-123456"


def auth_headers(user_id=9, *, secret=JWT_SECRET, expiry=30):
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=expiry)},
        secret,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def product_payload(product_id=4, stock=12, price="10.25"):
    return {"id": product_id, "nombre": "Producto", "precio": price, "stock": stock}


def test_create_sale_deducts_stock_and_returns_current_price(test_client):
    client, fake, database_url = test_client
    adjustments = []

    def products(request):
        if request.method == "GET":
            return httpx.Response(200, json=product_payload())
        adjustments.append(request.read().decode())
        return httpx.Response(200, json=product_payload(stock=10))

    fake["handler"] = products
    response = client.post("/ventas", json={"usuario_id": 9, "items": [{"producto_id": 4, "cantidad": 2}]}, headers=auth_headers())
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["total"] == "20.50"
    assert data["estado"] == "completada"
    assert data["items"] == [{"producto_id": 4, "cantidad": 2, "precio_unitario": "10.25"}]
    assert adjustments == ['{"ajuste":-2}']
    engine = create_engine(database_url)
    with Session(engine) as db:
        assert db.scalar(select(Venta).where(Venta.id == data["id"])).estado == "completada"
    engine.dispose()


def test_stock_shortage_does_not_create_sale(test_client):
    client, fake, database_url = test_client
    fake["handler"] = lambda request: httpx.Response(200, json=product_payload(stock=1))
    response = client.post("/ventas", json={"usuario_id": 9, "items": [{"producto_id": 4, "cantidad": 2}]}, headers=auth_headers())
    assert response.status_code == 409
    engine = create_engine(database_url)
    with Session(engine) as db:
        assert db.scalar(select(Venta.id)) is None
    engine.dispose()


def test_failure_after_first_adjustment_compensates_and_cancels(test_client):
    client, fake, database_url = test_client
    calls = []

    def products(request):
        if request.method == "GET":
            return httpx.Response(200, json=product_payload(request.url.path.endswith("/4") and 4 or 5))
        body = request.read().decode()
        calls.append((request.url.path, body))
        if request.url.path.endswith("/5/stock") and body == '{"ajuste":-1}':
            return httpx.Response(409, json={"detail": "insufficient stock"})
        return httpx.Response(200, json={"ok": True})

    fake["handler"] = products
    response = client.post("/ventas", json={"usuario_id": 9, "items": [
        {"producto_id": 4, "cantidad": 2}, {"producto_id": 5, "cantidad": 1}
    ]}, headers=auth_headers())
    assert response.status_code == 409, response.text
    assert "Venta 1 cancelada." in response.json()["detail"]
    assert calls[-1] == ("/productos/4/stock", '{"ajuste":2}')
    engine = create_engine(database_url)
    with Session(engine) as db:
        sale = db.scalar(select(Venta).where(Venta.id == 1))
        assert sale.estado == "cancelada"
    engine.dispose()


def test_failed_compensation_is_recorded_and_returns_500(test_client):
    client, fake, database_url = test_client

    def products(request):
        if request.method == "GET":
            return httpx.Response(200, json=product_payload())
        adjustment = request.read().decode()
        if adjustment == '{"ajuste":-2}':
            return httpx.Response(200, json={})
        return httpx.Response(503, json={"detail": "down"})

    fake["handler"] = products
    # Two products: first decrement succeeds, second fails, compensation of first fails.
    def products_two(request):
        if request.method == "GET":
            return httpx.Response(200, json=product_payload(product_id=5 if request.url.path.endswith("/5") else 4))
        if request.url.path.endswith("/5/stock"):
            return httpx.Response(409)
        return httpx.Response(200) if request.read().decode() == '{"ajuste":-2}' else httpx.Response(503)

    fake["handler"] = products_two
    response = client.post("/ventas", json={"usuario_id": 9, "items": [
        {"producto_id": 4, "cantidad": 2}, {"producto_id": 5, "cantidad": 1}
    ]}, headers=auth_headers())
    assert response.status_code == 500
    engine = create_engine(database_url)
    with Session(engine) as db:
        sale = db.scalar(select(Venta).where(Venta.id == 1))
        issue = db.scalar(select(IncidenciaCompensacion).where(IncidenciaCompensacion.venta_id == 1))
        assert sale.estado == "cancelada"
        assert issue.producto_id == 4
        assert issue.cantidad_pendiente == 2
    engine.dispose()


def test_products_unavailable_returns_503_without_sale(test_client):
    client, fake, database_url = test_client
    fake["handler"] = lambda request: httpx.Response(503)
    response = client.post("/ventas", json={"usuario_id": 9, "items": [{"producto_id": 4, "cantidad": 1}]}, headers=auth_headers())
    assert response.status_code == 503


def test_malformed_product_response_returns_503(test_client):
    client, fake, _ = test_client
    fake["handler"] = lambda request: httpx.Response(200, json=product_payload(price="not-a-price"))
    response = client.post("/ventas", json={"usuario_id": 9, "items": [{"producto_id": 4, "cantidad": 1}]}, headers=auth_headers())
    assert response.status_code == 503


def test_list_and_get_sales(test_client):
    client, fake, _ = test_client
    fake["handler"] = lambda request: httpx.Response(200, json=product_payload())
    created = client.post("/ventas", json={"usuario_id": 9, "items": [{"producto_id": 4, "cantidad": 1}]}, headers=auth_headers())
    assert created.status_code == 201
    sale_id = created.json()["id"]
    assert client.get(f"/ventas/{sale_id}").json()["items"][0]["producto_id"] == 4
    assert len(client.get("/ventas", params={"usuario_id": 9}).json()) == 1
    assert client.get("/ventas", params={"usuario_id": 10}).json() == []


def test_invalid_sale_payload_is_rejected(test_client):
    client, _, _ = test_client
    response = client.post("/ventas", json={"usuario_id": 0, "items": []}, headers=auth_headers())
    assert response.status_code == 422


def test_post_sale_requires_valid_token_matching_user_and_leaves_reads_public(test_client):
    client, fake, _ = test_client
    fake["handler"] = lambda request: httpx.Response(200, json=product_payload())
    payload = {"usuario_id": 9, "items": [{"producto_id": 4, "cantidad": 1}]}

    assert client.post("/ventas", json=payload).status_code == 401
    assert client.post("/ventas", json=payload, headers=auth_headers(expiry=-1)).status_code == 401
    assert client.post("/ventas", json=payload, headers=auth_headers(user_id=10)).status_code == 403
    assert client.get("/ventas", params={"usuario_id": 9}).status_code == 200


def test_request_log_has_required_fields_and_does_not_contain_authorization(test_client, caplog):
    client, _, _ = test_client
    with caplog.at_level("INFO", logger="ecommerce.request"):
        response = client.post(
            "/ventas", json={"usuario_id": 9, "items": [{"producto_id": 4, "cantidad": 1}]}
        )
    assert response.status_code == 401
    record = next(record.message for record in caplog.records if record.name == "ecommerce.request")
    event = json.loads(record)
    assert set(event) == {"timestamp", "servicio", "endpoint", "metodo", "status_code", "duracion_ms"}
    assert event["servicio"] == "ventas" and event["status_code"] == 401
    assert "Bearer" not in record and JWT_SECRET not in record


def test_cors_preflight_is_logged_and_allows_authorization_header(test_client, caplog):
    client, _, _ = test_client
    with caplog.at_level("INFO", logger="ecommerce.request"):
        response = client.options(
            "/ventas",
            headers={
                "Origin": "http://localhost:8080",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
    assert response.status_code == 200
    assert "authorization" in response.headers["access-control-allow-headers"].lower()
    event = json.loads(next(record.message for record in caplog.records if record.name == "ecommerce.request"))
    assert event["metodo"] == "OPTIONS" and event["status_code"] == 200
