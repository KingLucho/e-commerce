# ADR-001c: Pydantic v2 para los esquemas de API

## Contexto y alternativas consideradas

Los microservicios utilizarán esquemas Pydantic para validar y documentar sus APIs. Los importes monetarios deben conservarse como `Decimal` y representarse como cadenas decimales en JSON y OpenAPI.

### A. Pydantic v1

Mantener la generación anterior de Pydantic, con sus mecanismos de validación, serialización y personalización del esquema. Para conservar compatibilidad habría que fijar versiones de FastAPI que acepten Pydantic v1.

### B. Pydantic v2

Utilizar la versión actual de Pydantic, con sus mecanismos de validación, serialización y generación de JSON Schema.

## Decisión

Los tres microservicios utilizarán Pydantic v2. No se utilizará Pydantic v1 ni se limitará FastAPI a versiones antiguas para mantener compatibilidad.

Se mantiene la decisión de modelar los importes monetarios como `Decimal`. La API los representará como cadenas en JSON, y OpenAPI documentará esos campos de forma coherente con el contrato.

## Motivo de la elección

Pydantic v2 es coherente con las versiones actuales de FastAPI y permite mantener la orientación vigente del stack, sin introducir compatibilidad con Pydantic v1 ni limitar FastAPI a versiones antiguas. La representación acordada mantiene la coherencia entre `Decimal`, las respuestas JSON y la documentación OpenAPI.

## Tipo reutilizable para importes monetarios

Se definirá un tipo reutilizable basado en `Annotated[Decimal, ...]` que centralizará la serialización de importes como cadenas JSON y su representación correspondiente en OpenAPI.

Este tipo se utilizará de forma coherente en Productos y Ventas para campos como `precio`, `precio_unitario` y `total`. Se mantiene `Decimal` en Pydantic y `NUMERIC(10,2)` en PostgreSQL. El objetivo es evitar duplicación y diferencias de comportamiento entre los microservicios.

La abstracción se limitará a lo necesario para mantener esta representación coherente; no se añadirá una capa más amplia de utilidades monetarias.

## Ubicación del tipo monetario

Productos y Ventas mantendrán cada uno su propia definición local del tipo monetario reutilizable. Ambos servicios deberán conservar el mismo comportamiento: `Decimal`, serialización JSON como cadena y representación coherente en OpenAPI.

En Fase 1 no se creará un módulo ni un paquete `common` compartido. Se prioriza la independencia del código, las dependencias y los builds de cada microservicio. Se acepta la pequeña duplicación de esta definición para evitar una dependencia de código compartido innecesaria.

## Tipo reutilizable para fechas

Cada microservicio tendrá su propia definición local de un tipo reutilizable basado en `Annotated[datetime, ...]`. El tipo centralizará la conversión a UTC, la serialización en formato ISO 8601 terminado en `Z` y la representación correspondiente en OpenAPI.

Todos los campos de fecha del servicio utilizarán este tipo para mantener un comportamiento coherente. PostgreSQL conservará `TIMESTAMPTZ`. No se creará un módulo ni un paquete `common` compartido; se acepta la pequeña duplicación para mantener la independencia de los microservicios.

## Construcción de respuestas desde SQLAlchemy ORM

Los esquemas de respuesta Pydantic podrán construirse directamente desde objetos SQLAlchemy ORM mediante `from_attributes=True`. Esto evita mapeos manuales repetitivos cuando los nombres de los campos coinciden.

Los esquemas Pydantic seguirán definiendo explícitamente qué campos forman parte de cada respuesta. `from_attributes=True` no implica exponer automáticamente todos los atributos del modelo ORM; los campos internos o sensibles que no formen parte del esquema de respuesta no aparecerán en la API. Esta decisión se aplica a los tres microservicios.

## Campos desconocidos en cuerpos de entrada

Los esquemas Pydantic de entrada rechazarán mediante `extra="forbid"` los campos que no estén definidos en el contrato. Esto permite detectar errores tipográficos o payloads incompatibles en el cliente en lugar de ignorarlos silenciosamente. La respuesta será el error de validación estándar de FastAPI/Pydantic.

Esta regla se aplicará a los cuerpos JSON de entrada de los tres microservicios. Aceptar un campo nuevo requerirá incorporarlo explícitamente al esquema correspondiente.

## Clase base local para esquemas de entrada

Cada microservicio tendrá una clase base local para sus esquemas Pydantic de entrada, que configurará `extra="forbid"` mediante la configuración de Pydantic v2. Los esquemas de entrada heredarán de esa clase para aplicar la regla de forma centralizada, evitando repetir la configuración y reduciendo el riesgo de olvidarla.

La clase base será propia de cada microservicio; no se creará un paquete compartido entre servicios. Esta configuración se aplicará a los esquemas de entrada. Los esquemas de respuesta no heredarán de ella automáticamente si no corresponde a su función.

## Validación y normalización de datos de entrada

Las validaciones y normalizaciones propias de los datos de entrada se realizarán mediante Pydantic v2 antes de que los datos lleguen a las rutas, utilizando los validadores de Pydantic cuando sean necesarios para implementar las reglas del contrato. Las normalizaciones contractuales, como `strip()` o la conversión a minúsculas cuando corresponda, se harán en los esquemas para evitar repetir estas operaciones en las rutas. Los esquemas entregarán a la lógica de operación datos ya validados y normalizados.

Las reglas que dependan del estado actual de la base de datos o de otros servicios seguirán siendo responsabilidad de la lógica de negocio, no de Pydantic. Los errores de validación de entrada utilizarán el mecanismo estándar de FastAPI/Pydantic.

## Modelos Pydantic para grupos de parámetros de consulta

Los parámetros de consulta relacionados se agruparán en modelos Pydantic cuando formen parte de un mismo conjunto de filtros. En Productos, `categoria`, `precio_min` y `precio_max` formarán parte del modelo de filtros correspondiente. Las validaciones individuales y las reglas que relacionen varios parámetros, como `precio_min <= precio_max`, se realizarán en ese modelo.

La ruta recibirá los filtros ya validados y normalizados y se concentrará en ejecutar la operación correspondiente. Esto mantiene la coherencia con la decisión de centralizar en Pydantic las validaciones y normalizaciones propias de la entrada. No se agruparán parámetros que no estén conceptualmente relacionados solo por conveniencia técnica.

Los modelos Pydantic utilizados para agrupar query parameters rechazarán campos adicionales mediante `extra="forbid"`. Un parámetro de consulta no definido en el modelo producirá el error estándar de validación de FastAPI/Pydantic, evitando que errores tipográficos se ignoren silenciosamente. Los filtros aceptados deberán estar definidos explícitamente en el contrato de cada endpoint, en coherencia con `extra="forbid"` en los esquemas de entrada.

## Esquemas de respuesta en endpoints

Los endpoints declararán explícitamente su esquema de respuesta mediante `response_model`. Los esquemas utilizarán `from_attributes=True` cuando deban construirse a partir de objetos ORM de SQLAlchemy. FastAPI/Pydantic validará y convertirá el resultado ORM según el esquema declarado; `response_model` controlará y filtrará los campos expuestos y definirá la documentación de salida en OpenAPI.

No se realizará manualmente `model_validate()` en cada endpoint cuando no exista una transformación adicional que lo justifique. Si en el futuro se necesita una transformación específica que no pueda resolverse mediante `response_model`, se tratará como una necesidad particular de ese endpoint sin cambiar esta decisión general.

## Documentación de errores conocidos en OpenAPI

Los endpoints declararán mediante `responses` los códigos de error conocidos y esperados que formen parte de su contrato. La documentación de `/docs` reflejará tanto las respuestas de éxito como los errores previstos. `docs/contratos-api.md` seguirá siendo la referencia detallada del contrato y no será sustituido por OpenAPI.

Solo se documentarán los errores conocidos y esperados para cada endpoint, no cualquier posible excepción interna. Esta decisión afecta a la documentación del contrato y no modifica por sí misma la lógica de manejo de errores.

Los errores HTTP conocidos utilizarán en OpenAPI el esquema estándar de FastAPI para errores HTTP con el cuerpo `{"detail": "..."}`. Los errores de validación `422` utilizarán el esquema estándar de validación de FastAPI/Pydantic. Los esquemas correspondientes se incluirán en las respuestas OpenAPI de los endpoints cuando corresponda y describirán los cuerpos que realmente genera la aplicación, sin crear formatos de error personalizados que no estén definidos en el contrato.

`docs/contratos-api.md` seguirá siendo la referencia detallada del contrato, mientras OpenAPI reflejará su forma técnica. Esta decisión es únicamente de documentación y no modifica el mecanismo real de generación de errores.

Cada microservicio podrá definir un modelo Pydantic pequeño con `detail: str` para representar el cuerpo estándar de error HTTP `{"detail": "..."}` en OpenAPI. Se utilizará únicamente como esquema de documentación; no cambiará ni reemplazará el mecanismo real mediante el cual FastAPI genera los errores HTTP. El esquema podrá reutilizarse en las respuestas OpenAPI de varios endpoints del servicio.

Las respuestas `422` mantendrán el esquema estándar de validación de FastAPI/Pydantic. El modelo de error HTTP será local a cada microservicio; no se creará un paquete compartido entre servicios.


## Validación de IDs en las rutas de Productos

`GET /productos/{id}` y `PUT /productos/{id}/stock` validarán el `id` en la capa de API/Pydantic antes de acceder a PostgreSQL. Debe ser un entero positivo dentro del rango de `INTEGER` de PostgreSQL. Los valores no positivos, no enteros o fuera del rango producirán el error estándar de validación `422`; un ID válido que no corresponda a ningún producto producirá `404`. La comprobación del rango no se delegará a PostgreSQL. Esta regla mantiene la validación previa coherente con la acordada para otros IDs y valores numéricos del contrato.

## Formato de entrada de importes monetarios

Los campos monetarios recibidos en JSON, como `precio`, deberán enviarse como cadenas decimales, por ejemplo `"19.99"`; no se aceptarán números JSON como `19.99`. Pydantic convertirá las cadenas válidas al tipo `Decimal`. No se utilizará `float` para representar importes. Este formato mantiene coherencia entre el contrato, la entrada y la representación monetaria de salida. OpenAPI documentará estos campos como cadenas decimales.

## Notación decimal fija para importes

Los importes monetarios recibidos por la API deberán utilizar notación decimal fija. Se aceptarán valores como `"19.99"` y se rechazarán valores en notación científica como `"1.999E1"`. La validación rechazará la notación científica antes de convertir el valor a `Decimal`. Así se mantiene el formato de entrada estricto y uniforme acordado para los importes. OpenAPI reflejará el formato decimal fijo esperado.

## Espacios exteriores en importes de entrada

Antes de validar y convertir una cadena monetaria, se eliminarán los espacios al inicio y al final. Por ejemplo, `" 19.99 "` se normalizará a `"19.99"` y será aceptado. Después del recorte se aplicarán las reglas acordadas: notación decimal fija, sin notación científica, máximo dos decimales y límites de `NUMERIC(10,2)`. No se modificarán espacios internos ni se aceptarán otros formatos monetarios.

## Máximo de dígitos decimales escritos

El formato monetario de entrada admite como máximo dos dígitos después del punto decimal. Por tanto, `"19"`, `"19.9"` y `"19.99"` son válidos; `"19.990"` y `"19.999"` se rechazan. El límite se aplica a los dígitos escritos, incluidos los ceros finales. No se aceptarán valores con más posiciones decimales para normalizarlos posteriormente.

## Límite de dígitos enteros escritos en importes

El importe podrá contener como máximo ocho dígitos escritos antes del punto decimal, contando también los ceros iniciales. `"00000019.99"` será válido porque contiene ocho dígitos enteros; `"000000019.99"` se rechazará porque contiene nueve. No se eliminarán los ceros iniciales antes de aplicar esta validación. Se mantienen el máximo de dos dígitos después del punto y la prohibición de notación científica.

## Signo explícito en importes de entrada

Los importes positivos deberán escribirse sin signo explícito: `"19.99"` será válido y `"+19.99"` será rechazado. Para `precio`, los valores negativos también se rechazarán conforme a la regla `precio >= 0`. Primero se recortarán los espacios exteriores según la decisión previa y después se validará el formato. El formato monetario no se ampliará para aceptar signos positivos explícitos.

## Rechazo de importes con signo negativo

Para el campo `precio`, se rechazará cualquier importe que comience con el signo `-`, incluido `"-0.00"`. Aunque numéricamente `-0.00` sea equivalente a cero, el formato de entrada no permitirá signos negativos. Se mantiene la regla `precio >= 0`; no será necesario conservar ni normalizar una representación de cero negativo.

## Dígitos obligatorios alrededor del punto decimal

Un importe entero como `"19"` es válido. Un importe decimal como `"19.9"`, `"19.99"` o `"0.99"` también es válido. Se rechazarán `".99"` y `"19."`: si se utiliza el punto, debe haber dígitos antes y después. No se completará un cero antes del punto ni se eliminará un punto final mediante normalización. Se mantienen las reglas de notación decimal fija, máximo dos decimales, sin notación científica y sin signos explícitos.

## Formato de dos decimales en importes de salida

Todos los importes de las respuestas de la API, incluidos precios y totales, se serializarán como cadenas JSON con exactamente dos decimales: `19` como `"19.00"`, `19.9` como `"19.90"`, `19.99` como `"19.99"` y `0` como `"0.00"`. No se representarán como números JSON. Se mantendrá la precisión decimal usando `Decimal`, sin convertir los importes a `float`.

## Rango de `ajuste` para Productos

`ajuste` deberá ser un entero con signo dentro del rango de `INTEGER` de PostgreSQL, de `-2147483648` a `2147483647`. La API validará este rango antes e independientemente de consultar el stock actual; un valor fuera de rango producirá `422`. Se mantiene el rechazo de `ajuste = 0`. Si el ajuste está dentro del rango pero dejaría el stock por debajo de cero, se devolverá `409 Conflict`. Si el resultado superaría el máximo de `INTEGER`, se rechazará con un error de validación y el stock no se modificará. El `UPDATE` seguirá siendo atómico y garantizará que el stock nunca quede negativo.

## Precisión fraccional de las fechas de salida

Las fechas de la API se mantendrán en ISO 8601 y siempre en UTC. Si los microsegundos son cero, la respuesta omitirá la parte fraccional, por ejemplo `"2026-09-28T14:30:00Z"`. Si existe una fracción distinta de cero, se conservará la precisión disponible, por ejemplo `"2026-09-28T14:30:00.123456Z"`. No se añadirán ceros fraccionales innecesarios para imponer una longitud fija ni se perderá precisión temporal durante la serialización.

## Alias monetario local compartido por entrada y salida

Cada microservicio definirá localmente un alias monetario reutilizable y lo utilizará tanto para validar importes recibidos como para serializarlos en respuestas. Las entradas deberán ser cadenas JSON y cumplir todas las reglas acordadas: notación decimal fija, sin notación científica, máximo dos decimales, sin signo `+`, sin valores negativos cuando corresponda y el resto de reglas estrictas de formato documentadas. Las salidas serán cadenas con exactamente dos decimales, por ejemplo `"19.00"`, `"19.90"` y `"19.99"`. Internamente se utilizará `Decimal`, nunca `float`. El alias será local a cada microservicio; no se creará un módulo `common` compartido.

## Patrón monetario en OpenAPI

El esquema OpenAPI del importe lo representará como `string` e incluirá un patrón que refleje la sintaxis decimal fija acordada: hasta ocho dígitos enteros y hasta dos dígitos decimales; si existe parte decimal, habrá dígitos a ambos lados del punto. El patrón respetará el conteo de ceros iniciales y rechazará más de dos dígitos decimales. No permitirá signos positivos o negativos ni notación científica.

El patrón no representará el recorte de espacios exteriores: esa normalización ocurre antes de validar. La descripción del campo indicará que se recortan esos espacios antes de la validación. Los ejemplos de OpenAPI incluirán casos válidos representativos (`"19"`, `"19.9"`, `"19.99"` y `"00000019.99"`) y dejarán claras formas rechazadas como `"19.990"`, `"+19.99"` y `"1.999E1"`. Internamente se seguirá usando `Decimal`; las respuestas se serializarán como cadenas con exactamente dos decimales.

## Dígitos ASCII en importes monetarios

Los importes aceptarán exclusivamente dígitos ASCII `0-9`; no se aceptarán dígitos decimales Unicode como `١٩.٩٩`. El patrón OpenAPI utilizará explícitamente `[0-9]`. No se convertirán dígitos Unicode antes de construir el `Decimal`. Esta regla busca la máxima interoperabilidad entre clientes y herramientas OpenAPI y mantiene la representación decimal habitual de JSON. Se conservan las demás reglas acordadas: recorte de espacios exteriores antes de validar, punto decimal, hasta ocho dígitos enteros, hasta dos decimales, sin signos y sin notación científica.