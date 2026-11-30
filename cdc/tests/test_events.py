from cdc.events import normalize_event


def test_insert_has_contract_format():
    result = normalize_event(
        {
            "op": "c",
            "ts_ms": 1793470500000,
            "source": {"table": "ventas"},
            "after": {"id": 123, "total": "59.90"},
        }
    )

    assert result == {
        "operacion": "INSERT",
        "tabla": "ventas",
        "timestamp": "2026-10-31T18:15:00.000Z",
        "datos": {"id": 123, "total": "59.90"},
    }


def test_update_is_normalized():
    result = normalize_event(
        {
            "op": "u",
            "ts_ms": 1793470500000,
            "source": {"table": "productos"},
            "after": {"id": 7, "stock": 4},
        }
    )
    assert result is not None
    assert result["operacion"] == "UPDATE"
    assert result["tabla"] == "productos"


def test_schema_enabled_debezium_payload_is_normalized():
    result = normalize_event(
        {
            "schema": {"type": "struct"},
            "payload": {
                "op": "c",
                "ts_ms": 1793470500000,
                "source": {"table": "usuarios"},
                "after": {"id": 8, "nombre": "Prueba"},
            },
        }
    )

    assert result is not None
    assert result["operacion"] == "INSERT"
    assert result["tabla"] == "usuarios"
    assert result["datos"] == {"id": 8, "nombre": "Prueba"}


def test_snapshot_and_delete_are_ignored():
    base = {"ts_ms": 1793470500000, "source": {"table": "usuarios"}, "after": {"id": 1}}
    assert normalize_event({**base, "op": "r"}) is None
    assert normalize_event({**base, "op": "d"}) is None


def test_sales_item_insert_is_normalized_to_additive_topic():
    result = normalize_event(
        {
            "op": "c",
            "ts_ms": 1793470500000,
            "source": {"table": "ventas_items"},
            "after": {"id": 9, "venta_id": 123, "producto_id": 7, "cantidad": 2},
        }
    )

    assert result is not None
    assert result["operacion"] == "INSERT"
    assert result["tabla"] == "ventas_items"
    assert result["datos"]["id"] == 9


def test_sales_item_update_is_normalized():
    result = normalize_event(
        {
            "op": "u",
            "ts_ms": 1793470500000,
            "source": {"table": "ventas_items"},
            "after": {"id": 9, "venta_id": 123, "producto_id": 7, "cantidad": 3},
        }
    )

    assert result is not None
    assert result["operacion"] == "UPDATE"
    assert result["tabla"] == "ventas_items"
