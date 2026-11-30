"""Persiste mensajes Debezium sin transformar en Parquet sobre S3/MinIO."""

from __future__ import annotations

import logging
import os
import signal
import time
from datetime import UTC, datetime
from io import BytesIO
from typing import Any

import boto3
import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import ClientError

SOURCE_TOPICS = {
    "ecommerce.cdc.public.usuarios": "usuarios",
    "ecommerce.cdc.public.productos": "productos",
    "ecommerce.cdc.public.ventas": "ventas",
    "ecommerce.cdc.public.ventas_items": "ventas_items",
}
OBJECT_SCHEMA = pa.schema(
    [
        ("topic", pa.string()),
        ("partition", pa.int32()),
        ("offset", pa.int64()),
        ("timestamp_ms", pa.int64()),
        ("key", pa.binary()),
        ("value", pa.binary()),
        ("headers", pa.list_(pa.struct([("key", pa.string()), ("value", pa.binary())]))),
    ]
)
STOP = False
LOGGER = logging.getLogger("cdc.bronze")


def stop(_signum: int, _frame: Any) -> None:
    global STOP
    STOP = True


def message_row(message: Any) -> dict[str, Any]:
    """Extrae solo metadatos Kafka; guarda key/value/headers sin decodificar."""
    headers = message.headers() or []
    return {
        "topic": message.topic(),
        "partition": message.partition(),
        "offset": message.offset(),
        "timestamp_ms": message.timestamp()[1],
        "key": message.key(),
        "value": message.value(),
        "headers": [{"key": key, "value": value} for key, value in headers],
    }


def object_key(message: Any) -> str:
    topic = message.topic()
    try:
        entity = SOURCE_TOPICS[topic]
    except KeyError as error:
        raise ValueError(f"Topic CDC no permitido para Bronze: {topic}") from error

    timestamp_ms = message.timestamp()[1]
    if timestamp_ms is None or timestamp_ms < 0:
        # Kafka normalmente asigna timestamp al mensaje. El fallback estable
        # mantiene la misma ruta si un broker devuelve timestamp no disponible.
        dt = "1970-01-01"
    else:
        dt = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).date().isoformat()

    return (
        f"bronze/{entity}/dt={dt}/"
        f"p={message.partition():05d}-o={message.offset():020d}.parquet"
    )


def parquet_bytes(message: Any) -> bytes:
    table = pa.Table.from_pylist([message_row(message)], schema=OBJECT_SCHEMA)
    output = BytesIO()
    pq.write_table(table, output, compression="snappy")
    return output.getvalue()


def persist_message(s3_client: Any, bucket: str, message: Any) -> str:
    """Escribe una fila por coordenada Kafka; un reintento sobrescribe la misma clave."""
    key = object_key(message)
    s3_client.put_object(
        Bucket=bucket,
        Key=key,
        Body=parquet_bytes(message),
        ContentType="application/vnd.apache.parquet",
    )
    return key


def ensure_bucket(s3_client: Any, bucket: str) -> None:
    try:
        s3_client.head_bucket(Bucket=bucket)
    except ClientError as error:
        code = str(error.response.get("Error", {}).get("Code", ""))
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise
        s3_client.create_bucket(Bucket=bucket)


def main() -> None:
    from confluent_kafka import Consumer, KafkaError

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    endpoint = os.environ.get("MINIO_ENDPOINT_URL", "http://minio:9000")
    bucket = os.environ.get("MINIO_BUCKET", "lake")
    s3_client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=os.environ["MINIO_ACCESS_KEY"],
        aws_secret_access_key=os.environ["MINIO_SECRET_KEY"],
        region_name="us-east-1",
    )
    ensure_bucket(s3_client, bucket)

    consumer = Consumer(
        {
            "bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "redpanda:9092"),
            "group.id": os.environ.get("KAFKA_CONSUMER_GROUP", "ecommerce-raw-bronze"),
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe(list(SOURCE_TOPICS))
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOGGER.info("Ingesta Raw Bronze iniciada para %d topics fuente", len(SOURCE_TOPICS))

    try:
        while not STOP:
            message = consumer.poll(1.0)
            if message is None:
                continue
            if message.error():
                if message.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise RuntimeError(f"Error de consumo Kafka: {message.error()}")

            key = persist_message(s3_client, bucket, message)
            consumer.commit(message=message, asynchronous=False)
            LOGGER.info(
                "Evento Bronze persistido: topic=%s partition=%d offset=%d key=%s",
                message.topic(),
                message.partition(),
                message.offset(),
                key,
            )
    finally:
        consumer.close()


if __name__ == "__main__":
    while True:
        try:
            main()
            break
        except Exception:
            LOGGER.exception("La ingesta Bronze se detuvo; reintenta en 5 segundos")
            time.sleep(5)
