# Arquitectura del proyecto

El proyecto incluye tres microservicios independientes, cada uno con su propia base PostgreSQL, una web de compras y un pipeline de analítica. Ventas se comunica de forma síncrona con Productos para validar y descontar existencias. Los servicios comparten la red Docker `ecommerce_net`. CDC usa Debezium/Kafka Connect y Redpanda; Bronze/Gold se guardan en MinIO y Metabase consulta las tablas de serving en `dwh_db`.

```mermaid
flowchart LR
  subgraph net[Red Docker: ecommerce_net]
    U[API Usuarios<br/>HTTP :8080]
    UD[(PostgreSQL Usuarios<br/>usuarios_db :5432)]
    P[API Productos<br/>HTTP :8080]
    PD[(PostgreSQL Productos<br/>productos_db :5432)]
    V[API Ventas<br/>HTTP :8080]
    VD[(PostgreSQL Ventas<br/>ventas_db :5432)]
    W[Web de tienda<br/>HTTP :80]
    DC[Debezium Kafka Connect<br/>HTTP :8083]
    RP[Redpanda<br/>Kafka :9092]
    N[Normalizador CDC]
    B[Consumidor Raw Bronze]
    L[(MinIO Lake<br/>Bronze y Gold)]
    G[Constructor Gold<br/>Python + DuckDB]
    DL[Loader DWH]
    DW[(PostgreSQL dwh_db)]
    MB[Metabase BI]
    U --- UD
    P --- PD
    V --- VD
    UD -->|WAL lógico| DC
    PD -->|WAL lógico| DC
    VD -->|WAL lógico| DC
    DC -->|Topics fuente Debezium| RP
    RP --> N
    RP --> B --> L
    L --> G --> L
    L --> DL --> DW --> MB
    N -->|ecommerce.usuarios / productos / ventas / ventas_items| RP
  end

  C[Cliente local] -->|localhost:8001| U
  C -->|localhost:8002| P
  C -->|localhost:8003| V
  C -->|localhost:8080| W
  W -->|API| P
  W -->|API| V
  W -->|login| U
  V -->|validación y stock| P
  D[Herramienta SQL local] -->|localhost:5433| UD
  D -->|localhost:5434| PD
  D -->|localhost:5435| VD
```

La web sirve la interfaz estática; el navegador consume las APIs de Usuarios, Productos y Ventas. Usuarios emite JWT HS256 de 30 minutos y Ventas valida el token en `POST /ventas`; los otros endpoints siguen públicos. Cada API registra las solicitudes en formato JSON. Cada API persiste sus propios datos en su PostgreSQL. La implementación de seguridad y observabilidad de Fase 2 está completada; sus decisiones están en [ADR-002](../decisiones/ADR-002-observabilidad-y-seguridad.md).

La Fase 3 conserva tres conectores Debezium: Usuarios captura `usuarios`, Productos captura `productos` y Ventas captura `ventas` y `ventas_items`. El consumidor publica INSERT/UPDATE normalizados en los cuatro topics públicos correspondientes; los tres topics previos mantienen su contrato. Ignora snapshots y cambios DELETE. `password_hash` no se incluye en los eventos de Usuarios. Los eventos nativos se conservan en topics fuente y la normalización ofrece entrega al menos una vez. La decisión está en [ADR-003](../decisiones/ADR-003-cdc.md). El flujo de las tres entidades originales se verificó el 4 de noviembre de 2026; la ampliación de `ventas_items` se verifica en el seguimiento del proyecto.

Para modelar ventas a nivel de línea, `ventas_items.id` es la clave de cada fila de `fact_ventas`; `venta_id` se conserva como referencia y agrupador. El precio histórico viene de `ventas_items.precio_unitario`; el precio actual de producto se guarda en `dim_producto`. El modelo y sus reglas están en [ADR-005](../decisiones/ADR-005-modelo-gold.md).

La decisión de Bronze está en [ADR-004](../decisiones/ADR-004-granularidad-bronze.md): los topics fuente nativos de Debezium se guardan sin transformación en Parquet en MinIO, particionados por entidad y fecha UTC de ingestión. Se preservan envelope Debezium y metadatos Kafka. Los snapshots incrementales recuperaron el histórico sin cambiar `snapshot.mode` ni la política de snapshots normalizados de ADR-003. La integración Bronze se validó con 26 objetos; DuckDB reconstruye las cuatro tablas Gold y [ADR-005](../decisiones/ADR-005-modelo-gold.md) documenta el esquema.

La Fase 5 materializa las tablas Gold de forma transaccional en `dwh_db` y configura Metabase en `http://localhost:3000`. El loader reemplaza las cuatro tablas en una sola transacción. [ADR-006](../decisiones/ADR-006-serving-layer.md) registra la elección de Postgres para serving y los dashboards automatizados.

## Alcance de usuarios PostgreSQL

El ejercicio exige una base de datos PostgreSQL independiente por servicio y la configuración mediante archivos `.env`, pero no exige usuarios PostgreSQL administrativos separados, roles adicionales ni una configuración de privilegios mínimos. Se mantienen `usuarios_app`, `productos_app` y `ventas_app` tal como están configurados, sin añadir permisos o roles adicionales.

### Nota histórica — Fase 0

Al cierre de Fase 0, las APIs eran placeholders con una ruta `/health` y todavía no conectaban con PostgreSQL. La lógica de negocio y la persistencia se incorporaron durante la Fase 1.
