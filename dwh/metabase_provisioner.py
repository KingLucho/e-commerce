"""Configura de forma idempotente el datasource y los tres dashboards BI."""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LOGGER = logging.getLogger("dwh.metabase")
BASE_URL = os.environ.get("METABASE_URL", "http://metabase:3000").rstrip("/")


def api(
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    session: str | None = None,
) -> Any:
    headers = {"Accept": "application/json"}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    if session:
        headers["X-Metabase-Session"] = session
    request = Request(BASE_URL + path, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=30) as response:
            contents = response.read()
    except HTTPError as error:
        raise RuntimeError(f"Metabase API {method} {path}: HTTP {error.code}") from None
    except URLError as error:
        raise RuntimeError(f"Metabase API no disponible en {path}: {error.reason}") from None
    if not contents:
        return None
    return json.loads(contents)


def wait_until_ready() -> None:
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        try:
            health = api("/api/health")
            if health and health.get("status") == "ok":
                return
        except (RuntimeError, TimeoutError):
            pass
        time.sleep(5)
    raise TimeoutError("Metabase no quedó lista tras 15 minutos")


def get_session() -> str:
    properties = api("/api/session/properties")
    if properties.get("has-user-setup"):
        response = api(
            "/api/session",
            method="POST",
            payload={
                "username": os.environ["METABASE_ADMIN_EMAIL"],
                "password": os.environ["METABASE_ADMIN_PASSWORD"],
            },
        )
    else:
        token = properties.get("setup-token")
        if not token:
            raise RuntimeError("Metabase no expone setup-token para su inicialización")
        response = api(
            "/api/setup",
            method="POST",
            payload={
                "token": token,
                "user": {
                    "first_name": "E-commerce",
                    "last_name": "Admin",
                    "email": os.environ["METABASE_ADMIN_EMAIL"],
                    "password": os.environ["METABASE_ADMIN_PASSWORD"],
                },
                "prefs": {"site_name": "E-commerce", "site_locale": "es"},
            },
        )
    session = response.get("id") if isinstance(response, dict) else None
    if not session:
        raise RuntimeError("Metabase no devolvió una sesión administrativa")
    return str(session)


def database_id(session: str) -> int:
    response = api("/api/database", session=session)
    databases = response.get("data", response) if isinstance(response, dict) else response
    existing = next(
        (database for database in databases if database.get("name") == "E-commerce DWH"),
        None,
    )
    if existing:
        return int(existing["id"])
    created = api(
        "/api/database",
        method="POST",
        session=session,
        payload={
            "name": "E-commerce DWH",
            "engine": "postgres",
            "details": {
                "host": os.environ.get("DWH_HOST", "dwh-db"),
                "port": int(os.environ.get("DWH_PORT", "5432")),
                "dbname": os.environ.get("DWH_DATABASE", "dwh_db"),
                "user": os.environ["DWH_USER"],
                "password": os.environ["DWH_PASSWORD"],
                "ssl": False,
                "tunnel-enabled": False,
            },
            "is_full_sync": True,
            "is_on_demand": False,
            "auto_run_queries": True,
        },
    )
    return int(created["id"])


def find_by_name(session: str, entity_type: str, name: str) -> dict[str, Any] | None:
    query = urlencode({"type": entity_type, "query": name})
    response = api(f"/api/search?{query}", session=session)
    items = response.get("data", response) if isinstance(response, dict) else response
    return next((item for item in items if item.get("name") == name), None)


def ensure_dashboard(
    session: str, name: str, description: str
) -> int:
    existing = find_by_name(session, "dashboard", name)
    if existing:
        return int(existing["id"])
    created = api(
        "/api/dashboard",
        method="POST",
        session=session,
        payload={"name": name, "description": description},
    )
    return int(created["id"])


def ensure_card(
    session: str,
    db_id: int,
    dashboard_id: int,
    *,
    name: str,
    description: str,
    sql: str,
    display: str,
    dimensions: list[str] | None = None,
    metrics: list[str] | None = None,
) -> int:
    existing = find_by_name(session, "card", name)
    if existing:
        card_id = int(existing["id"])
    else:
        settings: dict[str, Any] = {}
        if dimensions:
            settings["graph.dimensions"] = dimensions
        if metrics:
            settings["graph.metrics"] = metrics
        card = api(
            "/api/card",
            method="POST",
            session=session,
            payload={
                "name": name,
                "description": description,
                "type": "question",
                "display": display,
                "visualization_settings": settings,
                "dataset_query": {
                    "database": db_id,
                    "type": "native",
                    "native": {"query": sql},
                },
            },
        )
        card_id = int(card["id"])

    dashboard = api(f"/api/dashboard/{dashboard_id}", session=session)
    dashcards = dashboard.get("dashcards", [])
    if not any(item.get("card_id") == card_id for item in dashcards):
        positions = [
            {
                "id": item["id"],
                "card_id": item.get("card_id"),
                "row": item.get("row", 0),
                "col": item.get("col", 0),
                "size_x": item.get("size_x", 12),
                "size_y": item.get("size_y", 6),
            }
            for item in dashcards
        ]
        positions.append(
            {
                "id": -1,
                "card_id": card_id,
                "row": 0,
                "col": 0,
                "size_x": 24,
                "size_y": 8,
            }
        )
        api(
            f"/api/dashboard/{dashboard_id}",
            method="PUT",
            session=session,
            payload={"dashcards": positions},
        )
    return card_id


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    wait_until_ready()
    session = get_session()
    db_id = database_id(session)

    dashboard_specs = [
        {
            "name": "¿Qué categoría de producto genera más ingresos?",
            "description": "Suma del importe de las líneas de venta por categoría.",
            "sql": """
                SELECT COALESCE(p.categoria, 'Sin categoría') AS categoria,
                       SUM(f.total_linea) AS ventas_totales
                FROM fact_ventas f
                JOIN dim_producto p USING (producto_id)
                GROUP BY 1
                ORDER BY ventas_totales DESC
            """,
            "display": "bar",
            "dimensions": ["categoria"],
            "metrics": ["ventas_totales"],
            "card_name": "Ingresos por categoría de producto",
        },
        {
            "name": "¿Cómo evolucionan las ventas por semana?",
            "description": "Importe vendido por semana de calendario.",
            "sql": """
                SELECT DATE_TRUNC('week', t.fecha)::date AS semana,
                       SUM(f.total_linea) AS ventas
                FROM fact_ventas f
                JOIN dim_tiempo t USING (fecha_id)
                GROUP BY 1
                ORDER BY semana
            """,
            "display": "line",
            "dimensions": ["semana"],
            "metrics": ["ventas"],
            "card_name": "Ventas por semana",
        },
        {
            "name": "¿Cuál es el ticket promedio por venta?",
            "description": "Promedio del importe total agrupado por venta.",
            "sql": """
                SELECT ROUND(AVG(total_venta), 2) AS ticket_promedio
                FROM (
                    SELECT venta_id, SUM(total_linea) AS total_venta
                    FROM fact_ventas
                    GROUP BY venta_id
                ) ventas
            """,
            "display": "scalar",
            "card_name": "Ticket promedio por venta",
        },
    ]

    for spec in dashboard_specs:
        dashboard_id = ensure_dashboard(
            session, spec["name"], spec["description"]
        )
        ensure_card(
            session,
            db_id,
            dashboard_id,
            name=spec["card_name"],
            description=spec["description"],
            sql=spec["sql"],
            display=spec["display"],
            dimensions=spec.get("dimensions"),
            metrics=spec.get("metrics"),
        )
        LOGGER.info("Dashboard disponible: %s (id=%d)", spec["name"], dashboard_id)

    LOGGER.info("Datasource E-commerce DWH (id=%d) y dashboards listos", db_id)


if __name__ == "__main__":
    main()
