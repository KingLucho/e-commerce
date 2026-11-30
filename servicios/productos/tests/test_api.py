from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.settings import TestSettings as TestConfig


def _product(name="Teclado", price="19.99", **fields):
    return {"nombre": name, "precio": price, **fields}


def test_create_product_uses_defaults_normalizes_and_returns_database_timestamp(test_client):
    response = test_client.post(
        "/productos",
        json=_product("  Teclado  ", "19.9", categoria="  INFORMATICA  "),
    )
    assert response.status_code == 201
    product = response.json()
    assert product["nombre"] == "Teclado"
    assert product["categoria"] == "informatica"
    assert product["stock"] == 0
    assert product["precio"] == "19.90"
    assert product["fecha_creacion"].endswith("Z")
    assert "+00:00" not in product["fecha_creacion"]


def test_create_preserves_nullable_description_and_empty_string(test_client):
    null_description = test_client.post("/productos", json=_product("Null", "0", descripcion=None))
    empty_description = test_client.post("/productos", json=_product("Empty", "1", descripcion=""))
    assert null_description.status_code == empty_description.status_code == 201
    assert null_description.json()["descripcion"] is None
    assert empty_description.json()["descripcion"] == ""
    assert null_description.json()["precio"] == "0.00"


def test_unknown_input_fields_are_rejected(test_client):
    response = test_client.post("/productos", json=_product(extra="no permitido"))
    assert response.status_code == 422


def test_request_log_contains_required_fields(test_client, caplog):
    with caplog.at_level("INFO", logger="ecommerce.request"):
        response = test_client.get("/health")
    assert response.status_code == 200
    message = next(record.message for record in caplog.records if record.name == "ecommerce.request")
    event = json.loads(message)
    assert set(event) == {"timestamp", "servicio", "endpoint", "metodo", "status_code", "duracion_ms"}
    assert event["servicio"] == "productos" and event["status_code"] == 200


def test_name_and_category_validation(test_client):
    for body in [
        _product("   ", "1"),
        _product("x" * 151, "1"),
        _product("Nombre", "1", categoria="  "),
        _product("Nombre", "1", categoria="x" * 51),
        _product("Nombre", "1", stock=-1),
        _product("Nombre", "1", stock=2_147_483_648),
        _product("Nombre", "1", stock=1.0),
    ]:
        assert test_client.post("/productos", json=body).status_code == 422


def test_money_input_is_strict_decimal_and_within_numeric_range(test_client):
    for invalid in [
        19.99,
        19,
        "19.990",
        "19.999",
        "000000019.99",
        "+19.99",
        "-0.00",
        "1.999E1",
        ".99",
        "19.",
        "١٩.٩٩",
        "100000000",
    ]:
        assert test_client.post("/productos", json=_product("Producto", invalid)).status_code == 422
    assert test_client.post("/productos", json=_product("Producto", " 00000019.99 ")).status_code == 201


def test_detail_list_and_filters_are_persisted_and_ordered(test_client):
    low = test_client.post("/productos", json=_product("A", "10.00", categoria=" Oficina ")).json()
    test_client.post("/productos", json=_product("B", "20.00", categoria="oficina"))
    test_client.post("/productos", json=_product("C", "30.00", categoria="jardin"))

    detail = test_client.get(f"/productos/{low['id']}")
    assert detail.status_code == 200
    assert detail.json() == low

    all_products = test_client.get("/productos")
    assert all_products.status_code == 200
    assert [product["id"] for product in all_products.json()] == [1, 2, 3]

    filtered = test_client.get(
        "/productos",
        params={"categoria": " OFICINA ", "precio_min": "10", "precio_max": "20"},
    )
    assert [product["nombre"] for product in filtered.json()] == ["A", "B"]
    assert test_client.get("/productos?categoria=missing").json() == []
    assert test_client.get("/productos?categorai=oficina").status_code == 422


def test_invalid_filters_and_ids_return_validation_errors(test_client):
    assert test_client.get("/productos?categoria=%20%20").status_code == 422
    assert test_client.get("/productos?precio_min=20&precio_max=10").status_code == 422
    assert test_client.get("/productos?precio_min=19.999").status_code == 422
    for product_id in ("0", "-1", "2147483648", "1.5"):
        assert test_client.get(f"/productos/{product_id}").status_code == 422
    assert test_client.get("/productos/2147483647").status_code == 404


def test_stock_adjustment_and_rejection_cases(test_client):
    product = test_client.post("/productos", json=_product("Stock", "3", stock=5)).json()
    product_id = product["id"]

    updated = test_client.put(f"/productos/{product_id}/stock", json={"ajuste": 2})
    assert updated.status_code == 200
    assert updated.json()["stock"] == 7
    assert test_client.put(f"/productos/{product_id}/stock", json={"ajuste": -8}).status_code == 409
    assert test_client.put(f"/productos/{product_id}/stock", json={"ajuste": 0}).status_code == 422
    assert test_client.put(f"/productos/{product_id}/stock", json={"ajuste": 1.5}).status_code == 422
    assert test_client.put(f"/productos/2147483647/stock", json={"ajuste": 1}).status_code == 404
    assert test_client.get(f"/productos/{product_id}").json()["stock"] == 7


def test_stock_overflow_returns_422_without_persisting_a_change(test_client):
    product = test_client.post(
        "/productos",
        json=_product("Máximo", "1", stock=2_147_483_647),
    ).json()
    response = test_client.put(f"/productos/{product['id']}/stock", json={"ajuste": 1})
    assert response.status_code == 422
    persisted = test_client.get(f"/productos/{product['id']}").json()
    assert persisted["stock"] == 2_147_483_647


def test_concurrent_decrements_never_make_stock_negative(test_client, test_settings):
    product = test_client.post("/productos", json=_product("Concurrencia", "1", stock=10)).json()
    app = create_app(
        Settings(database_url=test_settings.database_url.render_as_string(hide_password=False))
    )
    clients = [TestClient(app), TestClient(app)]
    barrier = Barrier(2)

    try:
        for client in clients:
            client.__enter__()

        def request(client):
            barrier.wait(timeout=5)
            return client.put(f"/productos/{product['id']}/stock", json={"ajuste": -7})

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(request, clients))
    finally:
        for client in clients:
            client.__exit__(None, None, None)

    assert sorted(response.status_code for response in responses) == [200, 409]
    final = test_client.get(f"/productos/{product['id']}").json()
    assert final["stock"] == 3
    assert final["stock"] >= 0
