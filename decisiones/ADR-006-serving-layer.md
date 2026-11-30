# ADR-006: Serving layer PostgreSQL y Metabase

**Estado:** Aceptado
**Fecha:** 15 de noviembre de 2026

## Contexto

La Fase 5 necesita una fuente relacional para Metabase y el enunciado recomienda materializar Gold en PostgreSQL como camino de menor fricción. El seguimiento anterior citaba un ADR-005 de Data Warehouse y un ADR-006 de Ciencia de Datos, aunque esos archivos no estaban presentes. ADR-005 se creó para cerrar el modelo Gold; esta decisión continúa la secuencia documental del repositorio como ADR-006. El enunciado original se conserva sin cambios.

## Decisión

1. Se añade un servicio PostgreSQL 16 aislado, publicado en el host por el puerto `5436`, con base `dwh_db` y su volumen `dwh-db-data`.
2. El DWH contiene las cuatro tablas Gold, con PK, FK, tipos y restricciones explícitas. `fact_ventas.venta_item_id` es la clave de cada línea.
3. `dwh/warehouse_loader.py` lee los cuatro Parquet `lake/gold/` y reemplaza las filas del DWH en una única transacción. Valida el esquema antes de abrir la transacción; los lectores ven la versión previa o la nueva completa.
4. Metabase Open Source corre en la imagen oficial fijada a `metabase/metabase:v0.65.4`. Para el entorno local de aprendizaje, el estado interno de Metabase usa H2 en el volumen persistente `metabase-data`; la base analítica sigue siendo PostgreSQL.
5. `MB_ENCRYPTION_SECRET_KEY` se mantiene en un archivo local ignorado por Git para proteger las credenciales de base guardadas en Metabase.
6. El provisionador configura por API el datasource `E-commerce DWH` y tres dashboards con preguntas de negocio sobre ingresos por categoría, tendencia semanal y ticket promedio. Reejecutarlo reutiliza dashboards y preguntas con el mismo nombre.
7. Contraseñas y claves se guardan en `secrets/`, excluido de Git. Los servicios puntuales de carga y configuración viven en el perfil Compose `analytics`.

## Consecuencias

- Metabase consulta Postgres directamente y puede explorar las cuatro tablas en el navegador de datos.
- La sincronización DWH es una reconstrucción completa, transaccional y repetible; no es CDC hacia el DWH.
- H2 y las credenciales de desarrollo son apropiadas para este stack local. Una instalación permanente debería respaldar el estado de Metabase y migrar su aplicación a PostgreSQL.
- El servicio de serving es independiente de las bases operacionales de Usuarios, Productos y Ventas.

## Verificación

- El DWH contiene las cuatro tablas y respeta las claves foráneas.
- Los conteos DWH coinciden con los Parquet Gold.
- Metabase se conecta a `dwh_db`, lista las cuatro tablas y muestra los dashboards y sus gráficos.
