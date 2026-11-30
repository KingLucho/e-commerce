# ADR-005: Modelo estrella Gold

**Estado:** Aceptado
**Fecha:** 15 de noviembre de 2026

## Contexto

La Fase 4 del ejercicio requiere transformar Raw Bronze en cuatro tablas Parquet consultables con DuckDB. El enunciado propone `venta_id` como clave de `fact_ventas`, pero los datos operacionales permiten varias líneas por venta: la clave única de cada fila es `ventas_items.id`.

El seguimiento previo menciona una decisión ADR-005 de Data Warehouse, pero no había un archivo de esa decisión en el repositorio. Este ADR registra el diseño del Gold que faltaba antes de implementarlo. La capa de servicio Postgres/BI pertenece a la fase posterior y se decidirá por separado.

## Decisión

1. Gold se almacena en MinIO bajo `gold/<tabla>/data.parquet` y se reconstruye desde todos los eventos de `bronze/` con Python y DuckDB.
2. El esquema contiene `dim_tiempo`, `dim_usuario`, `dim_producto` y `fact_ventas`.
3. `fact_ventas` tiene una fila por línea y usa `venta_item_id` (Debezium `ventas_items.id`) como PK. Conserva `venta_id` como identificador de agrupación; el total de línea es `cantidad * precio_unitario`.
4. `dim_tiempo` usa `fecha_id` entero `YYYYMMDD`, fecha, día ISO de semana (lunes=1), mes y año. Se deriva de la fecha de la venta.
5. `dim_usuario` conserva `usuario_id`, nombre, país y fecha de registro; email y hash de contraseña quedan fuera del modelo analítico.
6. `dim_producto` conserva `producto_id`, nombre, categoría y precio actual. El precio de la línea se toma del precio histórico de `ventas_items`, no del precio actual.
7. Para cada clave de entidad se aplica el evento más reciente según `source.ts_ms`, timestamp Kafka y posición Kafka. `op=r` forma parte del estado; `op=d` elimina la fila del estado actual. Los tombstones nulos se interpretan como borrado por clave. Se deduplica por `(topic, partition, offset)`.
8. Si una línea actual no puede enlazarse con su venta, usuario o producto, el proceso falla antes de publicar Gold. También falla si la cantidad de filas fact no coincide con las líneas actuales o hay claves duplicadas.
9. La reconstrucción escribe nombres de objeto deterministas. Repetirla sustituye los cuatro archivos; no se modifican ni borran objetos Bronze.

## Consecuencias

- La salida es reproducible a partir de Bronze y una ejecución no acumula duplicados Gold.
- El modelo representa el estado actual Type 1; no conserva versiones históricas de atributos de usuario o producto.
- Un DELETE retira la entidad del estado analítico reconstruido. Si una venta o dimensión eliminada deja líneas huérfanas, la validación falla en vez de publicar hechos incompletos.
- Los archivos Gold quedan disponibles para consultas DuckDB y para una futura materialización a una base de serving.

## Verificación

- Cuatro objetos Gold Parquet se publican en MinIO.
- Las claves de dimensión y hecho son únicas y todas las referencias de hechos están resueltas.
- `count(fact_ventas)` coincide con la cantidad de líneas actuales `ventas_items` incluida en el Gold.
- DuckDB puede leer y consultar los Parquet publicados.
