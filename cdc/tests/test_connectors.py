from pathlib import Path
from unittest.mock import patch

from cdc.register_connectors import CONNECTOR_SPECIFICATIONS, connector_config, register


def test_users_connector_excludes_password_hash(tmp_path: Path):
    env_file = tmp_path / "usuarios.env"
    env_file.write_text(
        "POSTGRES_DB=usuarios_db\nPOSTGRES_USER=usuarios_app\nPOSTGRES_PASSWORD=test-only\n",
        encoding="utf-8",
    )

    config = connector_config("usuarios", "usuarios", "usuarios-db", str(env_file))

    assert config["table.include.list"] == "public.usuarios"
    assert config["plugin.name"] == "pgoutput"
    assert config["column.exclude.list"] == "public.usuarios.password_hash"
    assert config["publication.autocreate.mode"] == "disabled"
    assert config["signal.data.collection"] == "public.debezium_signal"


def test_connectors_use_distinct_slots_and_db_credentials(tmp_path: Path):
    env_file = tmp_path / "ventas.env"
    env_file.write_text(
        "POSTGRES_DB=ventas_db\nPOSTGRES_USER=ventas_app\nPOSTGRES_PASSWORD=test-only\n"
        "DEBEZIUM_POSTGRES_USER=ventas_cdc\nDEBEZIUM_POSTGRES_PASSWORD=cdc-only\n",
        encoding="utf-8",
    )

    config = connector_config(
        "ventas",
        ("ventas", "ventas_items", "debezium_signal"),
        "ventas-db",
        str(env_file),
    )

    assert config["database.hostname"] == "ventas-db"
    assert config["database.dbname"] == "ventas_db"
    assert config["database.user"] == "ventas_cdc"
    assert config["database.password"] == "cdc-only"
    assert config["table.include.list"] == "public.ventas,public.ventas_items,public.debezium_signal"
    assert config["slot.name"] == "ecommerce_ventas_cdc"
    assert config["publication.autocreate.mode"] == "disabled"
    assert config["signal.data.collection"] == "public.debezium_signal"
    assert "column.exclude.list" not in config


def test_existing_three_connectors_are_preserved_and_sales_captures_lines():
    names = tuple(specification[0] for specification in CONNECTOR_SPECIFICATIONS)
    sales = next(specification for specification in CONNECTOR_SPECIFICATIONS if specification[0] == "ventas-postgres")

    assert names == ("usuarios-postgres", "productos-postgres", "ventas-postgres")
    assert tuple(specification[2] for specification in CONNECTOR_SPECIFICATIONS) == (
        ("usuarios", "debezium_signal"),
        ("productos", "debezium_signal"),
        ("ventas", "ventas_items", "debezium_signal"),
    )
    assert sales[2] == ("ventas", "ventas_items", "debezium_signal")


def test_register_does_not_put_unchanged_connector_config():
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"name":"usuarios-postgres","tasks.max":"1"}'

    with patch("cdc.register_connectors.urlopen", return_value=Response()) as urlopen:
        register("usuarios-postgres", {"tasks.max": "1"})

    assert urlopen.call_count == 1
    assert urlopen.call_args.args[0].endswith("/connectors/usuarios-postgres/config")
