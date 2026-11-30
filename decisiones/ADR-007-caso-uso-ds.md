# ADR-007: caso de uso de Data Science

**Estado:** aceptado
**Fecha:** 29 de noviembre de 2026

## Contexto

La Fase 6 requiere elegir un caso de uso y aprovechar el esquema Gold ya materializado en PostgreSQL. El conjunto de datos local todavía es pequeño, por lo que una evaluación de clustering puede no ser estadísticamente significativa.

## Decisión

Implementar segmentación RFM como primer caso de uso. Se agrupan compras por usuario: recency son los días desde su última compra disponible, frequency cuenta ventas distintas y monetary suma el importe de sus líneas. Se consulta `fact_ventas` unido a `dim_tiempo` en `dwh_db`; las líneas de una misma venta cuentan como una compra.

Se probarán K-Means de 2 a 4 grupos (limitado por el número de usuarios) con features escaladas. Silhouette se reportará solo cuando haya suficientes usuarios y etiquetas válidas; con datos insuficientes el notebook explicará la limitación sin fallar. Los segmentos se perfilan con medianas y se interpretan como hipótesis de negocio, no como etiquetas semánticas garantizadas por el algoritmo.

## Alternativas

- Predicción de recompra: descartada para esta primera iteración porque los datos actuales no ofrecen historial temporal suficiente para separar entrenamiento y validación sin fuga de información.
- Entrenar directamente desde Gold Parquet: se elige el DWH existente para reutilizar el serving layer y simplificar la conexión local.

## Consecuencias

El notebook será reproducible contra el DWH local y requerirá `pandas`, `scikit-learn` y `psycopg`. Con pocos clientes, la calidad del clustering no debe generalizarse; habrá que cargar más compras antes de usar segmentos para acciones reales.
