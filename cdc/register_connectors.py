"""Registra idempotentemente los conectores PostgreSQL en Kafka Connect."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CONNECT_URL = os.environ.get("CONNECT_URL", "http://localhost:8083").rstrip("/")


def read_env(path: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip().strip("\"'")
    return values


def connector_config(
    service: str,
    tables: str | tuple[str, ...],
    db_host: str,
    env_path: str,
) -> dict[str, str]:
    env = read_env(env_path)
    selected_tables = (tables,) if isinstance(tables, str) else tables
    cdc_user = env.get("DEBEZIUM_POSTGRES_USER", env["POSTGRES_USER"])
    cdc_password = env.get("DEBEZIUM_POSTGRES_PASSWORD", env["POSTGRES_PASSWORD"])
    config = {
        "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
        "tasks.max": "1",
        "database.hostname": db_host,
        "database.port": "5432",
        "database.user": cdc_user,
        "database.password": cdc_password,
        "database.dbname": env["POSTGRES_DB"],
        "topic.prefix": "ecommerce.cdc",
        "plugin.name": "pgoutput",
        "table.include.list": ",".join(f"public.{table}" for table in selected_tables),
        "slot.name": f"ecommerce_{service}_cdc",
        "publication.name": f"ecommerce_publication_{service}",
        # La publicación se mantiene y ajusta de forma explícita para que el
        # usuario CDC no necesite ser dueño de las tablas.
        "publication.autocreate.mode": "disabled",
        "snapshot.mode": "initial",
        "decimal.handling.mode": "string",
        "include.schema.changes": "false",
    }
    if "usuarios" in selected_tables:
        config["column.exclude.list"] = "public.usuarios.password_hash"
    config["signal.data.collection"] = "public.debezium_signal"
    return config


def wait_for_connect() -> None:
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        try:
            with urlopen(f"{CONNECT_URL}/connectors", timeout=3):
                return
        except (OSError, URLError):
            time.sleep(3)
    raise TimeoutError("Kafka Connect no estuvo disponible en 240 segundos.")


def register(name: str, config: dict[str, str]) -> None:
    current_config: dict[str, str] | None = None
    try:
        with urlopen(f"{CONNECT_URL}/connectors/{name}/config", timeout=10) as response:
            current_config = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code != 404:
            raise RuntimeError(f"No se pudo leer la configuraciÃ³n del conector {name}: HTTP {error.code}") from None

    if current_config is not None:
        current_config.pop("name", None)
        if current_config == config:
            print(f"Conector {name} ya estaba actualizado; no se modifica.", flush=True)
            return

    payload = json.dumps(config).encode("utf-8")
    request = Request(
        f"{CONNECT_URL}/connectors/{name}/config",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    try:
        with urlopen(request, timeout=20) as response:
            if response.status not in (200, 201):
                raise RuntimeError(f"Kafka Connect rechazó el conector {name}: HTTP {response.status}")
    except HTTPError as error:
        raise RuntimeError(f"Kafka Connect rechazó el conector {name}: HTTP {error.code}") from None


CONNECTOR_SPECIFICATIONS = (
    (
        "usuarios-postgres",
        "usuarios",
        ("usuarios", "debezium_signal"),
        "usuarios-db",
        "/run/config/usuarios.env",
    ),
    (
        "productos-postgres",
        "productos",
        ("productos", "debezium_signal"),
        "productos-db",
        "/run/config/productos.env",
    ),
    (
        "ventas-postgres",
        "ventas",
        ("ventas", "ventas_items", "debezium_signal"),
        "ventas-db",
        "/run/config/ventas.env",
    ),
)


def main() -> None:
    wait_for_connect()
    for name, service, tables, host, env_path in CONNECTOR_SPECIFICATIONS:
        register(name, connector_config(service, tables, host, env_path))
        print(f"Conector {name} registrado.", flush=True)


if __name__ == "__main__":
    main()
