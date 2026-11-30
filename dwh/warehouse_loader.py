"""Reemplazo transaccional de las tablas serving PostgreSQL desde MinIO Gold."""

from __future__ import annotations

import logging
import os
from io import BytesIO
from typing import Any

import boto3
import psycopg
import pyarrow.parquet as pq

BUCKET = os.environ.get("MINIO_BUCKET", "lake")
TABLE_COLUMNS = {
    "dim_tiempo": ("fecha_id", "fecha", "dia_semana", "mes", "anio"),
    "dim_usuario": ("usuario_id", "nombre", "pais", "fecha_registro"),
    "dim_producto": ("producto_id", "nombre", "categoria", "precio_actual"),
    "fact_ventas": (
        "venta_item_id",
        "venta_id",
        "fecha_id",
        "usuario_id",
        "producto_id",
        "cantidad",
        "precio_unitario",
        "total_linea",
    ),
}
LOAD_ORDER = ("dim_tiempo", "dim_usuario", "dim_producto", "fact_ventas")
LOGGER = logging.getLogger("dwh.loader")


def read_gold(s3: Any) -> dict[str, list[tuple[Any, ...]]]:
    tables: dict[str, list[tuple[Any, ...]]] = {}
    for table, columns in TABLE_COLUMNS.items():
        key = f"gold/{table}/data.parquet"
        response = s3.get_object(Bucket=BUCKET, Key=key)
        parquet = pq.read_table(BytesIO(response["Body"].read()))
        if parquet.column_names != list(columns):
            raise ValueError(
                f"Esquema inesperado en {key}: {parquet.column_names}"
            )
        tables[table] = [
            tuple(row[column] for column in columns)
            for row in parquet.to_pylist()
        ]
    if not tables["fact_ventas"]:
        raise ValueError("Gold no contiene hechos; se conserva el DWH actual")
    return tables


def replace_warehouse(tables: dict[str, list[tuple[Any, ...]]]) -> dict[str, int]:
    connection_options = {
        "host": os.environ.get("DWH_HOST", "dwh-db"),
        "port": int(os.environ.get("DWH_PORT", "5432")),
        "dbname": os.environ["POSTGRES_DB"],
        "user": os.environ["POSTGRES_USER"],
        "password": os.environ["POSTGRES_PASSWORD"],
        "connect_timeout": 10,
    }
    counts: dict[str, int] = {}
    with psycopg.connect(**connection_options) as connection:
        with connection.cursor() as cursor:
            # Una sola transacción: los lectores ven la versión previa o la
            # nueva, nunca una carga parcial.
            cursor.execute("DELETE FROM fact_ventas")
            cursor.execute("DELETE FROM dim_tiempo")
            cursor.execute("DELETE FROM dim_usuario")
            cursor.execute("DELETE FROM dim_producto")
            for table in LOAD_ORDER:
                columns = TABLE_COLUMNS[table]
                column_sql = ", ".join(columns)
                placeholders = ", ".join(["%s"] * len(columns))
                cursor.executemany(
                    f"INSERT INTO {table} ({column_sql}) VALUES ({placeholders})",
                    tables[table],
                )
                counts[table] = len(tables[table])
            cursor.execute("ANALYZE")
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    s3 = boto3.client(
        "s3",
        endpoint_url=os.environ.get("MINIO_ENDPOINT_URL", "http://minio:9000"),
        aws_access_key_id=os.environ["MINIO_ACCESS_KEY"],
        aws_secret_access_key=os.environ["MINIO_SECRET_KEY"],
        region_name="us-east-1",
    )
    tables = read_gold(s3)
    counts = replace_warehouse(tables)
    LOGGER.info("DWH actualizado de forma atómica desde Gold: %s", counts)


if __name__ == "__main__":
    main()
