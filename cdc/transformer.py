"""Consume eventos nativos Debezium y publica el formato del ejercicio."""

from __future__ import annotations

import json
import logging
import os
import signal
import time
from typing import Any

from confluent_kafka import Consumer, KafkaError, Producer

from events import normalize_event

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
LOGGER = logging.getLogger("cdc.transformer")
STOP = False
SOURCE_TOPICS = (
    "ecommerce.cdc.public.usuarios",
    "ecommerce.cdc.public.productos",
    "ecommerce.cdc.public.ventas",
    "ecommerce.cdc.public.ventas_items",
)


def stop(_signum: int, _frame: Any) -> None:
    global STOP
    STOP = True


def main() -> None:
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "redpanda:9092")
    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap,
            "group.id": os.environ.get("KAFKA_CONSUMER_GROUP", "ecommerce-cdc-normalizer"),
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    producer = Producer({"bootstrap.servers": bootstrap, "enable.idempotence": True})
    delivery_errors: list[str] = []

    def on_delivery(error: KafkaError | None, _message: Any) -> None:
        if error is not None:
            delivery_errors.append(str(error))

    consumer.subscribe(list(SOURCE_TOPICS))
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOGGER.info("Consumidor CDC iniciado; topics fuente: %s", ",".join(SOURCE_TOPICS))

    try:
        while not STOP:
            message = consumer.poll(1.0)
            if message is None:
                continue
            if message.error():
                if message.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise RuntimeError(f"Error de consumo Kafka: {message.error()}")

            envelope = json.loads(message.value())
            event = normalize_event(envelope)
            if event is not None:
                target_topic = f"ecommerce.{event['tabla']}"
                delivery_errors.clear()
                producer.produce(
                    target_topic,
                    key=message.key(),
                    value=json.dumps(event, ensure_ascii=False, separators=(",", ":")),
                    on_delivery=on_delivery,
                )
                remaining = producer.flush(10)
                if remaining or delivery_errors:
                    raise RuntimeError(
                        "No se confirmó la publicación del evento CDC; se conserva el offset fuente."
                    )

            consumer.commit(message=message, asynchronous=False)
    finally:
        consumer.close()
        producer.flush(10)


if __name__ == "__main__":
    while True:
        try:
            main()
            break
        except Exception:
            LOGGER.exception("El consumidor CDC se detuvo; reintenta en 5 segundos")
            time.sleep(5)
