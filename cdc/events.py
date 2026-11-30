"""Mapeo del envelope Debezium al evento definido por el ejercicio."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

TABLES = frozenset({"usuarios", "productos", "ventas", "ventas_items"})
OPERATIONS = {"c": "INSERT", "u": "UPDATE"}


def normalize_event(envelope: dict[str, Any]) -> dict[str, Any] | None:
    """Devuelve el evento de dominio esperado, ignorando snapshots y deletes."""
    payload = envelope.get("payload")
    if isinstance(payload, dict):
        envelope = payload

    operation = OPERATIONS.get(envelope.get("op"))
    source = envelope.get("source")
    if operation is None or not isinstance(source, dict):
        return None

    table = source.get("table")
    data = envelope.get("after")
    timestamp_ms = envelope.get("ts_ms") or source.get("ts_ms")
    if table not in TABLES or not isinstance(data, dict) or timestamp_ms is None:
        return None

    timestamp = datetime.fromtimestamp(int(timestamp_ms) / 1000, tz=UTC)
    return {
        "operacion": operation,
        "tabla": table,
        "timestamp": timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "datos": data,
    }
