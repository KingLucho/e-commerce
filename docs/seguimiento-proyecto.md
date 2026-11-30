# Seguimiento del proyecto

**Actualizado:** 29 de noviembre de 2026
**Estado:** Fases 0–8 completadas; las fases técnicas están validadas y la Fase 8 cierra con la retrospectiva de dirección.

## Cierre de Fase 1

Están implementados Usuarios, Productos y Ventas, con persistencia PostgreSQL independiente por servicio; Ventas integra con Productos para validar y descontar stock, y la web permite recorrer el flujo de compra.

## Verificaciones

- Pruebas automatizadas: Usuarios **50 pasadas**, Productos **60 pasadas**, Ventas **54 pasadas**. Se reportaron avisos no bloqueantes de pytest/TestClient.
- Smoke test desde navegador Edge contra los servicios reales, ejecutados en un proyecto Docker temporal con bases aisladas y datos de prueba: catálogo visible, producto añadido al carrito y compra confirmada.
- La compra creó la venta **#1** por **12,50**, con una unidad; el stock de prueba pasó de **5 a 4**.
- Consultas directas a las bases confirmaron la venta, su detalle y el stock. Tras reiniciar las APIs, los endpoints devolvieron los datos persistidos.
- La comprobación final no encontró errores en la consola del navegador ni excepciones o respuestas HTTP 4xx/5xx en los logs de los servicios. Se retiraron el entorno temporal, sus volúmenes y el perfil limpio del navegador.

En el cierre de la Fase 1 no se modificaron contratos, ADR ni el enunciado original y no se hicieron commits.

## Inicio de Fase 2

Se acordó JWT HS256 con `JWT_SECRET` compartido entre Usuarios y Ventas y duración de 30 minutos; solo `POST /ventas` queda protegido y la web inicia sesión y envía el token. Ventas comprueba que el token corresponda al usuario de la compra. El registro de decisiones está en [ADR-002](../decisiones/ADR-002-observabilidad-y-seguridad.md).

### Verificaciones de Fase 2

- Pruebas automatizadas: Usuarios **52 pasadas**, Productos **61 pasadas**, Ventas **57 pasadas**. Avisos no bloqueantes de pytest/TestClient.
- Ventas sin token devuelve **401**; con token válido devuelve **201**; token vencido devuelve **401** y un usuario distinto en el token devuelve **403**. Las consultas permanecen públicas.
- Las pruebas verifican en los tres servicios los seis campos de los logs JSON: `timestamp`, `servicio`, `endpoint`, `metodo`, `status_code` y `duracion_ms`; el registro de login no expone email ni contraseña.
- `gitleaks detect --source . --redact`: **sin hallazgos**. Un escaneo adicional del árbol de trabajo encontró coincidencias únicamente en entornos virtuales de dependencias y archivos `.env.test` locales ignorados por Git; los ejemplos de configuración contienen marcadores `CHANGE_ME`.
- `git check-ignore` confirmó que los tres `.env` locales están ignorados. `node --check web/app.js` y `git diff --check` finalizaron sin errores.
- El stack aislado de bases de datos de pruebas se detuvo y sus volúmenes temporales se retiraron.

## Inicio de Fase 3

Se aprobó Debezium con Kafka Connect y se planificó la secuencia ADR-003 CDC, ADR-004 granularidad Bronze, ADR-005 Data Warehouse y ADR-006 Ciencia de Datos. Al completar Fases 4 y 5, los ADR que faltaban se registraron como ADR-005 Modelo Gold y ADR-006 Serving Layer; la Fase 6 queda como siguiente decisión del proyecto.

### Implementación y verificación en curso

- Compose incorpora Redpanda, Kafka Connect mediante Debezium 3.7.0.Final, tres conectores PostgreSQL `pgoutput` y un consumidor normalizador.
- PostgreSQL está configurado con `wal_level=logical`; se mantienen los volúmenes existentes. Se capturan `usuarios`, `productos`, `ventas` y `ventas_items`; el hash de contraseña queda excluido.
- El normalizador publica INSERT/UPDATE en los topics de entidad con el formato `operacion`, `tabla`, `timestamp` y `datos`. Los snapshots y DELETE se ignoran. La confirmación del offset ocurre tras publicar; la entrega puede repetir mensajes.
- Las pruebas unitarias CDC y `docker compose config --quiet` pasaron. La verificación operativa posterior se documenta a continuación.

## Verificación operativa de Fase 3 — 4 de noviembre de 2026

- Docker Engine quedó accesible. El contenedor de Usuarios conservaba un entorno antiguo sin `JWT_SECRET`; el secreto ya existía en los `.env` locales de Usuarios y Ventas, por lo que no fue necesario generar ni mostrar otro. Se recrearon Usuarios y Ventas API, conservando las bases y los volúmenes.
- El healthcheck de Redpanda en el Compose local ya usaba `rpk cluster health`; el contenedor activo tenía una configuración anterior con `--brokers`, opción no admitida por su versión de `rpk`. Se recreó solo Redpanda y quedó `healthy` con la configuración de Compose. No se eliminaron volúmenes.
- Kafka Connect quedó `healthy`; los conectores `usuarios-postgres`, `productos-postgres` y `ventas-postgres` y sus tareas están `RUNNING`.
- Se corrigió la suscripción Kafka del normalizador para pasar una lista de topics, y se adaptó el mapeo para aceptar el envelope Debezium `schema`/`payload` observado además del formato plano. Las **7 pruebas unitarias CDC pasan**.
- Se verificaron eventos INSERT y UPDATE desde las APIs hasta los tres topics públicos. Se leyeron mensajes de `ecommerce.usuarios`, `ecommerce.productos` y `ecommerce.ventas`; el grupo `ecommerce-cdc-normalizer` terminó con **lag 0**.
- Las tres APIs respondieron HTTP 200 en `/health`; los tres PostgreSQL, Redpanda y Kafka Connect aparecieron saludables en Compose. El transformador permaneció activo y el consumidor estuvo estable.
- La prueba en vivo creó por las APIs dos usuarios de smoke test, dos productos y dos ventas, y actualizó uno de los usuarios. Estos registros permanecen en las bases locales porque los contratos no definen endpoints de borrado. No se borraron datos ni volúmenes.

## Ampliación CDC de `ventas_items` — 4 de noviembre de 2026

- Se conserva el conjunto de tres conectores (`usuarios-postgres`, `productos-postgres`, `ventas-postgres`) y se amplía el conector existente de Ventas para incluir `public.ventas_items`, reutilizando su slot y publicación.
- El topic fuente aditivo es `ecommerce.cdc.public.ventas_items`; el normalizador publicará sus INSERT/UPDATE en `ecommerce.ventas_items`. Los tres topics existentes no cambian.
- La inspección de `ventas_db.public.ventas_items` confirmó `id INTEGER NOT NULL` con secuencia y clave primaria `ventas_items_pkey`; `venta_id` es `INTEGER NOT NULL` con FK a `ventas.id`. No hay una restricción única sobre `venta_id` ni sobre el par `(venta_id, producto_id)`. Hay **2 filas y 2 IDs distintos** en la base local inspeccionada.
- Por tanto, cada fila de `fact_ventas` debe identificarse con el ID de línea (`ventas_items.id`, renombrado como `venta_item_id` si se desea claridad); `venta_id` debe permanecer como clave de referencia/agrupación. El `venta_id` como PK que propone el enunciado es incompatible con la granularidad de una fila por línea y causaría colisiones para ventas con varios productos.
- Actualizar `table.include.list` de un conector que ya tiene offsets no garantiza que las filas preexistentes de la tabla nueva vuelvan a publicarse. Debe resolverse una carga inicial/incremental compatible con la decisión aprobada de ignorar snapshots antes de construir Bronze/Gold. No se iniciará un backfill alterando silenciosamente el contrato de eventos.
- Se añadió cobertura unitaria para la lista de tablas del conector de Ventas y para normalizar INSERT/UPDATE de `ventas_items`; la suite CDC terminó con **9 pruebas pasadas**. `docker compose config --quiet` pasó.
- La aplicación en ejecución conserva los tres conectores y sus tareas `RUNNING`; `ventas-postgres` declara `public.ventas,public.ventas_items`. La imagen del normalizador se reconstruyó y solo se recreó ese contenedor. Como la suscripción Kafka falló mientras el topic fuente nuevo aún no existía, se creó `ecommerce.cdc.public.ventas_items` en Redpanda; después el consumidor quedó activo.
- La prueba integrada creó mediante las APIs la venta local **3** y su línea `ventas_items.id=3`. Se comprobó el evento Debezium en el topic fuente y el evento normalizado `INSERT` en `ecommerce.ventas_items`, con `id`, `venta_id`, `producto_id`, `cantidad` y `precio_unitario`. Estos datos de prueba y el descuento de stock permanecen en la base local; no se borraron datos ni volúmenes.
- [ADR-004](../decisiones/ADR-004-granularidad-bronze.md) quedó aceptado como Raw Bronze: eventos Debezium originales en Parquet, preservando envelope y metadatos, ruta `lake/bronze/<entidad>/dt=<YYYY-MM-DD>/`, con Python/DuckDB para transformaciones posteriores.

## Decisión de Bronze y preparación histórica — 4 de noviembre de 2026

- Se aprueba Raw Bronze en [ADR-004](../decisiones/ADR-004-granularidad-bronze.md). El consumidor futuro leerá topics fuente Debezium, no los topics normalizados; así almacenará los envelopes originales y los metadatos, incluidos snapshots y DELETE que el normalizador de ADR-003 omite. `snapshot.mode=initial` y el contrato normalizado no se modifican.
- La ruta de almacenamiento aprobada es `lake/bronze/<entidad>/dt=<YYYY-MM-DD>/archivo.parquet`; Python y DuckDB se reservan para las transformaciones y el modelo Gold.
- Se aprobó señalización PostgreSQL para snapshots incrementales, manteniendo streaming y `snapshot.mode=initial`; véase [ADR-004](../decisiones/ADR-004-granularidad-bronze.md).

## Snapshots incrementales y preparación Raw Bronze — 5 de noviembre de 2026

- Se creó `public.debezium_signal` en cada base con el esquema Debezium. Los conectores usan credenciales CDC locales dedicadas, sin superusuario, con permisos de lectura limitados a sus tablas y `INSERT` únicamente en la tabla de señal. Las publicaciones existentes, slots, offsets y política de snapshots iniciales se conservaron.
- Se añadió a cada conector la señalización PostgreSQL y la tabla de señal de su base, manteniendo los tres conectores. El registro evita enviar una actualización REST cuando la configuración no cambió.
- Se emitieron señales incrementales para `usuarios`, `productos`, `ventas` y `ventas_items`, cada una en su base/conector correspondiente. Los cuatro topics fuente recibieron eventos `op=r` y `source.snapshot=incremental`; los conteos observados fueron 2, 2, 3 y 3 filas, respectivamente. Coincidieron con las filas existentes observadas durante la validación.
- Las tres tareas Debezium se mantuvieron `RUNNING`; `snapshot.mode=initial` no cambió. El normalizador conserva su regla ADR-003 de ignorar `op=r`; no se alteró su código o contrato. El procedimiento queda en [runbook de snapshots](runbook-cdc-snapshots.md).
- Se implementó el consumidor Raw Bronze para topics fuente, con valor/key originales y metadatos Kafka en Parquet, identidad idempotente por `(topic, partition, offset)` y confirmación del offset tras escritura exitosa. Se añadieron imagen/dependencias del consumidor y pruebas unitarias.
- Se eligió MinIO AIStor Free. Compose configura el servicio oficial `quay.io/minio/aistor/minio`, licencia de solo lectura, puertos S3/Console 9000/9001 y el volumen nuevo `minio-data`, sin tocar volúmenes existentes. El consumidor `cdc-raw-bronze` se conecta a Redpanda y AIStor; utiliza el bucket `lake` y persiste bajo `bronze/<entidad>/dt=<fecha>/`.
- Se añadió `secrets/` a `.gitignore` y se generaron credenciales locales en `secrets/.env`; sus valores no se registran ni se muestran. Se usa la misma identidad de AIStor para el consumidor, adecuada al entorno local de aprendizaje.
- En la comprobación del 5 de noviembre, `secrets/minio.license` aún no estaba en el workspace y la integración no se inició. El archivo apareció después en `secrets/`; las credenciales locales siguen excluidas de Git.
- Verificaciones de implementación: suite CDC **14 pruebas pasadas**; `docker compose config --quiet`, `git diff --check` y `git check-ignore` finalizaron correctamente. Las pruebas unitarias verifican que bytes del evento y metadatos se conservan y que repetir `(topic, partition, offset)` escribe una sola clave de objeto.

## Validación integrada Raw Bronze — 15 de noviembre de 2026

- `docker compose config --quiet` pasó. Se iniciaron MinIO AIStor y `cdc-raw-bronze`; Compose creó únicamente el volumen nuevo `minio-data`, sin reiniciar bases ni eliminar volúmenes existentes.
- AIStor arrancó con la licencia Community License y completó el formato inicial del pool. La API S3 quedó disponible en el puerto 9000 y la consola en el 9001.
- El consumidor creó/conectó el bucket `lake`, leyó los cuatro topics fuente con `auto.offset.reset=earliest` y persistió **26 objetos Parquet**: productos 7, usuarios 6, ventas 9 y ventas_items 4. Se conservaron snapshots y eventos disponibles en Kafka.
- Se descargaron y abrieron desde S3 los **26 objetos** con PyArrow: todos son Parquet válidos, con una fila y las columnas `topic`, `partition`, `offset`, `timestamp_ms`, `key`, `value` y `headers`. El registro Kafka solo se confirma después de guardar el objeto.
- MinIO y el consumidor permanecen activos para continuar la captura. La reconstrucción Gold se ejecuta con `docker compose run --build --rm gold-builder`.

## Modelo estrella Gold — 15 de noviembre de 2026

- Se encontró que ADR-005 aparecía en el historial como decisión aprobada, pero su archivo no existía. Se registró el modelo Gold y sus reglas de reconstrucción en [ADR-005](../decisiones/ADR-005-modelo-gold.md), sin modificar el enunciado original.
- El constructor `cdc/gold_builder.py` lee todos los objetos Bronze desde MinIO, conserva eventos `r` de snapshot, aplica el último estado por clave según timestamp de origen y posición Kafka, y deduplica por `(topic, partition, offset)`. Los DELETE retiran la entidad del estado reconstruido.
- DuckDB produce `dim_tiempo`, `dim_usuario`, `dim_producto` y `fact_ventas`. El hecho usa `ventas_items.id` como `venta_item_id`, conserva `venta_id` y calcula `total_linea` desde el precio histórico de la línea. La dimensión de usuario omite email/hash; la dimensión de producto conserva el precio actual.
- `docker compose run --build --rm gold-builder` procesó los 26 eventos y publicó cuatro objetos deterministas en `lake/gold/`. Resultado: `dim_tiempo` 1 fila, `dim_usuario` 2, `dim_producto` 2, `fact_ventas` 3.
- Se consultaron los cuatro Parquet publicados con DuckDB. La agregación de ventas por categoría devolvió `cdc-smoke: 26,25`; `fact_ventas` tiene 3 filas, igual que el conteo actual de `ventas_items` en PostgreSQL. La comprobación de granularidad y claves pasó.
- `gold-builder` es un servicio Compose de ejecución puntual en el perfil `analytics`; no se queda ejecutándose en segundo plano. No se alteraron las bases operacionales ni los objetos Bronze.
- El siguiente hito es la Fase 6 de Ciencia de Datos; todavía requiere decisión de caso de uso y notebook.

## Serving layer y dashboards BI — 15 de noviembre de 2026

- Se eligió materializar Gold en PostgreSQL `dwh_db`, según la opción recomendada en el enunciado. La decisión está en [ADR-006](../decisiones/ADR-006-serving-layer.md); las credenciales y la clave de cifrado se guardan bajo `secrets/` y se excluyen de Git.
- Compose añade `dwh-db` en el puerto local `5436` y Metabase en `http://localhost:3000`, con volúmenes nuevos `dwh-db-data` y `metabase-data`. Se fijó la imagen oficial de Metabase a `v0.65.4`.
- `dwh/warehouse_loader.py` lee los cuatro objetos Gold y sustituye las tablas dentro de una transacción. La carga observada terminó con `dim_tiempo=1`, `dim_usuario=2`, `dim_producto=2`, `fact_ventas=3`.
- `dwh/metabase_provisioner.py` inicializa el administrador local, registra `E-commerce DWH` y crea tres dashboards. La segunda ejecución reutilizó los mismos IDs, sin duplicar objetos.
- El escaneo de Metabase quedó `complete` y su navegador de datos lista `dim_producto`, `dim_tiempo`, `dim_usuario` y `fact_ventas`.
- Las tres consultas guardadas se ejecutaron desde la API de Metabase con estado `completed` y devolvieron una fila cada una: ingresos por categoría, ventas semanales y ticket promedio.
- `docker compose config --quiet` pasó. Los servicios Metabase y PostgreSQL DWH permanecen activos; las cargas y el provisionamiento son tareas puntuales. No se modificaron las bases operacionales ni se borraron volúmenes.

## Inicio de Fase 6 — Ciencia de Datos

- Se eligió segmentación RFM como primer caso de uso y se registró en [ADR-007](../decisiones/ADR-007-caso-uso-ds.md). La predicción de recompra queda descartada en esta iteración porque el historial disponible no permite una separación temporal fiable.
- Se añadió `data-science/segmentacion_rfm.ipynb`, que consulta `fact_ventas` y `dim_tiempo` del DWH, cuenta ventas distintas por usuario, escala RFM y evalúa K-Means mediante silhouette cuando la muestra lo permite. Incluye una interpretación de negocio y un tratamiento explícito para muestras pequeñas.
- Se añadieron dependencias y pasos de ejecución al README. Se ejecutaron todas las celdas contra el DWH local con los datos reales: los 2 clientes disponibles produjeron RFM y el notebook informó correctamente que silhouette no es evaluable con esa muestra.
- Para verificar el camino de clustering, se añadieron temporalmente 9 clientes y sus compras sintéticas al DWH, se ejecutó de nuevo todo el notebook y se obtuvieron 3 segmentos con silhouette **0,736**. Las filas sintéticas se retiraron al finalizar; las bases operacionales no se tocaron. La puntuación solo valida el flujo técnico sobre datos diseñados para formar grupos y no demuestra calidad predictiva sobre clientes reales.
- **Fase 6 completada y validada técnicamente.** La segmentación real queda exploratoria hasta disponer de más clientes e historial de compras; no se atribuye significado definitivo a los números de cluster.

## Fase 7 — Agente de resúmenes diarios — 29 de noviembre de 2026

- Se añadió `agente/resumen_diario.py`, que consulta directamente el DWH con SQL para obtener ingresos, pedidos, unidades, producto más vendido, comparación con el día anterior y promedio de ingresos de los siete días previos. Python calcula las reglas de alerta; Ollama se ejecuta localmente con `llama3.2:1b` y solo se acepta una frase ejecutiva que corresponda exactamente al caso calculado.
- Compose añade el servicio Ollama y la tarea puntual `daily-agent` bajo el perfil `agent`; el modelo persiste en `ollama-data` y los informes se guardan en `agente/resumenes/`. No se añadieron datos sintéticos ni se modificaron las APIs, bases operacionales o contratos.
- `docker compose --profile agent config --quiet` pasó. La imagen del agente se construyó y Ollama ejecutó sobre CPU local. Se generaron y revisaron tres informes con datos reales del DWH para el 4, 5 y 6 de noviembre de 2026.
- El DWH contiene ventas por **26,25 €** y 3 pedidos el 4 de noviembre; los días 5 y 6 no tienen ventas. Los informes indican estos valores, el producto más vendido el día 4, comparan con el día anterior y activan la alerta solo cuando los ingresos quedan por debajo del 80 % del promedio de los siete días previos. Los resultados coinciden con la muestra disponible.
- **Fase 7 completada y validada técnicamente.** El historial es reducido y solo contiene ventas en una fecha; los informes de días sin actividad reflejan esa limitación y no se deben interpretar como una tendencia comercial representativa.

## Fase 8 — Retrospectiva de dirección — 29 de noviembre de 2026

- Se revisaron los ADR de arquitectura, las decisiones de las fases 1–6 y las verificaciones registradas en el seguimiento.
- Se creó [decisiones/retrospectiva.md](../decisiones/retrospectiva.md), con una decisión que se mantendría, una que se revisaría y el coste concreto observado entre CDC de Fase 3 y recuperación histórica/Raw Bronze de Fase 4.
- La retrospectiva referencia ADR-000, ADR-001a, ADR-003, ADR-004, ADR-005, ADR-006 y ADR-007. El efecto de la recuperación histórica se apoya en los **26 eventos/objetos Bronze**, las **3 líneas Gold** y la verificación del DWH ya documentados; no se modificaron ADR ni la arquitectura.
- **Fase 8 completada.** Entregable: `decisiones/retrospectiva.md`.
