"""Reconstruye el esquema estrella Gold desde los eventos Raw Bronze en S3."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import boto3
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

BRONZE_PREFIX = "bronze/"
GOLD_PREFIX = "gold/"
TOPIC_ENTITIES = {
    "ecommerce.cdc.public.usuarios": "usuarios",
    "ecommerce.cdc.public.productos": "productos",
    "ecommerce.cdc.public.ventas": "ventas",
    "ecommerce.cdc.public.ventas_items": "ventas_items",
}
EVENT_SCHEMA = pa.schema(
    [
        ("topic", pa.string()),
        ("partition", pa.int32()),
        ("offset", pa.int64()),
        ("kafka_ts", pa.int64()),
        ("entity", pa.string()),
        ("op", pa.string()),
        ("row_id", pa.string()),
        ("row_json", pa.string()),
        ("source_ts", pa.int64()),
    ]
)
TABLES = ("dim_tiempo", "dim_usuario", "dim_producto", "fact_ventas")
LOGGER = logging.getLogger("cdc.gold")


def list_objects(s3: Any, bucket: str, prefix: str) -> list[dict[str, Any]]:
    return [
        obj
        for page in s3.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=prefix
        )
        for obj in page.get("Contents", [])
    ]


def _event_payload(value: bytes | None) -> dict[str, Any] | None:
    if value is None:
        return None
    event = json.loads(value)
    if event is None:
        return None
    payload = event.get("payload", event)
    return payload if isinstance(payload, dict) else None


def _row_key(key: bytes | None) -> str | None:
    if key is None:
        return None
    decoded = json.loads(key)
    if isinstance(decoded, dict):
        value = decoded.get("id")
        return str(value) if value is not None else None
    return None


def read_bronze_events(s3: Any, bucket: str) -> list[dict[str, Any]]:
    """Lee objetos Bronze y conserva un solo registro por coordenada Kafka."""
    deduplicated: dict[tuple[str, int, int], dict[str, Any]] = {}
    for obj in list_objects(s3, bucket, BRONZE_PREFIX):
        body = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read()
        parquet = pq.read_table(pa.BufferReader(body))
        for row in parquet.to_pylist():
            topic = row["topic"]
            entity = TOPIC_ENTITIES.get(topic)
            if entity is None:
                raise ValueError(f"Topic Bronze no permitido: {topic}")
            payload = _event_payload(row["value"])
            key_id = _row_key(row["key"])
            if payload is None:
                # Un tombstone Kafka sigue a un evento Debezium de borrado.
                op, record, source_ts = "d", None, None
            else:
                op = str(payload.get("op", ""))
                record = payload.get("after")
                if op == "d" and not record:
                    record = payload.get("before")
                if op not in {"c", "u", "r", "d"}:
                    continue
                source_ts = payload.get("source", {}).get("ts_ms")

            row_id = None
            if record is not None and record.get("id") is not None:
                row_id = str(record["id"])
            if row_id is None and payload is not None:
                before = payload.get("before") or {}
                if before.get("id") is not None:
                    row_id = str(before["id"])
            row_id = row_id or key_id
            if row_id is None:
                raise ValueError(
                    f"No se pudo identificar la fila en {topic}"
                    f"[{row['partition']}:{row['offset']}]"
                )

            # Para un DELETE se conserva before y el op para aplicar el tombstone
            # en el estado actual; un tombstone sin value conserva solo la clave.
            data = record
            if data is None and payload is not None:
                data = payload.get("before")
            event_row = {
                "topic": topic,
                "partition": row["partition"],
                "offset": row["offset"],
                "kafka_ts": row["timestamp_ms"],
                "entity": entity,
                "op": op,
                "row_id": row_id,
                "row_json": json.dumps(data, separators=(",", ":"))
                if data is not None
                else None,
                "source_ts": int(source_ts) if source_ts is not None else None,
            }
            deduplicated[(topic, row["partition"], row["offset"])] = event_row
    return list(deduplicated.values())


def build_tables(events: Iterable[dict[str, Any]]) -> tuple[duckdb.DuckDBPyConnection, dict[str, int]]:
    rows = list(events)
    if not rows:
        raise ValueError("No hay eventos Bronze; se evita publicar un Gold vacío")

    conn = duckdb.connect(database=":memory:")
    arrow_events = pa.Table.from_pylist(rows, schema=EVENT_SCHEMA)
    conn.register("bronze_events", arrow_events)
    conn.execute(
        """
        CREATE TEMP VIEW latest_event AS
        SELECT *, row_number() OVER (
            PARTITION BY entity, row_id
            ORDER BY coalesce(source_ts, kafka_ts) DESC NULLS LAST,
                     kafka_ts DESC NULLS LAST, "partition" DESC, "offset" DESC
        ) AS event_rank
        FROM bronze_events
        """
    )
    conn.execute(
        """
        CREATE TEMP VIEW current_rows AS
        SELECT entity, row_id, row_json
        FROM latest_event
        WHERE event_rank = 1 AND op <> 'd' AND row_json IS NOT NULL
        """
    )
    conn.execute(
        """
        CREATE TEMP VIEW users AS
        SELECT CAST(row_id AS BIGINT) AS usuario_id,
               json_extract_string(row_json, '$.nombre') AS nombre,
               json_extract_string(row_json, '$.pais') AS pais,
               try_cast(json_extract_string(row_json, '$.fecha_registro') AS TIMESTAMPTZ)
                   AS fecha_registro
        FROM current_rows WHERE entity = 'usuarios'
        """
    )
    conn.execute(
        """
        CREATE TEMP VIEW products AS
        SELECT CAST(row_id AS BIGINT) AS producto_id,
               json_extract_string(row_json, '$.nombre') AS nombre,
               json_extract_string(row_json, '$.categoria') AS categoria,
               try_cast(json_extract_string(row_json, '$.precio') AS DECIMAL(10, 2))
                   AS precio_actual
        FROM current_rows WHERE entity = 'productos'
        """
    )
    conn.execute(
        """
        CREATE TEMP VIEW sales AS
        SELECT CAST(row_id AS BIGINT) AS venta_id,
               try_cast(json_extract_string(row_json, '$.usuario_id') AS BIGINT)
                   AS usuario_id,
               try_cast(json_extract_string(row_json, '$.fecha') AS TIMESTAMPTZ)
                   AS fecha,
               json_extract_string(row_json, '$.estado') AS estado
        FROM current_rows WHERE entity = 'ventas'
        """
    )
    conn.execute(
        """
        CREATE TEMP VIEW sale_items AS
        SELECT CAST(row_id AS BIGINT) AS venta_item_id,
               try_cast(json_extract_string(row_json, '$.venta_id') AS BIGINT)
                   AS venta_id,
               try_cast(json_extract_string(row_json, '$.producto_id') AS BIGINT)
                   AS producto_id,
               try_cast(json_extract_string(row_json, '$.cantidad') AS BIGINT)
                   AS cantidad,
               try_cast(json_extract_string(row_json, '$.precio_unitario') AS DECIMAL(10, 2))
                   AS precio_unitario
        FROM current_rows WHERE entity = 'ventas_items'
        """
    )
    conn.execute(
        """
        CREATE TEMP VIEW joined_facts AS
        SELECT i.venta_item_id, i.venta_id, s.usuario_id, i.producto_id,
               cast(s.fecha AS DATE) AS fecha,
               i.cantidad, i.precio_unitario,
               cast(i.cantidad * i.precio_unitario AS DECIMAL(12, 2)) AS total_linea
        FROM sale_items i
        JOIN sales s USING (venta_id)
        JOIN users u USING (usuario_id)
        JOIN products p USING (producto_id)
        """
    )
    item_count = conn.execute("SELECT count(*) FROM sale_items").fetchone()[0]
    fact_count = conn.execute("SELECT count(*) FROM joined_facts").fetchone()[0]
    invalid_dates = conn.execute(
        "SELECT count(*) FROM sales WHERE fecha IS NULL"
    ).fetchone()[0]
    if item_count != fact_count:
        raise ValueError(
            f"Granularidad/FK inválida: {item_count} líneas actuales, "
            f"pero {fact_count} filas fact con venta, usuario y producto enlazados"
        )
    if invalid_dates:
        raise ValueError(f"Hay {invalid_dates} ventas con fecha no válida")

    conn.execute(
        """
        CREATE TABLE dim_tiempo AS
        SELECT DISTINCT CAST(strftime(fecha, '%Y%m%d') AS INTEGER) AS fecha_id,
               fecha,
               CAST(extract(isodow FROM fecha) AS INTEGER) AS dia_semana,
               CAST(extract(month FROM fecha) AS INTEGER) AS mes,
               CAST(extract(year FROM fecha) AS INTEGER) AS anio
        FROM joined_facts
        """
    )
    conn.execute(
        """
        CREATE TABLE dim_usuario AS
        SELECT usuario_id, nombre, pais, CAST(fecha_registro AS TIMESTAMP) AS fecha_registro
        FROM users
        """
    )
    conn.execute("CREATE TABLE dim_producto AS SELECT * FROM products")
    conn.execute(
        """
        CREATE TABLE fact_ventas AS
        SELECT venta_item_id, venta_id,
               CAST(strftime(fecha, '%Y%m%d') AS INTEGER) AS fecha_id,
               usuario_id, producto_id, cantidad, precio_unitario, total_linea
        FROM joined_facts
        """
    )

    counts = {
        table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        for table in TABLES
    }
    duplicate_keys = {
        "dim_tiempo": "fecha_id",
        "dim_usuario": "usuario_id",
        "dim_producto": "producto_id",
        "fact_ventas": "venta_item_id",
    }
    for table, column in duplicate_keys.items():
        duplicates = conn.execute(
            f"SELECT count(*) FROM (SELECT {column} FROM {table} "
            f"GROUP BY {column} HAVING count(*) > 1)"
        ).fetchone()[0]
        if duplicates:
            raise ValueError(f"{table}.{column} tiene {duplicates} claves duplicadas")
    return conn, counts


def publish_tables(conn: duckdb.DuckDBPyConnection, s3: Any, bucket: str) -> None:
    for table in TABLES:
        with tempfile.TemporaryDirectory(prefix="ecommerce-gold-") as directory:
            path = Path(directory) / f"{table}.parquet"
            conn.execute(
                f"COPY {table} TO '{path.as_posix()}' "
                "(FORMAT PARQUET, COMPRESSION SNAPPY)"
            )
            s3.upload_file(
                str(path), bucket, f"{GOLD_PREFIX}{table}/data.parquet",
                ExtraArgs={"ContentType": "application/vnd.apache.parquet"},
            )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    endpoint = os.environ.get("MINIO_ENDPOINT_URL", "http://minio:9000")
    bucket = os.environ.get("MINIO_BUCKET", "lake")
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=os.environ["MINIO_ACCESS_KEY"],
        aws_secret_access_key=os.environ["MINIO_SECRET_KEY"],
        region_name="us-east-1",
    )
    if not list_objects(s3, bucket, BRONZE_PREFIX):
        raise ValueError("No hay objetos Raw Bronze para construir Gold")
    events = read_bronze_events(s3, bucket)
    conn, counts = build_tables(events)
    publish_tables(conn, s3, bucket)
    LOGGER.info("Gold reconstruido desde %d eventos: %s", len(events), counts)
    conn.close()


if __name__ == "__main__":
    main()
