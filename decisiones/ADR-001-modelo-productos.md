# ADR-001: modelo de categorías de Productos

## Contexto

El modelo de Productos debe definir cómo se almacena la categoría asociada a cada producto. El ejercicio presenta como modelo base una columna `categoria` de texto en la tabla `productos` y plantea como alternativa normalizar las categorías en una tabla independiente.

## Alternativas consideradas

### A. Categoría desnormalizada como texto en `productos`

Cada fila de `productos` almacena directamente el nombre de la categoría.

**Ventajas:**

- Coincide con el modelo SQL base del ejercicio.
- Mantiene el esquema y las consultas más sencillos.
- Evita relaciones y `JOIN` que no son necesarios para los requisitos actuales.

**Desventajas:**

- El nombre de una categoría puede repetirse en muchas filas.
- La coherencia de los valores depende de las validaciones y normalización aplicadas por el servicio.

### B. Categorías normalizadas en una tabla separada

Se crea una tabla de categorías con su propio identificador y los productos referencian esa tabla.

**Ventajas:**

- Reduce la repetición de nombres de categoría.
- Permite centralizar la identidad y los datos de cada categoría.
- La relación puede hacerse cumplir mediante una clave foránea.

**Desventajas:**

- Añade una tabla y una relación al modelo.
- Requiere consultas con `JOIN` para recuperar o filtrar categorías.
- Añade complejidad de persistencia y de gestión que no requieren los objetivos actuales.

## Decisión

Se elige la alternativa A: la categoría se almacenará directamente como texto en la tabla `productos`. No se creará una tabla separada de categorías.

## Motivo de la elección

Se prioriza mantener sencilla la Fase 1 y concentrar el aprendizaje en FastAPI, PostgreSQL, persistencia, validaciones y comunicación entre microservicios. Normalizar las categorías añadiría relaciones y `JOIN` que no son necesarios para los requisitos actuales. La alternativa elegida también coincide con el modelo SQL base planteado por el ejercicio.
