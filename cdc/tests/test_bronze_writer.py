from io import BytesIO

import pyarrow.parquet as pq
import pytest

from cdc.bronze_writer import object_key, parquet_bytes, persist_message


class FakeMessage:
    def __init__(self, *, topic="ecommerce.cdc.public.ventas_items", offset=8, timestamp=1793836800000):
        self._topic = topic
        self._offset = offset
        self._timestamp = timestamp

    def topic(self):
        return self._topic

    def partition(self):
        return 2

    def offset(self):
        return self._offset

    def timestamp(self):
        return (1, self._timestamp)

    def key(self):
        return b'{"id":8}'

    def value(self):
        return b'{"schema":{"type":"struct"},"payload":{"op":"r"}}'

    def headers(self):
        return [("trace", b"source-header")]


def test_bronze_keeps_raw_event_bytes_and_transport_metadata():
    message = FakeMessage()

    rows = pq.read_table(BytesIO(parquet_bytes(message))).to_pylist()

    assert rows == [
        {
            "topic": "ecommerce.cdc.public.ventas_items",
            "partition": 2,
            "offset": 8,
            "timestamp_ms": 1793836800000,
            "key": b'{"id":8}',
            "value": b'{"schema":{"type":"struct"},"payload":{"op":"r"}}',
            "headers": [{"key": "trace", "value": b"source-header"}],
        }
    ]


def test_bronze_path_uses_entity_utc_date_and_kafka_coordinate():
    message = FakeMessage(timestamp=1793836800000)

    assert object_key(message) == "bronze/ventas_items/dt=2026-11-05/p=00002-o=00000000000000000008.parquet"


def test_bronze_retry_overwrites_same_object_for_same_kafka_offset():
    class FakeS3:
        def __init__(self):
            self.objects = {}

        def put_object(self, **kwargs):
            self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs["Body"]

    message = FakeMessage()
    s3 = FakeS3()

    first_key = persist_message(s3, "lake", message)
    second_key = persist_message(s3, "lake", message)

    assert first_key == second_key
    assert len(s3.objects) == 1


def test_bronze_rejects_topics_outside_approved_source_set():
    with pytest.raises(ValueError, match="no permitido"):
        object_key(FakeMessage(topic="ecommerce.ventas"))
