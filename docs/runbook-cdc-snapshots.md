# Runbook: snapshots incrementales CDC

Este procedimiento recupera filas históricas faltantes en los topics fuente de Debezium sin detener el streaming. No modifica `snapshot.mode=initial`, offsets ni la salida normalizada establecida por ADR-003. Las filas del snapshot llevan `op=r`; Bronze debe conservarlas y el normalizador debe seguir omitiéndolas.

## Requisitos

- Conector PostgreSQL correspondiente en estado `RUNNING`.
- `public.debezium_signal` creada en la base que lee ese conector, con `id VARCHAR(42) PRIMARY KEY`, `type VARCHAR(32) NOT NULL`, `data VARCHAR(2048)`.
- El rol del conector tiene permiso `INSERT` en la tabla de señal y `SELECT` sobre las tablas elegidas. No se necesita concederle `SELECT` sobre la tabla de señal.
- Solicitar cada tabla al conector/base de datos que la contiene. Usuarios, Productos y Ventas son bases independientes; una señal a un conector no puede leer tablas de otra base.

## Solicitud

Conectarse a la base correspondiente con un usuario autorizado para insertar la señal y ejecutar una fila por solicitud, usando ID único:

```sql
INSERT INTO public.debezium_signal (id, type, data)
VALUES (
  'snapshot-<identificador-unico>',
  'execute-snapshot',
  '{"data-collections":["public.<tabla>"],"type":"incremental"}'
);
```

Tablas capturadas en esta arquitectura: `public.usuarios` en `usuarios_db`; `public.productos` en `productos_db`; `public.ventas` y `public.ventas_items` en `ventas_db`. Para pedir ambas tablas de Ventas se pueden incluir juntas en `data-collections`, o emitir solicitudes separadas con IDs distintos.

## Seguimiento y validación

1. Consultar estado del conector y sus tareas mediante la API REST de Kafka Connect; deben seguir `RUNNING`.
2. Leer el topic fuente desde el principio o desde el offset de auditoría. Verificar eventos con `op=r` y `source.snapshot=incremental`.
3. Comprobar que INSERT/UPDATE realizados durante la lectura también llegan por streaming. El mecanismo de ventanas y watermarks de Debezium concilia los cambios concurrentes.
4. Confirmar que el grupo `ecommerce-cdc-normalizer` no publica esos `op=r` en topics públicos.
5. Raw Bronze conserva todos los eventos y la identidad `(topic, partition, offset)`; una repetición de una misma posición no debe crear un segundo registro físico.

La señal es una operación duradera de base de datos. Antes de repetir una solicitud, compruebe el topic y el avance del conector; use un ID nuevo solo si desea iniciar deliberadamente otro snapshot. No se deben reiniciar offsets ni borrar slots para recuperar históricos.

## Ejecución local del 5 de noviembre de 2026

Se solicitaron snapshots incrementales con señales separadas en cada base para `usuarios`, `productos`, `ventas` y `ventas_items`. Las cuatro tablas produjeron eventos `op=r` con marcador `incremental`; las cantidades leídas coincidieron con las filas actuales al momento de la lectura. Las tres tareas de conector permanecieron `RUNNING` y no se alteró `snapshot.mode=initial`. Véase el seguimiento del proyecto para el estado operativo más reciente.
