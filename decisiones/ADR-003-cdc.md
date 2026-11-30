# ADR-003: CDC desde PostgreSQL con Debezium y Kafka Connect

**Estado:** aceptado para la Fase 3.

## Contexto

La Fase 3 requiere publicar los cambios de Usuarios, Productos y Ventas sin que los consumidores analíticos consulten directamente las bases operacionales. El repositorio ya contiene un ADR-002 de observabilidad y seguridad correspondiente a la Fase 2; por acuerdo, los ADR existentes conservan sus nombres y números.

## Decisión

- Se utilizará Debezium con Kafka Connect y el conector PostgreSQL basado en `pgoutput`, leyendo el WAL de cada base independiente.
- PostgreSQL habilitará replicación lógica (`wal_level=logical`) y slots de replicación. Se conservan los tres conectores y sus nombres: Usuarios captura `public.usuarios`, Productos captura `public.productos`, y el conector existente de Ventas captura `public.ventas` y `public.ventas_items`.
- Redpanda actuará como broker compatible con Kafka. Los eventos nativos de Debezium se conservarán en topics fuente internos; un consumidor idempotente en grupo los normalizará a `ecommerce.usuarios`, `ecommerce.productos`, `ecommerce.ventas` y, de forma aditiva, `ecommerce.ventas_items`. Los tres topics existentes mantienen su contrato.
- El evento normalizado tendrá los campos `operacion`, `tabla`, `timestamp` y `datos` acordados en el enunciado. Se publicarán `INSERT` y `UPDATE`; snapshots iniciales y otras operaciones se ignorarán en los topics públicos.
- El consumidor confirmará el offset fuente después de confirmar la publicación de salida. Ante fallos podrá repetir un evento; el flujo ofrece entrega al menos una vez, por lo que consumidores posteriores deberán tolerar duplicados.
- `password_hash` se excluye del flujo de Usuarios. Se capturan `usuarios`, `productos`, `ventas` y `ventas_items`; `incidencias_compensacion` queda fuera de esta fase.
- Cada base mantiene `public.debezium_signal` con el esquema oficial (`id`, `type`, `data`). Cada conector escucha la tabla de señal de su propia base además de sus tablas de negocio. Los conectores usan roles CDC dedicados con permisos limitados a replicación, conexión, lectura de tablas capturadas e inserción en la tabla de señal; no requieren superusuario. Las publicaciones existentes se conservan y su administración automática está deshabilitada.
- El evento de `ventas_items` conserva los campos de la fila, incluido su `id` primario, `venta_id`, `producto_id`, `cantidad` y `precio_unitario`. La inclusión de la tabla permite construir hechos a nivel de línea sin consultar la base operacional desde los procesos analíticos.
- Añadir `ventas_items` a un conector que ya tiene offsets habilita la captura de cambios posteriores a la actualización. No implica por sí solo volver a emitir las filas existentes; la estrategia de backfill debe resolverse antes de construir Bronze/Gold y respetar el tratamiento de snapshots definido aquí.
- Se permiten snapshots incrementales ad hoc mediante señales `execute-snapshot`, sin alterar `snapshot.mode=initial` ni detener el streaming. Las filas salen por los topics fuente con `op=r` y `source.snapshot=incremental`; el normalizador sigue ignorándolas, mientras Bronze las conserva.

## Consecuencias

La solución requiere Redpanda, Kafka Connect, tres slots/publicaciones PostgreSQL y un pequeño proceso de normalización. El conector de Ventas reutiliza su slot y publicación para capturar dos tablas. Es más infraestructura que un poller, pero captura cambios confirmados desde WAL y conserva los datos crudos nativos para diagnóstico. El consumidor publica un contrato estable y simple para las fases posteriores. La configuración local está destinada a aprendizaje y desarrollo; las imágenes de un solo nodo no constituyen una topología de alta disponibilidad.

## Verificación

La ampliación inicial se verificó con nueve pruebas unitarias CDC, `docker compose config --quiet`, las tres tareas de conector en estado `RUNNING` y una compra creada por las APIs. La señalización incremental y los roles CDC dedicados se verificaron el 5 de noviembre de 2026; el procedimiento está en el [runbook de snapshots CDC](../docs/runbook-cdc-snapshots.md). El normalizador sigue ignorando `op=r`.
