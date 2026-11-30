# Resumen diario de ventas (Fase 7)

El agente consulta directamente las tablas `dim_tiempo`, `dim_producto` y `fact_ventas` del DWH. SQL obtiene ingresos, pedidos, unidades, producto destacado y promedio diario de los siete días anteriores; Python aplica las reglas de comparación y alerta. Ollama redacta únicamente una frase ejecutiva localmente. Las cifras del informe siempre proceden de las consultas, y si el modelo no está disponible se utiliza una frase determinista.

## Ejecución local con Docker Compose

1. Inicia Ollama: `docker compose --profile agent up -d ollama`.
2. Descarga el modelo local: `docker compose --profile agent exec ollama ollama pull llama3.2:1b`.
3. Genera el informe de hoy: `docker compose --profile agent run --build --rm daily-agent`.
4. Para una fecha concreta: `docker compose --profile agent run --build --rm daily-agent --fecha 2026-11-04`.

Los informes quedan en `agente/resumenes/resumen_<fecha>.md`. El modelo se guarda en el volumen `ollama-data`; la inferencia se ejecuta en el equipo, sin API externa de pago. Para validar tres fechas con los datos locales del proyecto, ejecutar en orden `2026-11-04`, `2026-11-05` y `2026-11-06`; no se insertan datos artificiales. El DWH de validación tiene ventas reales solo el 4 de noviembre de 2026, por lo que los otros informes deben mostrar cero actividad y la alerta que corresponda según su referencia semanal.
