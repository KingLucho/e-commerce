# E-commerce — ejercicio integrador

Proyecto local de e-commerce desarrollado por fases con tres microservicios independientes y bases de datos PostgreSQL propias.

## Estado actual

Las Fases 1 y 2 están implementadas y verificadas. La Fase 3 usa Debezium con Kafka Connect para capturar cambios desde el WAL de las tres bases PostgreSQL y Redpanda como broker. El consumidor normaliza INSERT/UPDATE en `ecommerce.usuarios`, `ecommerce.productos`, `ecommerce.ventas` y `ecommerce.ventas_items`. La ampliación de líneas y la recuperación histórica por snapshots incrementales se validaron operativamente el 5 de noviembre de 2026. El diseño CDC está registrado en [ADR-003](decisiones/ADR-003-cdc.md). Raw Bronze y Gold se validaron con MinIO AIStor el 15 de noviembre de 2026: Bronze contiene 26 objetos y Gold publica las cuatro tablas del esquema estrella, con tres filas de hechos que coinciden con `ventas_items`. Las decisiones están en [ADR-004](decisiones/ADR-004-granularidad-bronze.md) y [ADR-005](decisiones/ADR-005-modelo-gold.md); el [seguimiento del proyecto](docs/seguimiento-proyecto.md) recoge la verificación.

Para reconstruir Gold con los servicios locales activos, ejecuta `docker compose run --build --rm gold-builder`. Es una reconstrucción completa e idempotente desde `lake/bronze/`; publica `dim_tiempo`, `dim_usuario`, `dim_producto` y `fact_ventas` en `lake/gold/`.

## Data Science: segmentación RFM

La primera iteración de la Fase 6 está en `data-science/segmentacion_rfm.ipynb` y consulta el DWH local. Instala sus dependencias con `python -m pip install -r data-science/requirements.txt`; con los servicios analytics activos, configura `DWH_HOST=localhost`, `DWH_PORT=5436` y las credenciales `POSTGRES_DB`, `POSTGRES_USER` y `POSTGRES_PASSWORD` desde `secrets/dwh.env`, y ejecuta el notebook. Desde un contenedor de la red Compose, usa `DWH_HOST=dwh-db` y `DWH_PORT=5432`. El notebook calcula RFM por cliente, prueba K-Means y muestra silhouette cuando el tamaño y variedad de la muestra lo permiten.

## Serving y dashboards BI

La Fase 5 materializa Gold en PostgreSQL (`dwh_db`) y publica Metabase en `http://localhost:3000`. Antes del primer arranque, prepara los secretos locales ignorados por Git a partir de las plantillas en `dwh/` y sustituye los marcadores `CHANGE_ME` por valores aleatorios. `POSTGRES_PASSWORD` y `DWH_PASSWORD` deben tener el mismo valor; la contraseña de Metabase y su clave de cifrado deben ser diferentes. La clave de cifrado debe estar en Base64 y conservarse después del primer arranque.

```powershell
New-Item -ItemType Directory -Force secrets
if (!(Test-Path secrets/dwh.env)) { Copy-Item dwh/dwh.env.example secrets/dwh.env }
if (!(Test-Path secrets/bi.env)) { Copy-Item dwh/bi.env.example secrets/bi.env }
if (!(Test-Path secrets/metabase-key.env)) { Copy-Item dwh/metabase-key.env.example secrets/metabase-key.env }
docker compose --profile analytics up --build -d dwh-db metabase
docker compose --profile analytics run --build --rm gold-builder
docker compose --profile analytics run --build --rm dwh-loader
docker compose --profile analytics run --build --rm metabase-provisioner
```

El provisionador crea de forma idempotente la cuenta administradora, conecta el datasource `E-commerce DWH` y configura tres dashboards: ingresos por categoría, ventas semanales y ticket promedio. Las credenciales de acceso están en el archivo local `secrets/bi.env`. Para actualizar el DWH cuando cambie Gold, vuelve a ejecutar `dwh-loader`; para reconstruir dashboards/datasource, ejecuta `metabase-provisioner`.

Verificaciones de cierre de Fase 1: Usuarios, 50 pruebas; Productos, 60; Ventas, 54. En Fase 2: Usuarios, 52; Productos, 61; Ventas, 57. En Fase 3 y la ampliación: 9 pruebas unitarias CDC pasan; se comprobó el INSERT de una línea de venta desde la API hasta su topic fuente y normalizado. El [seguimiento del proyecto](docs/seguimiento-proyecto.md) recoge los resultados.

## Requisitos

- Docker Compose v2.1.1 o posterior.
- Python 3.13 para ejecutar las pruebas localmente.

## Arranque local

Crea los archivos de configuración locales a partir de las plantillas:

```powershell
Copy-Item servicios/usuarios/.env.example servicios/usuarios/.env
Copy-Item servicios/productos/.env.example servicios/productos/.env
Copy-Item servicios/ventas/.env.example servicios/ventas/.env
```

En cada `.env`, sustituye la contraseña de ejemplo y mantén sincronizados `POSTGRES_PASSWORD` y la contraseña de `DATABASE_URL`. Configura además el mismo `JWT_SECRET` (una cadena aleatoria de al menos 32 caracteres) en `servicios/usuarios/.env` y `servicios/ventas/.env`. Después inicia todos los servicios:

```powershell
docker compose up --build -d
docker compose ps
```

La tienda queda en `http://localhost:8080`. Las APIs están en `http://localhost:8001` (Usuarios), `http://localhost:8002` (Productos) y `http://localhost:8003` (Ventas); cada una publica `/docs` y `/health`. PostgreSQL se publica en los puertos 5433, 5434 y 5435.

En la primera visita, crea una cuenta o inicia sesión desde la tienda. El registro usa `POST /usuarios`; después inicia sesión con el mismo correo y contraseña. Crea al menos un producto mediante la API de Productos para probar una compra. El catálogo solo se muestra durante una sesión autenticada; el token se conserva en memoria, se cierra sesión al recargar o salir y expira a los 30 minutos.

## Pruebas

Crea `.env.test` por servicio a partir de su plantilla y sustituye `CHANGE_ME` por una contraseña de prueba local:

```powershell
Copy-Item servicios/usuarios/.env.test.example servicios/usuarios/.env.test
Copy-Item servicios/productos/.env.test.example servicios/productos/.env.test
Copy-Item servicios/ventas/.env.test.example servicios/ventas/.env.test
```

Prepara un entorno virtual para cada servicio e instala sus dependencias de desarrollo:

```powershell
py -3.13 -m venv servicios/usuarios/.venv
servicios/usuarios/.venv/Scripts/python -m pip install -r servicios/usuarios/requirements-dev.txt
py -3.13 -m venv servicios/productos/.venv
servicios/productos/.venv/Scripts/python -m pip install -r servicios/productos/requirements-dev.txt
py -3.13 -m venv servicios/ventas/.venv
servicios/ventas/.venv/Scripts/python -m pip install -r servicios/ventas/requirements-dev.txt
```

Inicia las bases de datos aisladas para pruebas y ejecuta cada suite:

```powershell
docker compose -f docker-compose.test.yml up -d --wait
Push-Location servicios/usuarios; ..\.venv\Scripts\python -m pytest; Pop-Location
Push-Location servicios/productos; ..\.venv\Scripts\python -m pytest; Pop-Location
Push-Location servicios/ventas; ..\.venv\Scripts\python -m pytest; Pop-Location
docker compose -f docker-compose.test.yml down --volumes
```

Ventas prueba la persistencia en PostgreSQL y simula respuestas de Productos para verificar stock, fallos y compensaciones. Productos incluye verificaciones de sus restricciones de base de datos. Los `.env` locales y entornos virtuales están excluidos de Git.

## Documentación

- [Contratos de API](docs/contratos-api.md)
- [Arquitectura](docs/arquitectura.md)
- [Seguimiento del proyecto](docs/seguimiento-proyecto.md)
- [ADR-002: observabilidad y seguridad básica](decisiones/ADR-002-observabilidad-y-seguridad.md)
- [ADR-000: arquitectura](decisiones/ADR-000-arquitectura.md)
- [ADR-001 y decisiones complementarias](decisiones/ADR-001-modelo-productos.md)
- [Enunciado del ejercicio](ejercicio_integrador_v2.md)
