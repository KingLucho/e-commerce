# ADR-001b: estructura interna de los microservicios

## Contexto

Los servicios necesitan organizar la aplicación FastAPI, la configuración de PostgreSQL, los modelos SQLAlchemy, los esquemas Pydantic y las rutas. La estructura elegida para Productos servirá como patrón para Usuarios y Ventas.

## Alternativas consideradas

### A. Organización compacta

Concentrar la mayor parte de los componentes del servicio en pocos archivos.

**Ventajas:**

- Menos archivos y estructura inicial más sencilla.
- Permite empezar con rapidez en un servicio pequeño.

**Desventajas:**

- Mezcla responsabilidades distintas.
- Los archivos pueden crecer y resultar más difíciles de mantener y recorrer.

### B. Organización por responsabilidades

Separar aplicación, configuración de base de datos, modelos, esquemas y rutas en módulos propios.

**Ventajas:**

- Facilita localizar cada responsabilidad.
- Favorece el aprendizaje y el mantenimiento al distinguir las partes del servicio.
- Proporciona un patrón consistente para los tres microservicios.

**Desventajas:**

- Introduce más archivos y estructura desde el inicio.
- Requiere entender cómo se conectan los módulos entre sí.

## Decisión

Se elige la alternativa B. Productos tendrá una estructura equivalente a:

```text
productos/
├── app/
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   └── routers/
│       └── productos.py
└── requirements.txt
```

Esta estructura servirá como patrón para Usuarios y Ventas. Por ahora no se añadirán capas como `repositories`, `services` o `utils` si no son necesarias para los requisitos de Fase 1.

## Motivo de la elección

Se busca facilitar el aprendizaje, el mantenimiento y la localización de responsabilidades, manteniendo una separación clara sin introducir una arquitectura más compleja de la necesaria.
## Separación del código de producción y las pruebas

Cada microservicio tendrá su propio directorio `tests/` al mismo nivel que `app/`. `app/` contendrá exclusivamente el código de ejecución del servicio y `tests/` contendrá sus pruebas automatizadas. Esta estructura mantiene una separación clara entre código de producción y código de pruebas, y se aplicará de forma independiente a Usuarios, Productos y Ventas.

## Fábrica de aplicaciones FastAPI

Cada microservicio expondrá una función `create_app(settings)` que construirá y devolverá la instancia FastAPI. La configuración se recibirá explícitamente por la fábrica en lugar de quedar fijada al importar el módulo. La ejecución normal construirá la aplicación con la configuración habitual del servicio y las pruebas podrán construirla con los ajustes cargados desde `.env.test`.

Esta estrategia facilita el aislamiento y la configuración específica de las pruebas. Se acepta la pequeña complejidad adicional de la fábrica porque mejora la testabilidad y hace explícita la dependencia de configuración.

## Módulo local para restricciones conocidas

Cada microservicio tendrá un módulo local dedicado dentro de `app/` para el manejo de restricciones conocidas, con un nombre claro como `errors.py`. Será propio del servicio y no se compartirá entre microservicios. Las rutas y otras operaciones de escritura podrán reutilizar desde allí la función auxiliar, manteniendo separado el manejo de errores de la lógica de los endpoints.

El módulo se mantendrá pequeño y limitado a identificar y traducir restricciones conocidas. Esta decisión no introduce capas adicionales como `repositories`, `services` o `handlers`.

## Ubicación del esquema `ErrorResponse`

`ErrorResponse` es un esquema de la API utilizado para documentar respuestas HTTP en OpenAPI y se ubicará en `schemas.py`, junto a los demás esquemas Pydantic del servicio. `errors.py` permanecerá dedicado al reconocimiento y traducción de restricciones conocidas de PostgreSQL, evitando mezclar allí la representación del contrato HTTP con la interpretación de excepciones de la base de datos. No se creará un archivo adicional exclusivamente para este pequeño esquema.

## Fábrica de routers y dependencia de base de datos

El módulo de rutas recibirá `get_db` y proporcionará una función fábrica que construya y devuelva un `APIRouter`; las rutas de ese router utilizarán el `get_db` recibido. `create_app(settings)` creará `get_db` asociado a su `sessionmaker`, invocará la fábrica de router y registrará el router mediante `app.include_router(...)`.

El módulo de rutas no recibirá ni manipulará directamente la instancia concreta de `FastAPI`. Esta estructura mantiene desacopladas las rutas y la aplicación y facilita el uso de la app factory en las pruebas.


## Configuración Pydantic del entorno de pruebas

La clase `Settings` de `app/` contendrá únicamente la configuración necesaria para la ejecución normal del servicio. Cada servicio tendrá una clase `TestSettings` específica del entorno de pruebas dentro de `tests/`, que cargará host, puerto, base de datos, usuario y contraseña desde `.env.test` y construirá el `DATABASE_URL` de SQLAlchemy mediante `sqlalchemy.engine.URL.create()`. No se añadirán campos exclusivos de pruebas a `Settings`. Así se mantiene separada la configuración de ejecución de la configuración de tests.

## Ubicación de `TestSettings`

`tests/settings.py` será responsable de la configuración específica del entorno de pruebas. Allí se definirá `TestSettings`, que cargará los valores desde `.env.test` y construirá el `DATABASE_URL` mediante `sqlalchemy.engine.URL.create()`. `tests/conftest.py` quedará reservado para las fixtures y la preparación del entorno, sin mezclar la definición de configuración con ellas. `TestSettings` podrá importarse normalmente desde distintos módulos de prueba.

## Ciclo de vida de PostgreSQL de pruebas

PostgreSQL de pruebas se iniciará mediante Docker Compose antes de ejecutar pytest. pytest correrá desde el host y no iniciará ni detendrá contenedores, gestionará procesos externos ni implementará esperas de disponibilidad de Docker o PostgreSQL. El ciclo de vida de la infraestructura queda separado del de pytest. El flujo será: levantar PostgreSQL de pruebas con Docker Compose, ejecutar pytest y detener los contenedores cuando corresponda. Así pytest se mantiene enfocado en ejecutar las pruebas.

## Healthchecks de PostgreSQL de pruebas

Cada PostgreSQL de pruebas tendrá un `healthcheck` basado en `pg_isready` que comprobará que acepta conexiones. El estado `healthy` será la referencia para confirmar que las bases están listas antes de ejecutar pytest. pytest no implementará comprobaciones de disponibilidad ni esperas de PostgreSQL. Docker Compose mantendrá la responsabilidad de infraestructura y pytest la de ejecución de pruebas; el usuario iniciará los servicios de prueba con Compose y esperará a que estén `healthy` antes de lanzar pytest.

## Espera de disponibilidad mediante Docker Compose

El comando recomendado para levantar la infraestructura PostgreSQL de pruebas será `docker compose up -d --wait`. El Compose de pruebas tendrá healthchecks para sus servicios PostgreSQL y `--wait` esperará a que estén `running` o `healthy`. No se implementarán scripts ni bucles manuales con `docker compose ps` para esperar a PostgreSQL. Cuando el comando termine correctamente, se podrá ejecutar pytest desde el host. Así Docker Compose conserva la responsabilidad de disponibilidad de la infraestructura.

## Versión mínima de Docker Compose

El proyecto requiere Docker Compose v2.1.1 o posterior porque el flujo recomendado para las pruebas utiliza `docker compose up -d --wait`, cuya disponibilidad comienza en esa versión. No se fija una versión máxima ni una versión exacta: cualquier versión posterior compatible es válida. Las instrucciones de ejecución de pruebas asumirán que esta versión mínima está disponible. El requisito también queda indicado en los prerrequisitos del README.

## Nombre y ubicación del Compose de pruebas

El Compose de pruebas se ubicará en la raíz del proyecto como `docker-compose.test.yml`, siguiendo la convención de nombres del Compose principal existente, `docker-compose.yml`. El archivo `docker-compose.yml` seguirá destinado a la infraestructura normal/de desarrollo; `docker-compose.test.yml` se reservará exclusivamente para los contenedores PostgreSQL usados por las pruebas. No se cambiará el nombre ni la ubicación del Compose principal.

## Nombre del proyecto Compose de pruebas

`docker-compose.test.yml` incluirá `name: ecommerce-test`, de modo que el nombre del proyecto Compose de pruebas quede fijado en el propio archivo y aísle sus contenedores y demás recursos de la infraestructura del Compose principal. No será necesario añadir `-p ecommerce-test` en cada comando; los comandos seleccionarán explícitamente el archivo con `-f docker-compose.test.yml`. El nombre del proyecto principal no se modificará.

## Persistencia del PostgreSQL de pruebas

Los servicios PostgreSQL de `docker-compose.test.yml` no definirán volúmenes nombrados persistentes. La imagen oficial de PostgreSQL declara un volumen para su directorio de datos, por lo que puede existir un volumen anónimo aunque Compose no defina uno. El comando de cierre `docker compose -f docker-compose.test.yml down --volumes` eliminará también esos volúmenes anónimos y sus datos. El aislamiento entre casos seguirá realizándose con `TRUNCATE ... RESTART IDENTITY CASCADE` antes de cada test. No se conservarán volúmenes para mantener datos entre ejecuciones de pytest; se prioriza una infraestructura reproducible y reconstruible desde cero.

## Cierre de la infraestructura PostgreSQL de pruebas

Al terminar las pruebas se ejecutará `docker compose -f docker-compose.test.yml down --volumes`. Además de detener y eliminar los contenedores y la red del proyecto Compose, `--volumes` eliminará los volúmenes anónimos de PostgreSQL y sus datos, evitando dejar volúmenes abandonados. No se conservarán los contenedores detenidos. El flujo completo será `docker compose -f docker-compose.test.yml up -d --wait` → pytest → `docker compose -f docker-compose.test.yml down --volumes`; cada nueva ejecución partirá de una infraestructura reconstruida desde cero.

## Imagen PostgreSQL de pruebas

Las bases PostgreSQL de pruebas utilizarán exactamente la imagen `postgres:16-alpine` del Compose normal. Se mantiene así la paridad entre desarrollo y pruebas, evitando diferencias de comportamiento y representando el PostgreSQL objetivo del proyecto. No se usará una versión mayor ni una variante distinta exclusivamente para pruebas. Si en el futuro cambia la versión o variante de PostgreSQL del proyecto, la infraestructura de pruebas se actualizará para conservar la paridad.

## Organización de módulos de prueba

Las pruebas se organizarán inicialmente por la forma en que se ejecutan. Las pruebas de API mediante FastAPI `TestClient` se agruparán en módulos como `test_api.py`; las pruebas directas de restricciones PostgreSQL mediante Psycopg 3, en módulos como `test_constraints.py`. `conftest.py` quedará reservado para las fixtures y `settings.py` contendrá `TestSettings`. No se crearán inicialmente módulos separados por endpoint o funcionalidad. Si un módulo crece significativamente, podrá dividirse por funcionalidad cuando exista una necesidad real.

## Comprobaciones automatizadas del contrato OpenAPI

Las pruebas incluirán comprobaciones automatizadas de los elementos del contrato OpenAPI definidos explícitamente: el patrón de importes monetarios, sus ejemplos y representación como cadenas con dos decimales, las representaciones de fechas y horas y otros elementos relevantes para detectar regresiones del contrato público. No se validará exhaustivamente todo el documento OpenAPI; las comprobaciones se limitarán a las partes que se decidió mantener explícitamente. Complementarán las pruebas funcionales de endpoints y no las sustituirán.

## Acceso al esquema OpenAPI desde las pruebas

Las pruebas del esquema OpenAPI obtendrán el documento mediante `app.openapi()` directamente. No usarán `TestClient` ni harán una petición HTTP a `/openapi.json`; por tanto, no iniciarán el lifespan ni dependerán de PostgreSQL o de la infraestructura de pruebas. Su objetivo será inspeccionar el esquema generado por FastAPI y comprobar las partes del contrato que se acordó proteger, como patterns, ejemplos y formatos. Las pruebas HTTP de endpoints seguirán usando `TestClient` por separado.

## Módulo independiente para pruebas OpenAPI

Las comprobaciones directas del esquema OpenAPI estarán en `tests/test_openapi.py`. `test_api.py` quedará reservado para las pruebas HTTP de endpoints mediante `TestClient`; `test_openapi.py` llamará directamente a `app.openapi()`, sin iniciar el lifespan ni requerir PostgreSQL. `test_constraints.py` seguirá reservado para las pruebas directas de restricciones PostgreSQL mediante Psycopg 3. Esta separación organiza los módulos según la forma de ejecución. La estructura inicial será `tests/conftest.py`, `tests/settings.py`, `tests/test_api.py`, `tests/test_openapi.py` y `tests/test_constraints.py`.

## `TestSettings` en las pruebas OpenAPI

`tests/test_openapi.py` utilizará `TestSettings` para construir la configuración necesaria para `create_app(settings)`. No se creará una configuración ficticia o paralela para estas pruebas; `.env.test` será requisito para ejecutar el conjunto completo, incluidas las comprobaciones OpenAPI. La prueba construirá la aplicación con `create_app(TestSettings(...))` sin iniciar su lifespan. Por ello no creará tablas ni establecerá conexiones con PostgreSQL. La configuración seguirá centralizada en `tests/settings.py`.
## Conflictos entre `.env.test` y el entorno del proceso

`TestSettings` detectará conflictos entre las variables de entorno del proceso y los valores definidos en el `.env.test` del servicio. Si ambas fuentes definen una misma variable con valores diferentes, la construcción de `TestSettings` fallará explícitamente; no se permitirá que el entorno del proceso sobrescriba silenciosamente `.env.test`. Así se evita que una configuración externa, por ejemplo una variable definida en PyCharm, dirija accidentalmente las pruebas a otro destino. Si no hay conflicto, `TestSettings` utilizará la configuración de pruebas de `.env.test`. El error identificará el conflicto de configuración sin exponer contraseñas ni otros secretos.

### Comparación de valores tipados

Los valores de las variables de entorno del proceso y de `.env.test` se compararán después de aplicar la conversión y validación de los tipos definidos en `TestSettings`, no mediante una comparación puramente textual. Así, representaciones distintas que produzcan el mismo valor tipado —por ejemplo, `"15433"` y `"015433"` para un campo entero— se considerarán equivalentes. Si los valores convertidos son diferentes, `TestSettings` fallará explícitamente por conflicto. La comparación y el error no expondrán secretos.

### Variables requeridas ausentes en `.env.test`

`.env.test` será la fuente obligatoria de configuración del entorno de pruebas y todas las variables requeridas por `TestSettings` deberán estar definidas allí. Una variable requerida que solo exista en el entorno del proceso no se utilizará como respaldo: si falta en `.env.test`, la construcción de `TestSettings` fallará explícitamente. Las variables del proceso participarán en la comprobación de conflictos únicamente cuando la misma variable también esté definida en `.env.test`. Los mensajes de error no expondrán valores sensibles.

### Detalle de error por variables ausentes

Cuando falten variables requeridas en `.env.test`, el error enumerará todos sus nombres e indicará que deben añadirse a ese archivo. Solo se mostrarán nombres de variables de configuración; nunca valores, contraseñas, tokens ni otros secretos. Si faltan varias variables, se informarán juntas en el mismo error para facilitar la corrección.

### Archivo `.env.test` ausente

Si `.env.test` no existe, se producirá un error específico que indique claramente la ruta esperada y cómo corregirlo: crear o restaurar el archivo en esa ubicación. No se tratará la ausencia del archivo como si simplemente faltaran todas las variables requeridas. Si el archivo existe pero faltan variables, se enumerarán únicamente los nombres ausentes, según la decisión anterior. Ninguno de estos errores mostrará valores de configuración, contraseñas, tokens ni otros secretos.

#### Formato de la ruta esperada

El error por ausencia de `.env.test` mostrará una ruta relativa estable dentro del repositorio que identifique el servicio, por ejemplo `servicios/productos/.env.test`. No incluirá la ruta absoluta del equipo. Se aplicará el mismo formato a Usuarios, Productos y Ventas.

### Valores de `.env.test` con tipo inválido

Si un valor de `.env.test` no puede convertirse al tipo esperado por `TestSettings`, el error identificará el nombre de la variable e indicará el tipo esperado, sin mostrar el valor recibido. No se expondrán valores de configuración, contraseñas, tokens ni otros secretos. Se priorizará este formato seguro frente al mensaje estándar de Pydantic si este pudiera incluir el valor problemático, manteniendo la coherencia con los demás errores de configuración.

#### Acumulación de errores de tipo

Si varios valores de `.env.test` no pueden convertirse al tipo esperado, se informarán todos en un mismo error, en lugar de detenerse en el primero. Para cada variable se indicarán únicamente su nombre y el tipo esperado; nunca se mostrarán los valores recibidos ni contraseñas, tokens u otros secretos. Así se podrán corregir los errores de configuración de una sola vez.

#### Acumulación de conflictos entre fuentes

Si varias variables están definidas tanto en `.env.test` como en el entorno del proceso y sus valores convertidos difieren, se informarán todos los conflictos en un mismo error, sin detenerse en el primero cuando sea posible identificar los demás. Para cada conflicto se indicará únicamente el nombre de la variable; no se mostrarán los valores de ninguna fuente ni contraseñas, tokens u otros secretos. Esto permitirá corregir todos los conflictos de configuración de una sola vez.

#### Acumulación de categorías de problemas

La validación de `TestSettings` intentará detectar en una misma ejecución todos los problemas identificables, sin detenerse al encontrar la primera categoría. Un mismo error podrá enumerar variables requeridas ausentes, variables con tipo inválido y conflictos entre `.env.test` y el entorno del proceso. Se incluirán todos los nombres afectados dentro de cada categoría, sin mostrar valores recibidos ni exponer contraseñas, tokens u otros secretos, para permitir corregir de una vez tantos problemas como sea posible.

#### Variables desconocidas en `.env.test`

`TestSettings` rechazará las variables de `.env.test` que no correspondan a campos definidos en la configuración. El error enumerará todos los nombres desconocidos, sin mostrar sus valores. Esta comprobación permitirá detectar errores tipográficos y configuración sobrante, y se integrará con la acumulación de los demás errores de configuración definida anteriormente.

#### Convención de nombres para conexión PostgreSQL de pruebas

Las variables de conexión PostgreSQL de pruebas utilizarán de forma consistente en los tres servicios los nombres `TEST_DB_HOST`, `TEST_DB_PORT`, `TEST_DB_NAME`, `TEST_DB_USER` y `TEST_DB_PASSWORD`. El prefijo `TEST_` identifica la configuración exclusiva del entorno de pruebas y `DB_` indica que corresponde a la conexión de base de datos. No se utilizará el prefijo `POSTGRES_TEST_`. Se mantiene el rechazo de variables desconocidas en `.env.test`.

#### Host de PostgreSQL de pruebas

En los `.env.test` de los tres servicios, `TEST_DB_HOST` se configurará como `127.0.0.1`. pytest se ejecuta desde el host y las bases PostgreSQL publican sus puertos de prueba mediante `docker-compose.test.yml`; por ello la conexión no utiliza el nombre DNS interno de un contenedor. Se especifica IPv4 para no depender de cómo cada sistema resuelva `localhost`.

#### Nombres de las bases PostgreSQL de pruebas

`TEST_DB_NAME` utilizará nombres específicos del entorno de pruebas: `usuarios_test_db`, `productos_test_db` y `ventas_test_db` para Usuarios, Productos y Ventas, respectivamente. El sufijo `_test_db` permite distinguir estas bases de las normales. La convención se mantendrá en los tres servicios y `docker-compose.test.yml` no reutilizará los nombres de las bases normales.

#### Usuarios PostgreSQL de pruebas

Los usuarios PostgreSQL del entorno de pruebas serán `usuarios_test_app`, `productos_test_app` y `ventas_test_app`, respectivamente. Sus credenciales estarán claramente diferenciadas de las del entorno normal y serán coherentes con los nombres específicos de las bases de prueba. `docker-compose.test.yml` no reutilizará `usuarios_app`, `productos_app` ni `ventas_app`. Los nombres de usuario no contendrán contraseñas ni otros secretos.

#### Contraseñas PostgreSQL de pruebas

Cada servicio tendrá una contraseña PostgreSQL de pruebas independiente; Usuarios, Productos y Ventas no compartirán contraseña. Los valores concretos residirán únicamente en los `.env.test` locales, excluidos de Git. No aparecerán en documentación, mensajes de error, logs ni código fuente. Así se mantienen diferenciadas las credenciales de prueba en coherencia con los usuarios PostgreSQL específicos de cada servicio.

#### Marcador de contraseña en `.env.test.example`

Cada `.env.test.example` incluirá el marcador visible `CHANGE_ME` para la contraseña PostgreSQL de pruebas, indicando que debe reemplazarse antes de ejecutar los tests. El marcador no es una contraseña funcional ni debe usarse como valor definitivo. Las contraseñas reales se establecerán únicamente en los `.env.test` locales, que permanecerán fuera de Git. La documentación y los ejemplos no contendrán contraseñas reales.

#### Rechazo del marcador `CHANGE_ME`

Durante la validación de configuración, antes de intentar conectarse a PostgreSQL, `TestSettings` rechazará `TEST_DB_PASSWORD` cuando su valor sea exactamente `CHANGE_ME`. El error identificará únicamente `TEST_DB_PASSWORD` e indicará que el marcador debe reemplazarse antes de ejecutar las pruebas, sin mostrar la contraseña. Esta comprobación se aplicará a cada servicio y a su `.env.test` correspondiente.

#### Contraseña de pruebas vacía o compuesta por espacios

`TEST_DB_PASSWORD` no podrá ser una cadena vacía ni estar compuesta únicamente por espacios. `TestSettings` comprobará esta condición antes de intentar la conexión con PostgreSQL y, si se incumple, indicará que `TEST_DB_PASSWORD` no puede estar vacía ni contener solo espacios, sin mostrar su valor. La validación no aplicará `strip()` ni modificará la contraseña; solo comprobará si el valor está vacío o contiene únicamente espacios. Se aplicará de forma consistente a los tres servicios.

#### Usuario de pruebas vacío o compuesto por espacios

`TEST_DB_USER` no podrá ser una cadena vacía ni estar compuesto únicamente por espacios. `TestSettings` comprobará esta condición antes de intentar la conexión con PostgreSQL y el error identificará `TEST_DB_USER`, indicará que no puede estar vacío ni contener solo espacios y no mostrará el valor recibido. La validación no aplicará `strip()` ni modificará el valor; solo comprobará si está vacío o contiene únicamente espacios. Se aplicará de forma consistente a los tres servicios.

#### Nombre de base de pruebas vacío o compuesto por espacios

`TEST_DB_NAME` no podrá ser una cadena vacía ni estar compuesto únicamente por espacios. `TestSettings` comprobará esta condición antes de intentar la conexión con PostgreSQL y el error identificará `TEST_DB_NAME`, indicará que el nombre de la base no puede estar vacío ni contener solo espacios y no mostrará el valor recibido. La validación no aplicará `strip()` ni modificará el valor; solo comprobará si está vacío o contiene únicamente espacios. Se aplicará de forma consistente a los tres servicios.

#### Host de pruebas vacío o compuesto por espacios

`TEST_DB_HOST` no podrá ser una cadena vacía ni estar compuesto únicamente por espacios. `TestSettings` comprobará esta condición antes de intentar la conexión con PostgreSQL y el error identificará `TEST_DB_HOST`, indicará que el host no puede estar vacío ni contener solo espacios y no mostrará el valor recibido. La validación no aplicará `strip()` ni modificará el valor; solo comprobará si está vacío o contiene únicamente espacios. Esta regla se aplicará a los tres servicios. No define ni valida un formato específico de IP o nombre DNS, cuestión separada para una decisión posterior.

#### Validación del formato de `TEST_DB_HOST`

`TEST_DB_HOST` se rechazará únicamente si está vacío o compuesto solo por espacios; `TestSettings` no exigirá el valor exacto `127.0.0.1`. Los `.env.test` iniciales usarán `127.0.0.1`, pero la configuración no quedará acoplada a ese host. `TestSettings` no validará conectividad ni resolverá el nombre: esos errores aparecerán al intentar la conexión con PostgreSQL. Así se podrá reutilizar en CI u otros entornos externos sin modificar la configuración.

#### Rango de `TEST_DB_PORT`

`TEST_DB_PORT` deberá ser un entero entre `1` y `65535`, inclusive. `TestSettings` rechazará durante la validación los valores inferiores a `1` o superiores a `65535`; el error identificará la variable e indicará el rango permitido, sin mostrar el valor recibido. Esta comprobación no determina si el puerto está abierto ni si PostgreSQL escucha en él: la conectividad se comprobará al intentar la conexión. Se aplicará a los tres servicios.

#### Sintaxis de `TEST_DB_PORT`

El valor escrito en `.env.test` para `TEST_DB_PORT` deberá contener únicamente dígitos ASCII `[0-9]`. No se admitirán signos, decimales, notación científica ni otros dígitos Unicode. La sintaxis se validará antes de convertir el valor a entero; después se aplicará el rango inclusivo `1..65535`. Los errores identificarán `TEST_DB_PORT` sin mostrar el valor recibido. La regla será consistente para los tres servicios.

#### `TEST_DB_PORT` inválido en el entorno del proceso

Si `TEST_DB_PORT` en `.env.test` es válido, pero la variable homónima del proceso no cumple la sintaxis `[0-9]+` o el rango `1..65535`, se registrará como valor inválido de `TEST_DB_PORT`, no como conflicto. Primero se validará la sintaxis y luego se convertirá a entero y se comprobará el rango. No se comparará un valor inválido con el valor de `.env.test`. El error nombrará `TEST_DB_PORT` sin mostrar el valor recibido. Cualquier otra ausencia, valor inválido o conflicto identificable se acumulará según las reglas previas.

#### Fuente de los valores inválidos

Para cualquier variable inválida de `TestSettings`, el error indicará el nombre de la variable, la fuente donde se encontró (`.env.test` o el entorno del proceso) y el tipo, formato o rango esperado. Nunca mostrará el valor recibido. Si la variable es inválida en ambas fuentes, se indicarán ambas. Esta categoría se mantendrá separada de los conflictos: solo habrá conflicto cuando ambos valores sean válidos y diferentes. La regla se aplicará a todas las variables de `TestSettings`.

#### Capitalización exacta de nombres de variables

Los nombres reconocidos deberán coincidir exactamente con los campos definidos en `TestSettings` y se escribirán en mayúsculas: `TEST_DB_HOST`, `TEST_DB_PORT`, `TEST_DB_NAME`, `TEST_DB_USER` y `TEST_DB_PASSWORD`. Variantes como `test_db_port` o `Test_Db_Port` se considerarán desconocidas. No se normalizarán los nombres antes de comprobarlos. Los nombres desconocidos se acumularán y enumerarán sin mostrar valores. Esta regla se aplicará tanto a `.env.test` como a las variables del entorno del proceso.

#### Detección de nombres sospechosos en el entorno del proceso

El espacio de nombres reservado es exactamente `TEST_DB_`. En el entorno del proceso también se considerarán sospechosos y se listarán como desconocidos los nombres con variantes de capitalización de ese prefijo, como `test_db_`, `Test_DB_` o `Test_Db_`. Esas variantes nunca se normalizarán ni se aceptarán como configuración: solo serán válidos los nombres que coincidan exactamente con los acordados para `TestSettings`. Las demás variables del sistema o del entorno de desarrollo, ajenas al espacio de nombres `TEST_DB_`, se ignorarán. Los nombres desconocidos se listarán sin sus valores. La detección del nombre precederá y se mantendrá separada de la validación de su valor.

#### Claves duplicadas en `.env.test`

Si un mismo nombre de variable aparece más de una vez en `.env.test`, la carga de configuración fallará y enumerará todos los nombres duplicados, sin mostrar ninguno de sus valores. No se aceptará la última asignación ni se sobrescribirá silenciosamente una anterior. La duplicación será un error independientemente de que los valores coincidan. Se acumulará con los demás problemas de configuración cuando sea posible y la regla se aplicará a los tres servicios.

#### Duplicados por diferencia de capitalización en `.env.test`

Los nombres de `.env.test` se compararán respetando exactamente su capitalización. Si aparecen `TEST_DB_PORT` y `test_db_port`, no se normalizarán ni se tratarán como el mismo nombre válido: `TEST_DB_PORT` se procesará normalmente y `test_db_port` se clasificará como desconocido. Además, se informará el duplicado por diferencia de capitalización. El error podrá incluir ambas condiciones y nunca mostrará los valores. La variante incorrecta no se aceptará ni utilizará como configuración.

#### Variantes de capitalización del entorno del proceso en Windows

La detección exacta de nombres, claves duplicadas y variantes de capitalización en `.env.test` funcionará independientemente de la plataforma. Para el entorno del proceso se acepta la limitación de `os.environ` en Windows: Python puede exponer los nombres de variables en mayúsculas, por lo que no se garantiza detectar cómo se escribió originalmente su capitalización. No se añadirá una implementación específica de Windows para recuperar esa capitalización.

En las plataformas que preserven la capitalización, se detectarán las variantes sospechosas del prefijo `TEST_DB_`, incluidas las variantes de mayúsculas y minúsculas, sin normalizarlas ni aceptarlas como configuración. Por tanto, la detección de variantes de capitalización en el entorno del proceso depende de la plataforma. Esta limitación no cambia las validaciones de valores, la precedencia acordada entre fuentes ni la prohibición de mostrar secretos en los errores.

#### Pruebas aisladas de `TestSettings`

Cada servicio tendrá `tests/test_settings.py` para probar la carga y validación de `TestSettings` sin iniciar PostgreSQL ni abrir conexiones. Las pruebas cubrirán el archivo `.env.test` ausente; variables requeridas ausentes y desconocidas; claves duplicadas, incluidas variantes de capitalización; valores inválidos y su fuente; conflictos entre `.env.test` y el entorno del proceso; sintaxis ASCII y rango de `TEST_DB_PORT`; contraseñas vacías, compuestas solo por espacios o iguales a `CHANGE_ME`; acumulación de categorías de errores; y ausencia de valores sensibles en los mensajes. También comprobarán casos válidos, incluidos valores equivalentes después de convertirlos a los tipos configurados.

Cada caso controlará explícitamente el archivo y el entorno utilizados, sin depender de variables accidentales del equipo. Las comprobaciones de capitalización original del entorno del proceso respetarán la limitación de Windows documentada anteriormente. La misma cobertura se aplicará a Usuarios, Productos y Ventas; solo se reutilizará código de pruebas si se mantiene sencilla la estructura acordada.

##### Archivos temporales mediante `_env_file`

Cada prueba podrá proporcionar a `TestSettings` su propio archivo mediante la opción `_env_file` de Pydantic. Los archivos temporales permitirán comprobar configuraciones válidas e inválidas, ausencia de archivo, variables desconocidas y conflictos sin modificar el `.env.test` real. Cada caso será independiente y no modificará configuración compartida. Cuando no se proporcione una ruta alternativa, `TestSettings` conservará el comportamiento normal de cargar el `.env.test` del servicio. Estas pruebas no dependerán de PostgreSQL ni expondrán contraseñas u otros valores sensibles.

##### Aislamiento del entorno con `monkeypatch`

Las pruebas de `TestSettings` establecerán o eliminarán explícitamente mediante `monkeypatch` las variables de entorno relevantes en cada caso. Así comprobarán variables ausentes, valores válidos e inválidos y conflictos con `.env.test` sin depender de la configuración del ordenador. Se aprovechará la restauración automática de pytest para impedir que un caso contamine los siguientes. Las pruebas no modificarán permanentemente el entorno del proceso ni expondrán secretos.

##### Fixture común de limpieza del entorno de pruebas

`tests/conftest.py` proporcionará una fixture común que usará `monkeypatch` para eliminar las variables del espacio `TEST_DB_` y sus variantes de nombre detectables antes de cada prueba de configuración. Cada caso añadirá explícitamente las variables necesarias para su escenario. Esta preparación evita repetir la limpieza y reduce la contaminación entre casos. La detección respetará la limitación documentada de Windows para conservar la capitalización original; pytest restaurará el entorno mediante `monkeypatch` al finalizar cada prueba.

###### Solicitud explícita de la fixture

La fixture común de limpieza de `tests/conftest.py` se solicitará como argumento únicamente en las pruebas de `test_settings.py` que necesiten limpiar el espacio `TEST_DB_`. No se activará automáticamente para todo el módulo. La dependencia explícita permite identificar qué preparación requiere cada caso y facilita comprender y mantener las pruebas.

###### Excepción de configuración `TestSettingsError`

`TestSettingsError` será una excepción local que heredará de `ValueError`. Se utilizará cuando la carga o validación de la configuración de pruebas detecte uno o varios problemas acumulados, distinguiéndolos de otros `ValueError` producidos durante las pruebas. Su mensaje podrá enumerar los problemas detectados, pero nunca incluirá valores sensibles ni contraseñas.

###### Ubicación de `TestSettingsError`

`TestSettingsError` se definirá en `tests/settings.py`, junto a `TestSettings`, porque ambos pertenecen al mismo ámbito funcional de configuración de pruebas. No se creará `tests/errors.py` únicamente para esta excepción. Los errores acumulados identificarán los problemas detectados sin revelar valores sensibles.

###### Orden determinista de los errores acumulados

Los problemas de configuración acumulados se presentarán en un orden fijo, independiente del orden de ejecución de las validaciones: (1) archivo `.env.test` ausente; (2) archivo `.env.test` con codificación inválida; (3) errores reconocidos de acceso o lectura del archivo; (4) variables obligatorias ausentes; (5) valores con tipos o formatos inválidos; (6) conflictos entre `.env.test` y las variables del entorno del proceso; (7) claves duplicadas; (8) variables desconocidas. Dentro de cada categoría, los nombres se ordenarán alfabéticamente. Las pruebas de `TestSettings` comprobarán el orden para garantizar mensajes reproducibles. Se mantiene la prohibición de mostrar valores sensibles o contraseñas.

###### Orden definitivo de categorías de error

Este orden sustituye a los órdenes anteriores de categorías. Las claves duplicadas y las variables desconocidas se informarán por separado. El orden determinista será: (1) `missing_env_file`; (2) `invalid_env_file`; (3) `unreadable_env_file`; (4) `missing_required_variables`; (5) `invalid_values`; (6) `conflicting_sources`; (7) `duplicate_keys`; (8) `unknown_variables`. Los nombres dentro de cada categoría se ordenarán alfabéticamente. Las pruebas comprobarán que duplicados y nombres desconocidos se identifican por separado y que el orden es determinista. Los mensajes no incluirán valores sensibles ni contraseñas.

###### Formato multilínea del error acumulado

El mensaje de `TestSettingsError` tendrá un encabezado general que identifique un error de configuración de pruebas y mostrará cada categoría detectada en una sección independiente, con los nombres afectados debajo y ordenados alfabéticamente. Las categorías respetarán el orden determinista acordado; las categorías sin errores se omitirán. El mensaje no incluirá valores recibidos, contraseñas ni otros datos sensibles. El formato será estable para facilitar su lectura y las pruebas automatizadas.

###### Aserciones estructurales de los errores

Las pruebas comprobarán que el mensaje acumulado contiene las categorías correspondientes y las presenta en el orden determinista acordado; que los nombres aparecen alfabéticamente dentro de cada categoría; que se acumulan correctamente problemas de varias categorías; que se omiten categorías vacías; que el mensaje tiene estructura multilínea; y que no contiene contraseñas, valores recibidos ni otros datos sensibles. Las aserciones no dependerán de la redacción literal de cada frase, salvo cuando sea necesario comprobar un identificador o un elemento estructural.

###### Identificadores y títulos de categorías

Cada categoría de error tendrá un identificador interno estable —por ejemplo, `valores_invalidos`— usado por la lógica y las pruebas, sin depender de la redacción del título. El mensaje acumulado mostrará títulos claros en español. Las pruebas comprobarán identificadores, orden, contenido esencial y ausencia de secretos; cambiar la redacción de un título no exigirá modificar las pruebas. Se utilizará una estructura local sencilla, sin introducir un sistema complejo de categorías.

###### Constantes para identificadores de categorías

Cada categoría tendrá una constante de cadena local en `tests/settings.py` con su identificador estable. La lógica y las pruebas utilizarán esas constantes en lugar de repetir cadenas literales. Los títulos legibles en español se mantendrán separados de los identificadores. No se introducirá un `Enum` mientras el conjunto fijo de categorías pueda representarse sencillamente mediante constantes.

###### Idioma y convención de identificadores

Las constantes locales de `tests/settings.py` utilizarán identificadores estables en inglés con la convención `snake_case`, para la lógica y las pruebas. Los títulos legibles y los mensajes de error permanecerán en español. Los identificadores internos no sustituirán a los títulos en el texto visible.

###### Propiedad estructurada de categorías

`TestSettingsError` expondrá una propiedad de solo lectura, por ejemplo `categories`, con los identificadores estables en inglés de las categorías detectadas. La colección será inmutable para quien consuma la excepción —por ejemplo, una tupla— y conservará el orden determinista acordado. Las pruebas comprobarán los identificadores mediante esta propiedad y verificarán por separado el mensaje visible, de modo que los cambios de títulos en español no obliguen a modificar las aserciones de categorías. La propiedad no contendrá valores de configuración ni información sensible.

###### Identificadores definitivos de categorías

Los identificadores estables de `TestSettingsError` y de las pruebas serán `missing_env_file`, `invalid_env_file`, `unreadable_env_file`, `missing_required_variables`, `invalid_values`, `conflicting_sources`, `duplicate_keys` y `unknown_variables`. Estarán en inglés y utilizarán `snake_case`; los títulos y mensajes visibles seguirán en español. Las categorías conservarán el orden determinista ya acordado.

###### Nombres afectados por categoría en `TestSettingsError`

`TestSettingsError` expondrá `categories` y una propiedad estructurada e inmutable con los nombres afectados por categoría. La estructura usará los identificadores estables acordados, respetará el orden determinista de categorías y ordenará alfabéticamente los nombres dentro de cada categoría. Tanto los contenedores exteriores como los interiores serán inmutables para quien consuma la excepción. El mensaje legible en español se generará a partir de esos mismos datos estructurados. Las pruebas comprobarán directamente categorías y nombres y verificarán el mensaje por separado. La estructura no contendrá valores de configuración, contraseñas ni otros datos sensibles.

###### Representación inmutable de datos por categoría

La propiedad de datos por categoría de `TestSettingsError` utilizará `MappingProxyType`, con identificadores estables en inglés como claves y tuplas inmutables de nombres de variables, ordenadas alfabéticamente, como valores. Se conservará el orden determinista de categorías. La propiedad no permitirá modificar el mapa ni sus valores; el diccionario subyacente no se expondrá y no se modificará después de construirla. Las pruebas comprobarán directamente identificadores, orden y nombres, sin analizar el mensaje. El mensaje legible en español se generará a partir de los mismos datos, sin mostrar valores de configuración ni secretos.

###### Solo categorías con problemas en las propiedades

`variables_por_categoria` contendrá exclusivamente categorías asociadas a nombres de variables afectados, y cada categoría contendrá al menos un nombre válido. `invalid_env_file` se representará en una propiedad inmutable separada porque describe un problema del archivo. `categories` se derivará de la unión de las categorías presentes en ambas estructuras y respetará el orden determinista; no se almacenará una copia independiente. Las categorías sin problemas no aparecerán. Se mantienen `MappingProxyType`, las tuplas inmutables y el orden alfabético de los nombres. Las pruebas comprobarán esta separación y que el mapa de variables no contenga categorías vacías.

###### Fuente única de las categorías detectadas

`variables_por_categoria` será la fuente de las categorías asociadas a variables y la propiedad separada de errores del archivo será la fuente de categorías asociadas al archivo. `categories` se derivará de la unión ordenada de ambas fuentes; no se almacenará una copia independiente. Esta regla sustituye la decisión anterior que derivaba `categories` únicamente de las claves de `variables_por_categoria`.

###### Copia defensiva al construir `TestSettingsError`

`TestSettingsError` no conservará referencias mutables al mapa ni a las colecciones recibidas del llamador: realizará una copia defensiva y normalizará la estructura al construirse, ordenando las categorías según el orden determinista y los nombres alfabéticamente. Expondrá los nombres como tuplas y el mapa mediante `MappingProxyType`. `categories` se derivará de las claves del mapa construido, sin almacenar una segunda copia. Las pruebas comprobarán que mutar los datos originales después de construir la excepción no altera sus propiedades y que tampoco es posible modificar las estructuras expuestas ni sus valores.

###### Validación de identificadores recibidos por `TestSettingsError`

`TestSettingsError` solo aceptará los identificadores `missing_env_file`, `invalid_env_file`, `unreadable_env_file`, `missing_required_variables`, `invalid_values`, `conflicting_sources`, `duplicate_keys` y `unknown_variables`. Validará los identificadores recibidos durante su construcción; cualquiera desconocido producirá inmediatamente un error de programación y no se incorporará al mapa ni se ubicará al final del orden. Las categorías válidas conservarán el orden determinista acordado. Las pruebas comprobarán el rechazo de identificadores desconocidos y el funcionamiento de las ocho categorías válidas.

###### Categorías sin nombres afectados

Toda categoría incluida en `variables_por_categoria` deberá contener al menos un nombre de variable. `TestSettingsError` rechazará durante su construcción una categoría válida asociada a una colección vacía. La copia defensiva no omitirá ni corregirá silenciosamente categorías vacías. Las categorías desconocidas seguirán rechazándose inmediatamente. Las pruebas comprobarán el error por categoría vacía y que las categorías con nombres válidos conservan el orden determinista y la inmutabilidad.

###### Validación de nombres de variables recibidos

Durante su construcción, `TestSettingsError` exigirá que cada nombre de variable sea una cadena de texto no vacía ni compuesta únicamente por espacios en blanco. Rechazará valores que no sean texto, sin convertirlos automáticamente, y no corregirá ni normalizará silenciosamente los nombres. Se mantienen las reglas de identificadores de categoría conocidos, categorías no vacías, copia defensiva, orden determinista e inmutabilidad. Las pruebas comprobarán el rechazo de nombres vacíos, cadenas de espacios y valores no textuales, así como la aceptación de nombres válidos.

###### Espacios exteriores en nombres de variables de la excepción

Los nombres recibidos por `TestSettingsError` deberán ser cadenas de texto no vacías y sin espacios en blanco al principio ni al final. Se rechazarán las cadenas vacías, las compuestas únicamente por espacios y las que tengan espacios exteriores; no se recortarán ni normalizarán silenciosamente. Se mantienen las validaciones de tipo, categorías conocidas y no vacías, copia defensiva, orden determinista e inmutabilidad. Las pruebas cubrirán nombres correctamente formados y el rechazo de nombres con espacios exteriores.

###### Espacios internos en nombres de variables de la excepción

Los nombres recibidos por `TestSettingsError` deberán ser cadenas de texto no vacías y no podrán contener espacios en blanco al principio, al final ni en el interior. Un nombre que incumpla esta regla se rechazará durante la construcción de la excepción como error de programación; no se recortará, modificará ni convertirá automáticamente. Se mantienen las decisiones sobre categorías conocidas y no vacías, copia defensiva, orden determinista e inmutabilidad. Las pruebas comprobarán que `TEST_DB_PORT` se acepta y que `TEST DB PORT` y `TEST_DB_ PORT` se rechazan.

###### Nombres únicos en `duplicate_keys`

La categoría `duplicate_keys` identificará las claves duplicadas, no el número de apariciones adicionales: cada nombre aparecerá una sola vez, aunque se repita tres o más veces, y los nombres se ordenarán alfabéticamente. Se mantienen las validaciones acordadas para nombres de variables. Las pruebas comprobarán la unicidad con tres o más apariciones y el orden alfabético de varias claves duplicadas. No se expondrán valores de configuración ni secretos.

###### Duplicados con distinta capitalización

Cuando varias grafías de una clave difieran por capitalización, `duplicate_keys` incluirá todos los nombres distintos involucrados, cada uno una sola vez y en orden alfabético. Una variante no canónica podrá aparecer también en `unknown_variables`, pues ambas categorías representan problemas diferentes. Las pruebas comprobarán que `TEST_DB_PORT` y `test_db_port` aparecen en `duplicate_keys` y que la variante no canónica aparece además en `unknown_variables`. Se mantienen las decisiones sobre el conjunto y orden de categorías, copia defensiva e inmutabilidad. No se expondrán valores ni secretos.

###### Inspección y carga de `.env.test` con `python-dotenv`

`python-dotenv` se utilizará tanto para inspeccionar las asignaciones de `.env.test` y detectar claves duplicadas como para cargar sus valores, manteniendo ambas operaciones alineadas con la sintaxis dotenv aceptada. Las claves repetidas se detectarán antes de que la carga las reduzca a un único valor, conservando los nombres originales para reconocer duplicados por capitalización. Se mantienen las reglas de nombres canónicos en mayúsculas, variables desconocidas y acumulación de errores. No se implementará un parser dotenv propio. Las pruebas cubrirán duplicados con igual y distinta capitalización y la conservación de los nombres involucrados. Los errores nunca incluirán valores de configuración ni secretos.

###### Interpolación desactivada en `.env.test`

Los valores de `.env.test` se cargarán sin interpolación de variables. Expresiones como `${LOCAL_DB_PASSWORD}` permanecerán literales: no se resolverán desde el entorno del proceso ni desde otras variables. `.env.test` seguirá siendo la fuente obligatoria; se mantienen la precedencia, la comparación tipada y la detección de conflictos acordadas. Se utilizará la opción de `python-dotenv` para desactivar la interpolación tanto durante la inspección de asignaciones como durante la carga. Las pruebas comprobarán que `${...}` no se resuelve ni permite aportar valores indirectamente desde el entorno. Los errores no expondrán valores de configuración ni secretos.

###### Codificación UTF-8 de archivos de configuración de pruebas

`.env.test` y los archivos temporales de las pruebas se leerán con `utf-8-sig`, compatible con UTF-8 con o sin BOM y que elimina únicamente el BOM inicial cuando exista, evitando que altere la primera clave. No se aplicarán otras transformaciones de codificación ni se modificarán los valores de configuración. Se mantienen las reglas de detección de duplicados, ausencia de interpolación, precedencia, validación y protección de secretos. Las pruebas verificarán el reconocimiento correcto de la primera clave tanto con BOM como sin él.

###### Categoría `invalid_env_file` para codificación UTF-8 inválida

Se añade el identificador estable `invalid_env_file` para errores de lectura causados por bytes que no se puedan decodificar como UTF-8 en `.env.test`. Esta condición no se asociará artificialmente a `invalid_values`, porque no corresponde a una variable concreta. El identificador se incorpora al conjunto de categorías válidas en segundo lugar, inmediatamente después de `missing_env_file`. El título visible en español identificará el archivo de configuración inválido y se actualizará la documentación del formato de errores. Las pruebas comprobarán que bytes UTF-8 inválidos producen esta categoría sin revelar el contenido del archivo ni secretos. Se mantienen la copia defensiva, validación, inmutabilidad y orden determinista.

###### Propiedad separada para errores del archivo

`variables_por_categoria` seguirá conteniendo exclusivamente categorías asociadas a nombres de variables afectados, y cada una deberá contener al menos un nombre válido. `invalid_env_file` se representará mediante una propiedad inmutable separada, pues describe un problema del archivo y no de una variable. `categories` se derivará de la unión de categorías presentes en ambas estructuras, respetando el orden determinista, sin almacenar copias independientes. Esta decisión sustituye las reglas anteriores que exigían derivar `categories` solo de las claves de `variables_por_categoria`. Se mantienen la copia defensiva, inmutabilidad, validación de identificadores conocidos y rechazo de categorías sin contenido. Las pruebas verificarán que `invalid_env_file` puede aparecer sin nombres de variables y que las categorías del mapa de variables nunca están vacías.
###### Categorías de error incluidas en la propiedad del archivo

La propiedad inmutable separada representará los problemas que afectan al archivo `.env.test`: `missing_env_file` indica que no existe en la ruta esperada e `invalid_env_file` que su contenido no puede decodificarse como UTF-8. `variables_por_categoria` seguirá representando exclusivamente errores asociados a nombres de variables y no contendrá categorías vacías. `categories` se derivará de la unión de las categorías presentes en ambas estructuras, respetando el orden determinista. Se mantienen la inmutabilidad, la validación de identificadores conocidos y la ausencia de copias independientes de `categories`.
###### Mapa estructurado de errores del archivo

La propiedad de errores del archivo será un mapa inmutable que asociará cada identificador con una estructura inmutable que contenga la ruta relativa esperada de `.env.test` y, cuando corresponda, el nombre de la clase de excepción. Incluirá `missing_env_file`, `invalid_env_file` e `unreadable_env_file`. Las rutas serán relativas y estables, por ejemplo `servicios/productos/.env.test`, sin depender de rutas absolutas de la máquina. El mensaje se construirá a partir de los datos estructurados, sin consultar información externa ni almacenar una copia independiente del mensaje. Se validarán los identificadores admitidos y se mantendrá el orden determinista de categorías. Se conservan la inmutabilidad, la copia defensiva y la separación entre errores del archivo y errores asociados a variables.
###### Inmutabilidad del mapa de errores del archivo

La propiedad de errores del archivo será un mapa de solo lectura con identificadores como claves y estructuras inmutables con la ruta relativa y, cuando corresponda, la clase de excepción como valores. Se utilizará `MappingProxyType`, en coherencia con `variables_por_categoria`, después de realizar una copia defensiva del diccionario para evitar que cambios externos alteren los datos. Se mantienen la validación de identificadores, las rutas estables y el orden determinista. `categories` seguirá derivándose de las categorías presentes en ambas estructuras, sin almacenar una copia independiente.
###### Exclusión mutua de errores de archivo

`missing_env_file`, `invalid_env_file` y `unreadable_env_file` representan estados incompatibles del mismo archivo. El constructor de `TestSettingsError` rechazará cualquier combinación de dos o más de estos identificadores en el mapa de errores del archivo, garantizando la coherencia independientemente de quién construya la excepción. Cada identificador seguirá siendo válido por separado. Se mantienen la inmutabilidad, copia defensiva, validación de identificadores conocidos y orden determinista. Las pruebas cubrirán los tres errores por separado y el rechazo de cualquier combinación incompatible entre ellos.
###### Validación de rutas de errores del archivo

La ruta incluida en cada valor del mapa deberá ser texto no vacío y relativa, nunca absoluta, y no podrá contener componentes `..`. El separador será siempre `/`, independientemente del sistema operativo. Esta validación comprobará el formato, pero no la existencia del archivo. Se mantienen la copia defensiva, la inmutabilidad, la validación de identificadores conocidos y el rechazo conjunto de combinaciones incompatibles entre `missing_env_file`, `invalid_env_file` y `unreadable_env_file`. Las pruebas cubrirán rutas válidas y el rechazo de rutas absolutas, vacías o con componentes `..`.
###### Rutas genéricas seguras en `TestSettingsError`

`TestSettingsError` aceptará cualquier ruta relativa que cumpla las reglas de seguridad acordadas; no la restringirá a los nombres de Usuarios, Productos o Ventas. `TestSettings` determinará la ruta esperada de `.env.test` para cada servicio. La excepción validará la estructura segura de la ruta, pero no comprobará que corresponda a un servicio concreto ni que el archivo exista. Así se mantiene la separación de responsabilidades y se evita acoplar la excepción al árbol del proyecto. Las pruebas incluirán rutas de los tres servicios, otras rutas relativas seguras y los casos inválidos ya definidos.
###### Rutas canónicas sin componentes redundantes

Las rutas deberán ser relativas, no vacías y usar `/` como separador. Se rechazarán los componentes `..`, los componentes `.` independientes y los segmentos vacíos causados por separadores repetidos, como `servicios//productos/.env.test`. Las rutas no se normalizarán automáticamente: deberán llegar ya en formato canónico. Se mantiene la aceptación de cualquier ruta relativa canónica y segura, sin restringirla a los tres microservicios. Las pruebas cubrirán rutas canónicas válidas y el rechazo de componentes `.` y segmentos vacíos.
###### Rechazo de barras invertidas en rutas

`/` será el único separador admitido en las rutas, independientemente del sistema operativo. Cualquier ruta que contenga `\` se rechazará literalmente, sin intentar interpretarla ni normalizarla. Se mantienen las reglas de ruta no vacía, relativa y canónica, sin componentes `.` o `..`, segmentos vacíos ni separadores repetidos. Se aceptará cualquier ruta relativa canónica y segura, sin acoplar la excepción a los nombres de los microservicios. Las pruebas cubrirán rutas válidas con `/` y el rechazo de `\`, incluidas las que intenten representar separadores de directorio mediante barras invertidas.
###### Rechazo multiplataforma de prefijos de unidad

`TestSettingsError` rechazará rutas que comiencen con un prefijo de unidad de Windows, como `C:/` o `D:/`, independientemente del sistema operativo. Una ruta no será válida solo porque parezca relativa en la plataforma actual. La validación será determinista y mantendrá las reglas de ruta no vacía, relativa y canónica, con `/` como único separador y sin componentes `.` o `..` ni segmentos vacíos. Las pruebas comprobarán el rechazo de prefijos de unidad y la aceptación de rutas relativas válidas.
###### Rechazo de cualquier prefijo de unidad

Se rechazará cualquier ruta que comience con una letra ASCII seguida de `:`, tanto `C:/temp/.env.test` como `C:temp/.env.test`. La regla se aplicará en cualquier sistema operativo, sin depender de la interpretación local ni intentar normalizar o reinterpretar la ruta. Se mantienen las reglas de rutas no vacías, relativas y canónicas, con `/` como único separador, sin barras invertidas, componentes `.` o `..`, segmentos vacíos ni separadores repetidos. Las pruebas cubrirán ambas formas de prefijo de unidad y rutas relativas válidas.
###### Categoría `unreadable_env_file`

`unreadable_env_file` representará errores reconocidos de acceso o de entrada/salida que impidan leer `.env.test`. `missing_env_file` se reserva para un archivo inexistente e `invalid_env_file` para contenido que no pueda decodificarse como UTF-8. Las tres categorías pertenecerán a la propiedad inmutable de errores del archivo y asociarán cada identificador con una estructura inmutable que incluya su ruta relativa; `unreadable_env_file` incluirá además la clase de excepción. El orden será `missing_env_file`, `invalid_env_file`, `unreadable_env_file`, seguido de las categorías asociadas a variables según el orden ya establecido. Solo se utilizará para errores de lectura reconocidos; no ocultará excepciones inesperadas. Se mantienen la validación de rutas, inmutabilidad, copia defensiva y rechazo de combinaciones incompatibles. Las pruebas cubrirán los tres errores y comprobarán que los mensajes no revelan rutas absolutas ni detalles sensibles del sistema.
###### Clasificación de excepciones durante la lectura del archivo

Durante la lectura de `.env.test`, `FileNotFoundError` se clasificará como `missing_env_file`, `UnicodeDecodeError` como `invalid_env_file` y cualquier otro `OSError` como `unreadable_env_file`. La captura se limitará a la operación de lectura, sin envolver indiscriminadamente toda la inicialización de `TestSettings`. Las excepciones inesperadas que no correspondan a esos casos no se transformarán en errores de archivo ilegible. Las pruebas cubrirán los casos específicos y otro `OSError`, verificando su categoría correspondiente.
###### Pruebas reproducibles de errores de lectura

Las pruebas simularán con `monkeypatch` las excepciones de la operación de lectura, sin depender de permisos reales ni de comportamientos específicos del sistema operativo. Comprobarán que `FileNotFoundError` produce `missing_env_file`, `UnicodeDecodeError` produce `invalid_env_file`, y `PermissionError`, `IsADirectoryError` y otro `OSError` producen `unreadable_env_file`. También verificarán que excepciones ajenas a los casos previstos se propaguen sin convertirse en `unreadable_env_file`. Los casos serán reproducibles en Windows y Linux.
###### Diagnóstico seguro de `unreadable_env_file`

El mensaje de `unreadable_env_file` incluirá la categoría, la ruta relativa del archivo y el nombre de la clase de excepción, por ejemplo `PermissionError`, `IsADirectoryError` u `OSError`. No incluirá `str(exc)`, el mensaje original ni rutas absolutas. El nombre de clase formará parte de los datos estructurados del error para generar el mensaje, manteniendo el formato y el orden determinista acordados. Se conservan la clasificación de excepciones y la validación de rutas. Las pruebas comprobarán que aparezca el nombre de clase y que no se filtren el mensaje original ni rutas absolutas.
###### Estructura inmutable por error de archivo

Cada valor del mapa de errores del archivo será una estructura inmutable con la ruta relativa y, opcionalmente, el nombre de la clase de excepción. `missing_env_file` e `invalid_env_file` incluirán solo la ruta; `unreadable_env_file` incluirá además el nombre de clase. No se almacenarán objetos de excepción, mensajes originales ni rutas absolutas. El mensaje se generará exclusivamente a partir de estos datos estructurados.
###### Estructura de error de archivo con `dataclass(frozen=True)`

Cada valor del mapa de errores del archivo se representará mediante una estructura inmutable definida con `dataclass(frozen=True)`, con la ruta relativa y un campo opcional para el nombre de la clase de excepción. Se utilizarán cadenas de texto para mantener la estructura sencilla e inmutable. `missing_env_file` e `invalid_env_file` no requerirán clase de excepción; `unreadable_env_file` incluirá su nombre, sin almacenar el objeto de excepción ni su mensaje original. El mapa seguirá usando `MappingProxyType` tras una copia defensiva. Se mantienen las validaciones de rutas, la coherencia de datos, el orden determinista y las demás reglas acordadas.
###### Coherencia de `exception_class` por categoría

`relative_path` será obligatorio para las tres categorías de error del archivo. En `missing_env_file` e `invalid_env_file`, `exception_class` deberá ser `None`; en `unreadable_env_file` será obligatorio y contendrá el nombre de la clase, por ejemplo `PermissionError` o `IsADirectoryError`. La estructura `dataclass(frozen=True)` validará esta coherencia. No se almacenará el objeto de excepción ni su mensaje original. Se mantienen la inmutabilidad, `MappingProxyType`, las rutas relativas y la generación determinista de errores.
###### Nombres de clases de excepciones aceptados

Para `unreadable_env_file`, `exception_class` aceptará el nombre de cualquier subtipo de `OSError`; no habrá una lista cerrada de nombres permitidos. El nombre procederá de la clase de la excepción capturada durante la lectura y no será un texto arbitrario sin relación con ese error. Se mantiene obligatorio para `unreadable_env_file` y `None` para `missing_env_file` e `invalid_env_file`. Solo se almacenará el nombre de clase, nunca el objeto de excepción ni su mensaje original. Se mantienen la estructura inmutable, las rutas relativas y la generación determinista.
###### Sintaxis de `exception_class`

Para `unreadable_env_file`, `exception_class` deberá ser un texto no vacío que cumpla la sintaxis de un identificador Python válido. Se aceptará cualquier identificador válido, sin una lista cerrada de clases. Esta validación sintáctica no demuestra que la clase exista ni que herede de `OSError`; el flujo de lectura será responsable de proporcionar el nombre de la clase de la excepción capturada. Para `missing_env_file` e `invalid_env_file`, `exception_class` seguirá siendo `None`. Se mantienen la estructura inmutable, las rutas relativas, la ausencia de mensajes originales y la generación determinista de errores.
###### Tipos de excepción para datos estructurados inválidos

La construcción de `TestSettingsError` lanzará `TypeError` cuando un argumento o campo reciba un tipo no admitido, y `ValueError` cuando el tipo sea correcto pero el valor incumpla las reglas. Los identificadores de categoría desconocidos, las rutas absolutas o no canónicas y los nombres de clase que no sean identificadores Python válidos producirán `ValueError` si sus tipos son correctos. Se validarán explícitamente los tipos antes del contenido para mantener un comportamiento predecible. Se mantienen las demás decisiones sobre `TestSettingsError`, las estructuras inmutables y la representación de errores del archivo.
###### Validación propia de la `dataclass` de error de archivo

La `dataclass(frozen=True)` validará sus campos durante la construcción mediante `__post_init__`. Comprobará el tipo de `relative_path` y todas las reglas acordadas para rutas relativas canónicas. Validará el tipo y contenido de `exception_class`, usando `TypeError` para tipos incorrectos y `ValueError` para valores inválidos. La estructura rechazará datos inválidos sin normalizarlos. `TestSettingsError` validará la coherencia entre categoría y datos: `exception_class` será obligatorio para `unreadable_env_file` y `None` para `missing_env_file` e `invalid_env_file`; los errores de tipo serán `TypeError` y los de contenido o coherencia, `ValueError`. Se mantienen la inmutabilidad, la validación de `TestSettingsError`, `MappingProxyType` con copia defensiva y las demás decisiones.
###### Validación manual y multiplataforma de `relative_path`

La ruta se validará manualmente sobre el texto original, sin normalizarlo. Solo se aceptarán rutas relativas con `/` como separador. Se rechazarán rutas absolutas, componentes `.` y `..`, segmentos vacíos, separadores repetidos, cualquier barra invertida y prefijos de unidad de Windows como `C:/ruta` o `C:ruta`, independientemente de la plataforma. No se normalizarán rutas inválidas. La validación no comprobará existencia ni accesibilidad; esas comprobaciones corresponden al flujo de lectura. Se mantiene `TypeError` para tipos incorrectos y `ValueError` para valores que incumplen el contrato, así como las demás decisiones sobre `dataclass(frozen=True)`, `TestSettingsError` y estructuras inmutables.
###### Rechazo de caracteres Unicode `Cc` y `Cf` en rutas

`relative_path` rechazará cualquier carácter cuya categoría Unicode general sea `Cc` (Control), `Cf` (Format), `Zl` (Line Separator), `Zp` (Paragraph Separator), `Cs` (Surrogate) o `Cn` (Unassigned), incluidos tabuladores, saltos de línea, caracteres de formato invisibles o direccionales, separadores Unicode de línea o párrafo, sustitutos Unicode y caracteres no asignados. La comprobación se realizará mediante las categorías Unicode, sin mantener una lista manual de caracteres, y sobre la cadena original: no se eliminarán, sustituirán ni normalizarán caracteres automáticamente. Si aparece uno de los caracteres prohibidos, se lanzará `ValueError` cuando el tipo sea correcto. El rechazo de `Zl` y `Zp` complementa el de `Cc` y `Cf` para impedir que la ruta altere visualmente la estructura multilínea del mensaje de error. El rechazo de `Cs` evita aceptar sustitutos que no representan valores escalares Unicode válidos. Los caracteres `Cn` se rechazarán según la clasificación Unicode disponible en el entorno de ejecución, sin reasignarlos, sustituirlos ni normalizarlos automáticamente; el rechazo se limita a esa categoría. Las letras acentuadas y otros caracteres Unicode habituales seguirán permitidos si cumplen las demás reglas. No se prohibirá la categoría `Co` (Private Use): sus caracteres se aceptarán literalmente, sin eliminarlos, sustituirlos ni normalizarlos automáticamente, siempre que se cumpla el resto del contrato; esto no garantiza una representación visual uniforme entre sistemas o fuentes. No habrá una prohibición general de espacios: se permitirán el espacio normal y los caracteres Unicode `Zs`, incluido el espacio no separable, siempre que se cumplan las demás reglas. No se eliminarán espacios ni se normalizará la ruta automáticamente. La ruta deberá estar ya normalizada en NFC: se comprobará la normalización del texto original y, si no está en NFC, se lanzará `ValueError` sin sustituir el valor recibido. Esta comprobación será independiente del sistema operativo y busca mantener una representación coherente de rutas Unicode visualmente equivalentes. Se conservan los rechazos de `Cc`, `Cf`, `Zl`, `Zp`, `Cs` y `Cn`, la aceptación de `Co` y de espacios `Zs` que cumplan las demás reglas y las reglas de rutas relativas canónicas, separadores, componentes y prefijos de unidad de Windows, así como la ausencia de comprobación de existencia y las decisiones sobre `dataclass(frozen=True)`, `TestSettingsError` y las excepciones de validación.###### Reproducibilidad de la clasificación Unicode

La versión de Python admitida por el proyecto se fijará explícitamente. La clasificación Unicode usada para validar `relative_path` deberá ser reproducible entre los entornos admitidos. Se verificará `unicodedata.unidata_version` y las pruebas detectarán discrepancias con la versión Unicode documentada; no se asumirá que el número de versión de Python determina universalmente esa versión. Las actualizaciones de Python o de la base Unicode que puedan cambiar la clasificación de caracteres serán cambios controlados, con revisión de sus efectos sobre las validaciones y pruebas. La versión concreta de Python y la versión Unicode esperada quedan pendientes de decisión. Se mantienen las decisiones previas sobre categorías permitidas y rechazadas, incluida `Cn`.###### Versiones de referencia de Python y Unicode

La versión de Python de referencia será Python 3.13 y la versión Unicode esperada para validar `relative_path` será Unicode 15.1.0. Se comprobará la versión efectiva mediante `unicodedata.unidata_version`; las pruebas específicas de reproducibilidad deberán detectar claramente cualquier discrepancia. Toda actualización de Python o de la base Unicode requerirá revisar posibles cambios en la clasificación de caracteres y actualizar las pruebas correspondientes. Se mantienen las decisiones anteriores sobre las categorías Unicode permitidas y rechazadas.###### Parche de Python y verificación de Unicode

Se admitirán las versiones de parche de la serie Python 3.13.x, sin fijar un parche concreto. La versión efectiva de Unicode se comprobará mediante `unicodedata.unidata_version` y deberá coincidir exactamente con `15.1.0`; las pruebas específicas de reproducibilidad detectarán y comunicarán claramente cualquier discrepancia. Una versión de parche no se rechazará por su número si pertenece a 3.13 y cumple la condición Unicode. Las actualizaciones de parche requerirán pruebas de compatibilidad, aunque no obligarán por sí mismas a cambiar la referencia documentada. Se mantienen las decisiones anteriores sobre las categorías Unicode permitidas y rechazadas.###### Guardia de versión Unicode al inicializar el validador

La versión Unicode esperada seguirá siendo `15.1.0`. Si `unicodedata.unidata_version` no coincide, el componente validador de `relative_path` no podrá utilizarse. La discrepancia se comprobará durante la inicialización del componente, sin repetir la comprobación para cada ruta, y la inicialización fallará explícitamente con un mensaje claro que indique la versión esperada y la efectiva, sin información sensible. Las pruebas de reproducibilidad verificarán la versión y el comportamiento ante una discrepancia. No se continuará silenciosamente con una base Unicode distinta. Se mantienen las decisiones anteriores sobre las categorías Unicode permitidas y rechazadas.###### Excepción específica para discrepancia Unicode

Se utilizará la excepción local `UnicodeVersionMismatchError` cuando `unicodedata.unidata_version` no coincida con `15.1.0`. Será propia del componente validador, sin añadir una dependencia externa, y permitirá identificar la causa mediante el tipo de excepción sin analizar el mensaje. El mensaje indicará la versión Unicode esperada y la efectiva. La inicialización del validador fallará explícitamente ante la discrepancia. Las pruebas comprobarán tanto la coincidencia de versiones como el comportamiento ante una discrepancia. Se mantienen las decisiones anteriores sobre las categorías Unicode permitidas y rechazadas.###### Herencia de `UnicodeVersionMismatchError`

`UnicodeVersionMismatchError` será una excepción local específica que heredará directamente de `RuntimeError`. Se utilizará exclusivamente cuando la versión Unicode efectiva no coincida con la requerida, `15.1.0`, e impida inicializar el validador. No heredará de `ValueError`, para distinguir una incompatibilidad del entorno de los errores de validación de valores de entrada. El mensaje identificará la versión esperada y la efectiva. Se mantienen las decisiones previas sobre comprobación de versiones y categorías Unicode permitidas y rechazadas.###### Ubicación de `UnicodeVersionMismatchError`

`UnicodeVersionMismatchError` se declarará en `tests/settings.py`, junto al componente validador, y heredará directamente de `RuntimeError`. Identificará la discrepancia entre la versión Unicode efectiva y la requerida (`15.1.0`). La comprobación y la excepción permanecerán en ese módulo mientras la lógica Unicode siga siendo pequeña; no se creará un módulo independiente únicamente para alojar la excepción. Esta ubicación podrá reconsiderarse si la lógica crece y una decisión técnica posterior justifica separarla.###### Atributos de versión de `UnicodeVersionMismatchError`

`UnicodeVersionMismatchError` expondrá los atributos de solo lectura `expected_version` y `actual_version`. El primero contendrá la versión requerida (`15.1.0`) y el segundo el valor efectivo de `unicodedata.unidata_version`. El mensaje se generará a partir de esos atributos para evitar inconsistencias entre texto y datos estructurados. Las pruebas comprobarán directamente ambos atributos, sin analizar el mensaje. Se mantienen la herencia directa de `RuntimeError` y la ubicación en `tests/settings.py`.###### Momento de comprobación de la versión Unicode

La versión Unicode efectiva se comprobará al inicializar explícitamente el componente validador de `relative_path`. Si `unicodedata.unidata_version` difiere de `15.1.0`, esa inicialización fallará con `UnicodeVersionMismatchError`. Importar `tests/settings.py` no realizará por sí solo la comprobación ni fallará exclusivamente por una discrepancia. Una instancia inicializada correctamente no repetirá la comprobación en cada validación de ruta. Las pruebas cubrirán la inicialización válida y el rechazo ante una discrepancia, simulando ambos escenarios sin depender de la versión Unicode real del entorno. Se mantienen la herencia directa de `RuntimeError`, los atributos de solo lectura `expected_version` y `actual_version` y la ubicación de la excepción en `tests/settings.py`.###### Instancia de `RelativePathValidator`

`RelativePathValidator` será una clase local de `tests/settings.py`. Su constructor comprobará que `unicodedata.unidata_version` coincida con `15.1.0` y lanzará `UnicodeVersionMismatchError` si difiere. La instancia creada correctamente se conservará y reutilizará para validar distintas rutas mediante un método propio, sin repetir la comprobación de versión por ruta. No se añadirá una función de inicialización que devuelva otra función de validación. La clase tendrá una responsabilidad acotada y no incorporará dependencias externas. Se conservan las reglas acordadas de Unicode y de rutas relativas canónicas.###### Inyección explícita de `RelativePathValidator`

El componente responsable de utilizar o configurar la validación creará explícitamente la instancia de `RelativePathValidator`. Los componentes que necesiten validar rutas recibirán esa instancia mediante una dependencia explícita. No se creará ni conservará una instancia global o diferida en `tests/settings.py`. La inicialización y la comprobación de versión Unicode serán visibles y controlables. Las pruebas podrán construir instancias independientes para comprobar tanto la inicialización correcta como el rechazo de versiones incompatibles. Se mantienen las decisiones sobre `RelativePathValidator`, `UnicodeVersionMismatchError` y las reglas de validación de rutas.###### Inyección del validador mediante `InitVar`

La estructura seguirá siendo una `dataclass(frozen=True)`. Recibirá `RelativePathValidator` mediante un `dataclasses.InitVar`, disponible para `__post_init__`, que lo utilizará para comprobar `relative_path` durante la construcción. El validador no se almacenará como campo ni formará parte de los datos persistentes. La construcción fallará si la ruta incumple las reglas acordadas. Se mantienen la creación explícita del validador, la comprobación de versión Unicode y las reglas de validación; no se trasladará esta validación a una fase previa que permita construir la estructura sin comprobar la ruta.###### Tipo requerido para el `InitVar` del validador

El argumento `InitVar` deberá recibir una instancia de `RelativePathValidator`. Si recibe un valor de otro tipo, la construcción de la dataclass lanzará `TypeError` antes de utilizarlo para validar `relative_path`. No se aceptarán objetos alternativos solo porque expongan un método con el mismo nombre o una interfaz aparentemente compatible. El validador no se almacenará como campo de la dataclass. Se mantienen la inicialización explícita, la versión Unicode requerida y las reglas de validación de rutas.###### Aceptación de subclases del validador

La comprobación del argumento `InitVar` utilizará `isinstance(valor, RelativePathValidator)`, por lo que aceptará instancias de `RelativePathValidator` y de cualquiera de sus subclases. No se exigirá `type(valor) is RelativePathValidator`; los valores que no sean instancias de esa clase ni de sus subclases producirán `TypeError`. Las subclases deberán respetar el contrato de validación de rutas y las garantías de versión Unicode acordadas. Se mantienen la dataclass congelada, el uso de `InitVar` y la ausencia del validador entre los datos almacenados.###### Mensajes seguros para rutas inválidas

Los mensajes de `ValueError` por rutas inválidas identificarán el motivo concreto del rechazo sin reproducir el valor de `relative_path`: no incluirán la ruta completa ni fragmentos de ella. Podrán indicar la regla incumplida, como normalización NFC, un separador no permitido o una categoría Unicode rechazada. Así se evita exponer nombres internos o reproducir caracteres potencialmente problemáticos en registros y salidas de error. Las pruebas verificarán los motivos sin depender de que aparezca el valor rechazado. Se mantienen las decisiones sobre `RelativePathValidator`, `UnicodeVersionMismatchError` y las reglas de validación de rutas.###### Identificadores estables para motivos de ruta inválida

Cada motivo de rechazo de `relative_path` tendrá un identificador estable, independiente de la redacción del mensaje. Las pruebas comprobarán el identificador y no dependerán del texto completo del `ValueError`. Los mensajes explicarán el motivo sin incluir la ruta rechazada. Los identificadores se definirán de forma centralizada y documentada; no se improvisarán en distintos puntos del validador. Cambiar la redacción no requerirá modificar las pruebas si el motivo y su identificador permanecen iguales. Los identificadores no contendrán valores de rutas ni información sensible. La lista definitiva y la forma de exponer los identificadores en el error quedan pendientes de decisión. Se mantienen las decisiones anteriores sobre `RelativePathValidator`, la excepción de versión Unicode y las reglas de validación acordadas.###### Excepción estructurada para rutas inválidas

Los rechazos de rutas se representarán mediante la excepción local `RelativePathValidationError`, que heredará de `ValueError` y expondrá el identificador estable del motivo mediante `reason_id`. Las pruebas comprobarán `reason_id` directamente, sin depender de la redacción del mensaje. El mensaje explicará el motivo, pero no incluirá la ruta recibida ni fragmentos de ella. La excepción seguirá siendo compatible con consumidores que capturen `ValueError`; no se añadirá una estructura intermedia de resultado de validación. Se mantienen las decisiones sobre identificadores estables, `RelativePathValidator` y las reglas de validación de rutas.###### Constantes de identificadores para rutas inválidas

Los identificadores de motivos se definirán como constantes de cadena locales en `tests/settings.py`. Cada constante tendrá un nombre descriptivo y un valor estable, independiente del mensaje. `RelativePathValidationError` expondrá el valor correspondiente mediante `reason_id` y rechazará identificadores ajenos al conjunto admitido, para detectar errores tipográficos y motivos no documentados. No se creará un `Enum` para estos identificadores. Las pruebas compararán `reason_id` con las constantes, sin depender de la redacción. La lista concreta de constantes queda pendiente de decisión. Se mantienen las decisiones sobre la excepción, la validación de rutas y la protección de los valores rechazados.###### Granularidad de motivos de `relative_path`

Cada regla concreta de validación que pueda rechazar `relative_path` tendrá su propio identificador estable. Se distinguirán motivos de formato —como ruta absoluta, componentes `.` o `..`, separadores no permitidos y segmentos vacíos— y la falta de NFC. Cada categoría o grupo Unicode que represente una regla diferenciada tendrá un identificador propio, sin agrupar motivos que deban distinguirse en las pruebas. Todos serán constantes de cadena locales en `tests/settings.py`. `RelativePathValidationError` seguirá siendo la única excepción para estos rechazos y expondrá el identificador en `reason_id`; los identificadores no dependerán de mensajes, que omitirán la ruta recibida. No se crearán excepciones distintas por regla. Se mantienen las decisiones sobre `RelativePathValidator`, Unicode 15.1.0 y las reglas de validación acordadas.###### Convención de nombres para `reason_id`

Los identificadores de `reason_id` serán constantes locales de tipo `str`, sin `Enum`, con nombres en inglés y convención `snake_case`. Se mantendrá un identificador estable por cada regla concreta de validación. Los mensajes de error seguirán redactándose en español. La lista de identificadores no queda definida en esta decisión. No se modifican las decisiones previas ni se implementa todavía la validación.###### Identificadores definitivos de rechazo de rutas

Los motivos se representarán mediante constantes locales de tipo `str` en inglés y `snake_case`, sin `Enum`, con un identificador por motivo concreto. La lista será: `empty_path`, `absolute_path`, `windows_drive_prefix`, `current_directory_segment`, `parent_directory_segment`, `empty_segment`, `backslash_separator`, `non_nfc_path`, `control_character` (`Cc`), `format_character` (`Cf`), `line_separator_character` (`Zl`), `paragraph_separator_character` (`Zp`), `surrogate_character` (`Cs`) y `unassigned_character` (`Cn`). `empty_segment` cubrirá los segmentos vacíos, incluidos los producidos por separadores repetidos. Los mensajes permanecerán en español. Se mantienen las decisiones sobre `RelativePathValidationError`, `reason_id` y la validación de rutas.###### Un único motivo con precedencia determinista

`RelativePathValidationError.reason_id` seguirá siendo un único identificador `str`. Si una ruta incumple varias reglas, se informará únicamente del primer motivo detectado conforme a un orden de validación explícito y determinista, que se documentará y cubrirá mediante pruebas. No se recopilarán ni expondrán todos los motivos en una excepción. Se mantienen los identificadores concretos, su nomenclatura inglesa y los mensajes en español.###### Orden fijo de precedencia para `reason_id`

Se devolverá un único `reason_id`, correspondiente al primer motivo detectado en este orden fijo y determinista:

1. `empty_path`
2. `windows_drive_prefix`
3. `absolute_path`
4. `backslash_separator`
5. `current_directory_segment`
6. `parent_directory_segment`
7. `empty_segment`
8. Categorías Unicode rechazadas, en este orden: `Cc` (`control_character`), `Cf` (`format_character`), `Zl` (`line_separator_character`), `Zp` (`paragraph_separator_character`), `Cs` (`surrogate_character`) y `Cn` (`unassigned_character`).
9. `non_nfc_path`

Este orden establece prioridad diagnóstica, no gravedad. Las pruebas cubrirán la precedencia para garantizar un resultado estable. Se mantienen `RelativePathValidationError`, los identificadores acordados y los mensajes redactados en español.###### Inmutabilidad de `RelativePathValidationError.reason_id`

`reason_id` se establecerá durante la inicialización de `RelativePathValidationError` y se validará contra el conjunto de constantes de motivos permitidos. Una vez construida la excepción, una asignación ordinaria al atributo no podrá modificarlo. La excepción seguirá siendo compatible con `ValueError`. Las pruebas comprobarán el valor inicial y que no se puede modificar mediante asignación ordinaria. No cambian los identificadores, el orden de prioridad ni los mensajes acordados.###### Propiedad de solo lectura para `reason_id`

`RelativePathValidationError` expondrá `reason_id` mediante una propiedad pública sin setter y almacenará el valor en un atributo privado durante la inicialización. Validará el identificador contra las constantes permitidas antes de almacenarlo. Las asignaciones ordinarias a `reason_id` después de construir la excepción deberán fallar. No se bloquearán asignaciones a todos los demás atributos, porque no es necesario para este contrato. Se mantienen la compatibilidad con `ValueError` y las decisiones sobre motivos y prioridad.###### Mensajes oficiales de `RelativePathValidationError`

Cada `reason_id` permitido tendrá un único mensaje oficial en español, en un mapa centralizado de `tests/settings.py` junto a las constantes de identificadores. `RelativePathValidationError` generará el mensaje durante su inicialización a partir del identificador ya validado. El validador no proporcionará ni construirá mensajes. Estos no incluirán la ruta ni fragmentos de ella. Las pruebas comprobarán la correspondencia entre identificadores y mensajes, y la estabilidad del mensaje para cada motivo. Se mantienen la propiedad `reason_id` de solo lectura, la prioridad de validación y la compatibilidad con `ValueError`.###### Inmutabilidad del mapa de mensajes oficiales

Cada `reason_id` permitido tendrá un único mensaje oficial en español. El mapa central de mensajes será de solo lectura desde sus puntos de acceso públicos; podrá exponerse mediante `MappingProxyType`. El diccionario subyacente no quedará expuesto ni se modificará después de crear la vista. Se mantendrá la correspondencia entre identificadores y mensajes, sin incluir valores ni fragmentos de rutas. Las pruebas comprobarán que el mapa rechaza modificaciones y contiene un mensaje para cada identificador permitido. Se mantienen `reason_id` de solo lectura y la generación centralizada de mensajes.###### Separación entre mensajes visibles e identificadores

Los mensajes visibles de `RelativePathValidationError` estarán redactados exclusivamente en español y serán comprensibles por sí mismos; no incluirán el `reason_id` en inglés. Las pruebas y consumidores que necesiten identificar el motivo consultarán la propiedad `reason_id`. Los mensajes y los identificadores permanecerán separados, de modo que cambiar la redacción no altere el contrato técnico. Se mantienen el mapa centralizado e inmutable de mensajes y la propiedad `reason_id` de solo lectura.###### Ubicación de `RelativePathValidationError`

`RelativePathValidationError` se declarará en `tests/settings.py`, junto a `RelativePathValidator`, las constantes de motivos y el mapa centralizado de mensajes. No se creará un módulo independiente de errores. La excepción, sus identificadores permitidos, sus mensajes y la lógica de validación permanecerán agrupados en el módulo existente, sin añadir módulos ni importaciones innecesarias. Se mantienen `reason_id` de solo lectura, los mensajes en español y el mapa inmutable.###### Validación de `reason_id` en el constructor

El constructor de `RelativePathValidationError` lanzará `TypeError` si `reason_id` no es una cadena, incluidos `None` y los números. Lanzará `ValueError` si recibe una cadena que no pertenece al conjunto de identificadores permitidos, y aceptará las cadenas permitidas. La validación ocurrirá antes de generar el mensaje. Se mantienen los identificadores permitidos, el mapa inmutable de mensajes y la propiedad `reason_id` de solo lectura.###### Aceptación de subclases de `str` en `reason_id`

La comprobación del tipo de `reason_id` utilizará `isinstance(reason_id, str)`. Se aceptarán subclases de `str` si su valor corresponde a un identificador permitido; los objetos que no sean instancias de `str` producirán `TypeError`, y las cadenas desconocidas producirán `ValueError`. Se mantienen la validación previa a generar el mensaje, el mapa centralizado de mensajes y la propiedad `reason_id` de solo lectura.###### Coincidencia exacta de `reason_id`

Solo se aceptará la coincidencia exacta con un identificador permitido. No se aplicarán `strip()`, cambios de mayúsculas/minúsculas ni otras normalizaciones. Las cadenas con espacios adicionales o diferencias de capitalización producirán `ValueError` por identificador desconocido. Se mantienen la aceptación de subclases de `str`, la distinción entre `TypeError` y `ValueError` y la propiedad `reason_id` de solo lectura.###### Catálogo oficial de mensajes por `reason_id`

Los mensajes oficiales serán los siguientes. Estarán redactados en español, no incluirán el identificador técnico ni el valor o fragmentos de la ruta, y el mapa inmutable permanecerá centralizado en `tests/settings.py` junto a `RelativePathValidationError`. Cada identificador permitido tendrá exactamente un mensaje oficial.

| `reason_id` | Mensaje oficial |
|---|---|
| `empty_path` | La ruta relativa no puede estar vacía. |
| `absolute_path` | La ruta debe ser relativa. |
| `windows_drive_prefix` | La ruta no puede incluir un prefijo de unidad de Windows. |
| `current_directory_segment` | La ruta no puede incluir el componente `.`. |
| `parent_directory_segment` | La ruta no puede incluir el componente `..`. |
| `empty_segment` | La ruta no puede contener segmentos vacíos ni separadores repetidos. |
| `backslash_separator` | La ruta debe utilizar `/` como único separador. |
| `non_nfc_path` | La ruta debe estar normalizada en Unicode NFC. |
| `control_character` | La ruta contiene un carácter Unicode de control (`Cc`) no permitido. |
| `format_character` | La ruta contiene un carácter Unicode de formato (`Cf`) no permitido. |
| `line_separator_character` | La ruta contiene un separador Unicode de línea (`Zl`) no permitido. |
| `paragraph_separator_character` | La ruta contiene un separador Unicode de párrafo (`Zp`) no permitido. |
| `surrogate_character` | La ruta contiene un punto de código Unicode de categoría Cs no permitido. |
| `unassigned_character` | La ruta contiene un carácter Unicode no asignado (`Cn`) no permitido. |

No cambian las decisiones previas sobre la validación de rutas, la prioridad de los motivos ni el comportamiento de la excepción.###### Consistencia de claves del mapa de mensajes

Durante la inicialización, las claves del mapa deberán coincidir exactamente con el conjunto de identificadores permitidos. La inicialización fallará explícitamente si falta un mensaje o existe una clave adicional. La comprobación se realizará una sola vez al construir el mapa, no al crear cada excepción. El mapa seguirá siendo inmutable y estará centralizado en `tests/settings.py` junto a `RelativePathValidationError`. Las pruebas comprobarán la detección tanto de mapas incompletos como de mapas con claves adicionales. Se mantienen los mensajes oficiales y las reglas de validación de `reason_id`.