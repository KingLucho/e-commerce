"""Genera un resumen de ventas con métricas consultadas directamente del DWH."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import psycopg


DAILY_SQL = """
SELECT COALESCE(SUM(f.total_linea), 0)::numeric(14, 2),
       COUNT(DISTINCT f.venta_id),
       COALESCE(SUM(f.cantidad), 0)
FROM dim_tiempo t
LEFT JOIN fact_ventas f ON f.fecha_id = t.fecha_id
WHERE t.fecha = %s
"""

PREVIOUS_SQL = """
SELECT COALESCE(SUM(f.total_linea), 0)::numeric(14, 2)
FROM dim_tiempo t
LEFT JOIN fact_ventas f ON f.fecha_id = t.fecha_id
WHERE t.fecha = %s
"""

WEEK_SQL = """
WITH days AS (
    SELECT generate_series(%s::date - 7, %s::date - 1, interval '1 day')::date AS day
), daily AS (
    SELECT t.fecha, SUM(f.total_linea)::numeric AS revenue
    FROM dim_tiempo t
    JOIN fact_ventas f ON f.fecha_id = t.fecha_id
    WHERE t.fecha BETWEEN %s::date - 7 AND %s::date - 1
    GROUP BY t.fecha
)
SELECT COALESCE(AVG(COALESCE(daily.revenue, 0)), 0)::numeric(14, 2)
FROM days LEFT JOIN daily ON daily.fecha = days.day
"""

TOP_PRODUCT_SQL = """
SELECT p.nombre, SUM(f.cantidad)::bigint
FROM fact_ventas f
JOIN dim_tiempo t ON t.fecha_id = f.fecha_id
JOIN dim_producto p ON p.producto_id = f.producto_id
WHERE t.fecha = %s
GROUP BY p.producto_id, p.nombre
ORDER BY SUM(f.cantidad) DESC, p.nombre
LIMIT 1
"""


def get_metrics(report_date: date) -> dict[str, object]:
    options = {
        "host": os.environ.get("DWH_HOST", "dwh-db"),
        "port": int(os.environ.get("DWH_PORT", "5432")),
        "dbname": os.environ["POSTGRES_DB"],
        "user": os.environ["POSTGRES_USER"],
        "password": os.environ["POSTGRES_PASSWORD"],
        "connect_timeout": 10,
    }
    with psycopg.connect(**options) as connection, connection.cursor() as cursor:
        cursor.execute(DAILY_SQL, (report_date,))
        revenue, order_count, units = cursor.fetchone()
        cursor.execute(PREVIOUS_SQL, (report_date.fromordinal(report_date.toordinal() - 1),))
        previous_revenue = cursor.fetchone()[0]
        cursor.execute(WEEK_SQL, (report_date, report_date, report_date, report_date))
        weekly_average = cursor.fetchone()[0]
        cursor.execute(TOP_PRODUCT_SQL, (report_date,))
        top_product = cursor.fetchone()

    revenue = Decimal(revenue)
    previous_revenue = Decimal(previous_revenue)
    weekly_average = Decimal(weekly_average)
    return {
        "date": report_date.isoformat(),
        "revenue": revenue,
        "order_count": int(order_count),
        "units": int(units),
        "previous_revenue": previous_revenue,
        "weekly_average": weekly_average,
        "top_product": top_product[0] if top_product else None,
        "top_product_units": int(top_product[1]) if top_product else 0,
        "alert": weekly_average > 0 and revenue < weekly_average * Decimal("0.8"),
    }


def money(value: Decimal) -> str:
    return f"{value:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def narrative(metrics: dict[str, object]) -> str:
    if metrics["order_count"] == 0 and metrics["alert"]:
        allowed = "No hubo ventas y los ingresos quedaron por debajo del promedio semanal."
    elif metrics["order_count"] == 0:
        allowed = "No hubo ventas durante la jornada."
    elif metrics["alert"]:
        allowed = "Las ventas quedaron por debajo del promedio semanal."
    else:
        allowed = "La jornada registró actividad de ventas."

    prompt = (
        "Redacta el resumen en español. Devuelve exactamente una de estas frases, sin "
        "añadir información ni puntuación adicional:\n"
        "- No hubo ventas y los ingresos quedaron por debajo del promedio semanal.\n"
        "- No hubo ventas durante la jornada.\n"
        "- Las ventas quedaron por debajo del promedio semanal.\n"
        "- La jornada registró actividad de ventas.\n"
        "Elige únicamente la frase que corresponda a estos datos:\n"
        + json.dumps({key: str(value) for key, value in metrics.items()}, ensure_ascii=False)
    )
    body = json.dumps({
        "model": os.environ.get("OLLAMA_MODEL", "llama3.2:1b"),
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 80},
    }).encode("utf-8")
    request = Request(
        f"{os.environ.get('OLLAMA_URL', 'http://ollama:11434').rstrip('/')}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=300) as response:
            generated = json.loads(response.read().decode("utf-8")).get("response", "")
    except (URLError, TimeoutError, json.JSONDecodeError):
        return allowed
    generated = re.sub(r"\s+", " ", generated).strip().strip('"“”')
    if generated != allowed:
        return allowed
    return generated


def render_report(metrics: dict[str, object]) -> str:
    previous = metrics["previous_revenue"]
    comparison = (
        f"{money(metrics['revenue'] - previous)} frente al día anterior"
        if previous == 0
        else f"{(metrics['revenue'] - previous) / previous * 100:+.1f}% frente al día anterior"
    )
    lines = [
        f"# Resumen ejecutivo — {metrics['date']}",
        "",
        "## Resumen ejecutivo",
        narrative(metrics),
        "",
        "## Ventas",
        f"- Total del día: **{money(metrics['revenue'])}**.",
        f"- Comparación: **{comparison}** (día anterior: {money(previous)}).",
        f"- Pedidos: **{metrics['order_count']}**; unidades: **{metrics['units']}**.",
        "",
        "## Producto más vendido",
    ]
    if metrics["top_product"] is None:
        lines.append("No se registraron ventas de productos en esta fecha.")
    else:
        lines.append(f"**{metrics['top_product']}**, con **{metrics['top_product_units']} unidades**.")
    lines.extend([
        "",
        "## Referencia semanal",
        f"Promedio diario de ingresos de los siete días anteriores (incluye días sin ventas): **{money(metrics['weekly_average'])}**.",
    ])
    if metrics["alert"]:
        lines.extend(["", "## Alerta", "Los ingresos del día cayeron más de un 20% respecto al promedio diario de los siete días anteriores."])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fecha", type=date.fromisoformat, default=date.today(), help="Fecha del informe (AAAA-MM-DD)")
    report_date = parser.parse_args().fecha
    metrics = get_metrics(report_date)
    report_dir = Path(os.environ.get("REPORT_DIR", "agente/resumenes"))
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"resumen_{report_date.isoformat()}.md"
    path.write_text(render_report(metrics), encoding="utf-8")
    print(f"Informe generado: {path}")


if __name__ == "__main__":
    main()
