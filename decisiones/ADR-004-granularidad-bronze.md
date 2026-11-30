# ADR-004: Granularidad y persistencia de Bronze

**Estado:** aceptado para la Fase 4. La recuperación histórica usa snapshots incrementales Debezium solicitados por señal PostgreSQL; MinIO AIStor Free y la ingesta Raw Bronze están configurados, con verificación integrada pendiente de la licencia local.

## Contexto

La Fase 4 del ejercicio pide escribir los eventos crudos de Redpanda en Parquet dentro de MinIO, bajo `lake/bronze/<entidad>/dt=<YYYY-MM-DD>/archivo.parquet`. Después, Python y DuckDB leerán Bronze y construirán las tablas analíticas Parquet de Gold.

El proyecto ya tiene tres conectores Debezium. El conector de Ventas captura `ventas` y `ventas_items`. Las líneas de venta se identifican con `ventas_items.id`; `venta_id` se repite y sirve como referencia a la venta. El ADR-003 conserva el comportamiento existente: el normalizador omite snapshots y DELETE en los topics normalizados. Los topics fuente contienen el envelope y metadatos nativos de Debezium.

El enunciado denomina ADR-003 a la decisión de granularidad Bronze, pero la numeración de seguimiento del proyecto asigna esta decisión a ADR-004 y reserva ADR-003 para CDC. Se conserva la numeración del proyecto y no se renumera ni altera el enunciado original.

## Decisión

1. Bronze será **Raw Bronze**: conservará los mensajes nativos originales de Debezium sin limpieza, deduplicación por clave de negocio ni transformación de negocio.
2. Los objetos se escribirán en **Parquet** dentro de MinIO.
3. Se preservará íntegro el valor original del evento, con su envelope, `before`, `after`, `source`, `op`, timestamps, datos de transacción y cualquier otro metadato Debezium que llegue. No se proyectarán ni convertirán sus campos de negocio. Se conservarán además los metadatos de transporte Kafka necesarios para localizar cada registro: topic, partición, offset, clave y timestamp del mensaje.
4. La ruta seguirá `lake/bronze/<entidad>/dt=<YYYY-MM-DD>/archivo.parquet`. `<entidad>` se deriva del topic fuente Debezium y `dt` es la fecha UTC de ingestión del mensaje Kafka. La estructura original del evento permanece en el contenido almacenado; la partición y los metadatos Kafka son información de enrutamiento/linaje.
5. Bronze leerá los topics fuente nativos `ecommerce.cdc.public.*`, no los topics normalizados. Así recibe también operaciones y snapshots que ADR-003 omite deliberadamente de los topics públicos normalizados. La normalización de Fase 3 y el esquema analítico pertenecen a etapas posteriores.
6. Las transformaciones de negocio y el modelo Gold se implementarán posteriormente con Python y DuckDB.
7. Cada evento se identifica técnicamente por `(topic, partition, offset)`. Reprocesar una posición Kafka debe ser idempotente en la escritura; esta clave no elimina eventos distintos de la misma fila ni reemplaza la deduplicación/selección de estado que corresponda en Gold.

## Carga histórica y transición a CDC — aprobada

Los conectores ya tienen offsets y el cambio de `table.include.list` no reemite por sí mismo las filas históricas de `ventas_items`. Tampoco basta con exportar una tabla mientras CDC continúa: sin un punto de consistencia compartido, la transición puede dejar huecos o duplicar cambios.

Se aprobó solicitar **snapshots incrementales ad hoc de Debezium** para las tablas capturadas, manteniendo el streaming activo. Debezium divide la lectura en bloques y usa watermarks para conciliar filas del snapshot con cambios concurrentes. Emite las filas históricas como eventos `op=r` con metadatos de snapshot en los topics fuente; Raw Bronze los conservará. El normalizador actual continúa ignorando `op=r`, sin cambiar ADR-003 ni su contrato público. La señalización se realiza con una tabla PostgreSQL por base/conector y permisos mínimos; `snapshot.mode=initial` no se modifica. El procedimiento está en el [runbook de snapshots CDC](../docs/runbook-cdc-snapshots.md).

Alternativas:

- **Snapshot incremental Debezium (aprobada):** menor riesgo de huecos durante escrituras concurrentes y reutiliza el conector/offset existente. Se ejecuta con la tabla de señales PostgreSQL y no cambia `snapshot.mode`.
- **Exportación consistente coordinada:** tomar un snapshot consistente de PostgreSQL y coordinar su posición WAL con el inicio/offset de CDC. Puede evitar ampliar el protocolo de señales, pero requiere pausar escrituras o coordinar transacción exportada, LSN y reinicio/reanudación del conector; aumenta el riesgo operativo y no debe improvisarse con los offsets actuales.
- **Exportación independiente mientras CDC sigue activo:** no se recomienda sin watermark compartido y reconciliación por clave/orden de cambios; puede producir huecos y duplicados imposibles de distinguir con seguridad.

La recuperación histórica se ejecutó para las cuatro tablas usando sus conectores/base de datos respectivos. La propiedad existente `snapshot.mode=initial` y el tratamiento de snapshots de ADR-003 permanecen sin cambios. La escritura real de eventos a MinIO/Parquet no se considera completada hasta que exista y se valide un backend MinIO elegido y operativo.

Para reintentos del consumidor Bronze, la escritura a MinIO debe ser idempotente por posición Kafka y confirmar/avanzar el offset solo después de que el objeto Parquet correspondiente esté completo. No se colapsarán eventos por clave de entidad en Bronze; ese trabajo corresponde a Gold.

## Consecuencias

- Bronze ofrece trazabilidad y permite rehacer transformaciones, a cambio de guardar más datos y posponer controles de calidad.
- El envelope crudo como contenido evita acoplar Bronze al esquema de negocio actual; los metadatos Kafka permiten rastrear y deduplicar relecturas de la misma posición.
- Los eventos `ventas_items` dan granularidad de línea para `fact_ventas`. La clave de hecho debe basarse en `ventas_items.id`; `venta_id` no puede actuar como PK de cada línea.
- Las lecturas de snapshots y DELETE quedan disponibles en Bronze aunque no se publiquen en los topics normalizados actuales.

## Verificación prevista

- Cada mensaje fuente se almacena como Parquet bajo la entidad y fecha UTC correctas.
- El contenido conserva el envelope y metadatos Debezium, y el registro conserva su identidad Kafka.
- Un reintento desde la última posición confirmada no pierde eventos ni crea dos filas físicas para la misma posición.
- Un snapshot histórico aprobado aparece como registros Debezium `op=r` en Bronze y no cambia la salida normalizada de Fase 3.
- Python/DuckDB pueden leer Parquet Bronze para construir Gold, donde se validará la granularidad de `fact_ventas` contra `ventas_items`.

## Estado de implementación

El consumidor Raw Bronze persiste el valor nativo del mensaje y los metadatos Kafka en Parquet con escritura idempotente por `(topic, partition, offset)`. Compose configura MinIO AIStor Free en un nodo, licencia de solo lectura, volumen dedicado y el consumidor en Redpanda. La ejecución integrada queda pendiente: el archivo `secrets/minio.license` no estaba presente en el workspace durante la implementación, por lo que no se arrancó AIStor ni el consumidor.
