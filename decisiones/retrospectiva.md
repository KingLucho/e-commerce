# Retrospectiva de dirección

Esta retrospectiva revisa las decisiones del sistema completo al cerrar las ocho fases. Las observaciones se basan en las implementaciones y verificaciones registradas; el alcance sigue siendo el entorno local de aprendizaje descrito por el proyecto.

## Decisión que volvería a tomar

Volvería a separar Usuarios, Productos y Ventas desde el inicio, como establece [ADR-000](ADR-000-arquitectura.md). Supuso más preparación al principio, pero dejó cada base bajo responsabilidad de su servicio y permitió incorporar CDC leyendo el WAL de las tres bases, como concreta [ADR-003](ADR-003-cdc.md). El pipeline terminó alimentando Bronze, Gold y el DWH sin que los procesos analíticos consultaran directamente las bases operacionales.

También mantendría el uso de `Decimal` para los importes de los microservicios y `NUMERIC` en PostgreSQL, documentado en [ADR-001a](ADR-001a-acceso-datos.md): la venta de validación de **26,25 €** se conservó como importe monetario preciso a través de `fact_ventas` y de la consulta del DWH, sin introducir cálculos con `float`.

## Decisión que revisaría

Revisaría el momento en que se cerró el alcance de las tablas de CDC y su criterio de aceptación, no la arquitectura elegida. Antes de considerar completa la captura inicial, exigiría verificar que el conector incluye todas las tablas necesarias —en particular `ventas_items`— y que sus filas históricas llegan al flujo analítico.

La consecuencia observada fue concreta: `ventas_items` se incorporó a un conector que ya tenía offsets; ampliar `table.include.list` capturó cambios posteriores, pero no reemitió automáticamente las filas existentes. Para poder construir Gold hubo que planificar y ejecutar snapshots incrementales de Debezium mediante señales PostgreSQL, sin detener el streaming ni cambiar `snapshot.mode=initial`. El coste y el procedimiento están registrados en [ADR-003](ADR-003-cdc.md), [ADR-004](ADR-004-granularidad-bronze.md) y en el [runbook de snapshots](../docs/runbook-cdc-snapshots.md).

## Decisión temprana cuyo coste apareció después

La decisión de [ADR-003](ADR-003-cdc.md) de publicar `INSERT` y `UPDATE` normalizados e ignorar snapshots y otras operaciones simplificó el contrato público de Fase 3. El coste apareció en Fase 4: Bronze necesitaba recuperar el estado histórico y preservar operaciones que el topic normalizado omite. Hubo que añadir un consumidor separado que lee los topics nativos de Debezium, guardar sus envelopes sin transformación en Parquet y solicitar snapshots incrementales para las tablas históricas.

La verificación hizo visible por qué era necesario: Raw Bronze procesó **26 eventos** y publicó **26 objetos Parquet**; Gold reconstruyó **3 líneas de venta**, incluidas las líneas de `ventas_items`. La estrategia de conservar eventos crudos y usar snapshots incrementales está delimitada en [ADR-004](ADR-004-granularidad-bronze.md), mientras que la granularidad de línea de Gold quedó fijada en [ADR-005](ADR-005-modelo-gold.md). Mantendría la separación entre contrato normalizado y Bronze crudo, pero declararía explícitamente la recuperación histórica como requisito de salida de CDC antes de empezar Bronze.

## Qué condiciona el uso real

[ADR-006](ADR-006-serving-layer.md) materializó Gold en PostgreSQL para que Metabase y Ciencia de Datos compartieran el mismo serving layer. [ADR-007](ADR-007-caso-uso-ds.md) eligió RFM y advirtió que el conjunto disponible era pequeño. La ejecución confirmó esa cautela: el DWH de validación tiene tres líneas de venta en una fecha; el notebook calculó RFM para dos clientes, pero no pudo evaluar silhouette con esos datos reales. Los resúmenes de Fase 7 también muestran actividad solo en una fecha. Por tanto, las verificaciones técnicas demuestran que los flujos funcionan, pero no que el clustering ni las tendencias comerciales sean representativos para decisiones de negocio.

El proyecto queda completo según las fases del enunciado. Su alcance validado es una plataforma local reproducible y didáctica; una operación con datos reales requeriría volumen e historial suficientes para evaluar los análisis, además de los requisitos de disponibilidad y operación que quedan fuera de este ejercicio.
