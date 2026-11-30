# ADR-001a: acceso a PostgreSQL con SQLAlchemy

## Contexto

Los tres microservicios necesitan acceder a sus respectivas bases de datos PostgreSQL. El ejercicio sugiere implementar los servicios con FastAPI y SQLAlchemy, aunque también es posible ejecutar SQL directamente desde la aplicación.

## Alternativas consideradas

### A. SQLAlchemy

Utilizar SQLAlchemy para definir los modelos y realizar operaciones de persistencia.

**Ventajas:**

- Sigue la orientación sugerida por el ejercicio.
- Ofrece una capa común para modelar entidades y ejecutar operaciones contra PostgreSQL.
- Permite aprender cómo se relacionan los modelos de la aplicación con las tablas y operaciones SQL.

**Desventajas:**

- Añade una abstracción que hay que aprender y configurar.
- Algunas consultas y operaciones pueden requerir revisar el SQL generado para entender su comportamiento y rendimiento.

### B. SQL directo

Escribir y ejecutar las sentencias SQL directamente desde el código mediante un driver de PostgreSQL.

**Ventajas:**

- Hace explícitas las sentencias SQL ejecutadas.
- Permite control directo sobre consultas y operaciones de base de datos.

**Desventajas:**

- Requiere gestionar manualmente más detalles de consultas, parámetros y conversión entre filas y objetos de la aplicación.
- Se aparta de la orientación SQLAlchemy sugerida por el ejercicio.

## Decisión

Se elige SQLAlchemy para el acceso a PostgreSQL en los microservicios. Se utilizará `Session` y todas las operaciones de acceso a PostgreSQL serán síncronas en Usuarios, Productos y Ventas. En esta fase no se utilizará `AsyncSession` ni acceso asíncrono a PostgreSQL.

## Motivo de la elección

El ejercicio sugiere SQLAlchemy y se elige mantener esa orientación para el desarrollo. Aunque ya existe familiaridad con SQL, también se quiere seguir entendiendo el SQL que hay detrás de las operaciones realizadas mediante SQLAlchemy.

Dentro de SQLAlchemy se elige el enfoque síncrono porque prioriza la simplicidad, el aprendizaje y la facilidad de depuración para este proyecto. La alternativa asíncrona con `AsyncSession` puede evitar bloquear durante las esperas de base de datos, pero añade complejidad de flujo y gestión que no se necesita en esta fase.

## Inicialización del esquema en Fase 1

El esquema de cada servicio se creará al iniciar la aplicación mediante `Base.metadata.create_all()`. En Fase 1 no se utilizará Alembic ni un sistema de migraciones.

Esta decisión prioriza la simplicidad y el aprendizaje durante la primera implementación de los servicios. Se reconoce que `create_all()` crea las tablas que faltan, pero no sustituye un sistema de migraciones para evolucionar esquemas existentes.

## Actualización concurrente del stock de Productos

El ajuste de stock se realizará mediante un único `UPDATE` condicional. PostgreSQL comprobará las condiciones y aplicará el nuevo stock de forma atómica. No se utilizará `SELECT ... FOR UPDATE` para este caso, porque se quiere evitar mantener explícitamente un bloqueo de la fila durante una operación más larga.

La condición del `UPDATE` deberá proteger frente a actualizaciones concurrentes y evitar que el stock quede por debajo de cero o supere el máximo de `INT` de PostgreSQL. La implementación también deberá distinguir entre un producto inexistente y un ajuste rechazado porque produciría un stock inválido, para devolver la respuesta definida en el contrato.

## Restricción de integridad para el stock

La tabla `productos` incluirá la restricción `CHECK (stock >= 0)`. La API seguirá validando el stock y el `UPDATE` condicional seguirá protegiendo los ajustes concurrentes. La restricción de PostgreSQL añade una garantía de integridad de datos, pero no sustituye las validaciones de la API ni el `UPDATE` condicional.

Cualquier error derivado de esta restricción deberá tratarse adecuadamente para mantener las respuestas definidas en el contrato.

## Driver PostgreSQL

Los tres servicios utilizarán Psycopg 3 como driver de PostgreSQL. Se utilizará su API síncrona, coherente con SQLAlchemy `Session`; no se utilizará `AsyncSession` ni acceso asíncrono. La dependencia será `psycopg[binary]` para simplificar la instalación en Docker durante la Fase 1.

Las variables `DATABASE_URL` utilizarán explícitamente el esquema `postgresql+psycopg://...`. No se utilizará Psycopg 2 en este proyecto.

## Gestión de dependencias en Fase 1

Cada microservicio tendrá su propio archivo `requirements.txt`. Las dependencias se instalarán mediante `pip install -r requirements.txt`, y el Dockerfile de cada servicio utilizará directamente ese archivo.

Las dependencias se mantendrán independientes por servicio para respetar la separación de los microservicios. En Fase 1 no se utilizará `pyproject.toml` ni se añadirá otra herramienta de gestión de dependencias.

## Versiones de dependencias

Las dependencias directas de cada `requirements.txt` se fijarán con versiones exactas mediante `==`. Esto busca hacer más reproducibles las reconstrucciones de Docker y reducir cambios inesperados entre builds. Actualizar una dependencia requerirá modificar explícitamente su versión en el archivo correspondiente.

Este mecanismo no pretende congelar todas las dependencias transitivas. En Fase 1 no se añadirá un sistema adicional de lock de dependencias.

## Representación de importes monetarios

Los importes monetarios se modelarán como `Decimal` en los esquemas Pydantic y como `NUMERIC(10,2)` en PostgreSQL. Los cálculos de precios y totales se realizarán con `Decimal`, sin utilizar `float`.

La API serializará los importes en JSON como cadenas decimales, de acuerdo con el contrato; por ejemplo, `"19.99"`. La representación de esos campos en OpenAPI deberá documentarse de forma coherente con el contrato como cadenas decimales.

Esta decisión mantiene la precisión decimal y la coherencia entre los esquemas Pydantic, la lógica de negocio y PostgreSQL.

## Representación de fechas y horas

El contrato de la API exige fechas en formato ISO 8601 UTC. Se utilizará `TIMESTAMP WITH TIME ZONE` (`TIMESTAMPTZ`) en PostgreSQL porque representa mejor un instante temporal que `TIMESTAMP` sin zona horaria. Aunque el SQL base del ejercicio usa `TIMESTAMP`, se prioriza la coherencia del modelo con el contrato temporal.

Las respuestas de la API deberán expresar las fechas en UTC, por ejemplo `2026-09-28T14:30:00Z`.

## Representación de importes monetarios

Los importes monetarios se modelarán como `Decimal` en los esquemas Pydantic y como `NUMERIC(10,2)` en PostgreSQL. Los cálculos de precios y totales se realizarán con `Decimal`, sin utilizar `float`.

La API serializará los importes en JSON como cadenas decimales, de acuerdo con el contrato; por ejemplo, `"19.99"`. La representación de esos campos en OpenAPI deberá documentarse de forma coherente con el contrato como cadenas decimales.

Esta decisión mantiene la precisión decimal y la coherencia entre los esquemas Pydantic, la lógica de negocio y PostgreSQL.

## Regla de integridad para el precio

La columna `precio` conservará el tipo `NUMERIC(10,2)` e incluirá la restricción `CHECK (precio >= 0)` para garantizar que el modelo no permita precios negativos. La API seguirá validando el precio antes de acceder a PostgreSQL; el `CHECK` no sustituye esa validación.

Cualquier error derivado de esta restricción deberá tratarse adecuadamente para mantener las respuestas definidas en el contrato.
## Ciclo de vida de `Session`

Cada solicitud que necesite acceso a la base de datos recibirá una `Session` mediante una dependencia de FastAPI llamada `get_db`. La dependencia creará la sesión y garantizará su cierre al finalizar la solicitud. Las rutas no crearán ni cerrarán manualmente la sesión en cada endpoint; una misma ruta podrá utilizar la misma `Session` para las operaciones de esa solicitud.

Se mantiene SQLAlchemy síncrono con `Session`. Cada solicitud tendrá su propia instancia de `Session`; no se utilizará una sesión global compartida.

## Gestión de transacciones

`get_db` será responsable únicamente de crear, entregar y cerrar la `Session`; no realizará `commit()` automático al finalizar una solicitud. Las operaciones de escritura gestionarán explícitamente `commit()` cuando la operación haya terminado correctamente y realizarán `rollback()` antes de propagar un error durante la escritura.

El límite de la transacción quedará asociado a la operación de negocio que modifica los datos. Esta decisión será especialmente relevante para Ventas, donde posteriormente habrá varias operaciones relacionadas con una misma venta y ajustes de stock.

## Inicialización del esquema en FastAPI

El ciclo de vida de cada aplicación FastAPI se gestionará mediante `lifespan`. Durante el arranque se ejecutará `Base.metadata.create_all()` para crear las tablas que falten. No se utilizarán eventos `startup` separados para esta inicialización.

`lifespan` permitirá mantener en un único contexto la inicialización y el cierre de recursos. Esta decisión es coherente con el uso de `create_all()` en Fase 1 y la decisión de no utilizar Alembic. No se añadirá lógica de limpieza adicional si no es necesaria.

## Tratamiento de restricciones de PostgreSQL

La API seguirá validando los datos antes de acceder a PostgreSQL. Las restricciones de PostgreSQL actuarán como garantía adicional de integridad del modelo y no sustituirán la validación de la API.

Las restricciones conocidas que correspondan a reglas del contrato podrán traducirse al error estándar de FastAPI que corresponda. Cuando se identifique una de ellas, se realizará `rollback()` y se devolverá una respuesta coherente con el contrato, sin exponer detalles internos innecesarios de PostgreSQL. El mapeo entre restricciones conocidas y errores de API deberá mantenerse alineado con el modelo.

Las excepciones de PostgreSQL que no puedan identificarse como una restricción conocida no se convertirán en errores de validación: se realizará `rollback()` y se tratarán como errores internos `500`.

## Configuración de entorno

Cada microservicio utilizará una clase de configuración basada en `pydantic-settings`. `DATABASE_URL` se leerá desde las variables de entorno y la configuración estará tipada y validada de forma centralizada. La dependencia `pydantic-settings` se añadirá al `requirements.txt` de cada servicio que la necesite.

Esta decisión es coherente con el uso de Pydantic v2. No se utilizará `os.getenv()` como mecanismo principal de configuración.

Cada servicio podrá cargar su propio archivo `.env` mediante `pydantic-settings` para permitir la ejecución local sin exportar manualmente las variables de entorno. Se utilizará `python-dotenv` si es necesario para que `pydantic-settings` pueda leer esos archivos. Docker Compose seguirá proporcionando las variables de entorno al ejecutar los servicios mediante Docker.

Los archivos `.env` reales continuarán excluidos de Git mediante `.gitignore`; los archivos `.env.example` seguirán siendo las plantillas versionadas.

La ruta del `.env` de cada microservicio se resolverá a partir de la ubicación de su código, sin depender del directorio de trabajo desde el que se inicie el proceso. Esto permitirá ejecutar el servicio desde PyCharm, desde la raíz del proyecto o desde otro directorio sin cambiar la ubicación esperada de su `.env`. Cada servicio mantendrá su configuración independiente.

## PostgreSQL para pruebas de integración

Las pruebas de integración que involucren persistencia utilizarán PostgreSQL para probar el comportamiento real de los tipos y restricciones del proyecto, incluyendo `NUMERIC`, `TIMESTAMPTZ`, `CHECK`, `INT` y el `UPDATE` condicional del stock. SQLite no se utilizará como sustituto de PostgreSQL en estas pruebas, debido a las diferencias de comportamiento que podrían ocultar problemas que aparecerían en el entorno real.

La base de datos de pruebas deberá estar separada de las bases de datos de desarrollo y ejecución normal. Se aprovechará Docker para disponer de PostgreSQL en el entorno de pruebas, evitando depender de una instalación local adicional.

## Framework de pruebas automatizadas

`pytest` será el framework utilizado para las pruebas automatizadas. Se utilizarán fixtures para reutilizar la preparación y limpieza de PostgreSQL, la aplicación y los datos de prueba, priorizando una estructura clara y mantenible para las pruebas de integración.

`pytest` será una dependencia de desarrollo y pruebas, no una dependencia necesaria para ejecutar los servicios en producción. Las pruebas de integración utilizarán PostgreSQL, según la decisión anterior.

## Invocación de la API en pruebas de integración

Las pruebas de integración de cada servicio utilizarán `TestClient` para invocar la aplicación FastAPI dentro del proceso de pruebas. La aplicación se conectará a una instancia de PostgreSQL dedicada al entorno de pruebas. Estas pruebas no necesitarán publicar puertos ni iniciar el contenedor de la API.

Con esta estrategia se podrán verificar conjuntamente endpoints, validación, lógica de negocio y persistencia real en PostgreSQL. Las pruebas contra la API ejecutándose en Docker y la red entre contenedores quedan fuera de esta estrategia inicial y podrán incorporarse posteriormente como pruebas end-to-end si fuese necesario.

## Topología de PostgreSQL para pruebas

Cada microservicio tendrá su propia instancia PostgreSQL dedicada al entorno de pruebas: Usuarios utilizará su PostgreSQL de pruebas, Productos el suyo y Ventas el suyo. Esta estrategia reproduce el aislamiento de bases de datos definido para la arquitectura desplegada y evita que las pruebas de un servicio dependan de la base de datos de otro.

Se acepta el mayor consumo de recursos y configuración porque la fidelidad con la arquitectura real es prioritaria. Las bases de datos de pruebas estarán separadas de las utilizadas para desarrollo o ejecución normal.

## Compose para bases de datos de pruebas

Se utilizará un archivo Compose separado para definir los tres contenedores PostgreSQL destinados a pruebas, con una instancia propia para cada servicio. El entorno de pruebas podrá iniciarse y detenerse explícitamente mediante Docker Compose, y su configuración quedará separada de la configuración Compose del entorno normal.

No se utilizará Testcontainers en esta fase, para evitar añadir una dependencia y complejidad adicionales. `pytest` y `TestClient` utilizarán las bases de datos PostgreSQL de este entorno de pruebas.

## Ejecución de pytest desde el host

`pytest` se ejecutará desde el entorno Python local del host, mientras que las bases de datos PostgreSQL de pruebas se ejecutarán mediante el Compose dedicado. Los tres PostgreSQL de pruebas publicarán puertos del host para que `pytest` pueda conectarse; estos puertos serán distintos de los utilizados por las bases de datos normales para evitar conflictos.

No se creará un contenedor adicional para ejecutar `pytest` en esta fase. Esta estrategia facilita la ejecución y depuración, así como el uso de `pytest` desde PyCharm o la terminal.

Los PostgreSQL de pruebas publicarán estos puertos del host: Usuarios `15433`, Productos `15434` y Ventas `15435`. Los puertos `5433`, `5434` y `5435` quedan reservados para las bases de datos del entorno normal. El rango `15433`–`15435` permite distinguir visualmente el entorno de pruebas del entorno normal. Estos son puertos del host; PostgreSQL continuará escuchando en el puerto `5432` dentro de cada contenedor.

## Aislamiento de datos entre pruebas

Cada prueba de integración comenzará con un estado conocido y limpio. Antes de cada caso se eliminarán los datos de prueba de las tablas correspondientes y se reiniciarán las secuencias o autoincrementos cuando corresponda.

Esta estrategia es compatible con la decisión de que las rutas gestionen explícitamente `commit()` y `rollback()`. No se utilizará una transacción exterior para envolver cada prueba, evitando coordinar los commits de la aplicación con una transacción gestionada por `pytest`. Se priorizan la simplicidad, claridad y facilidad de depuración en las pruebas de integración de Fase 1.

## Dependencias de desarrollo y pruebas

Cada microservicio tendrá su propio `requirements-dev.txt` con las dependencias necesarias para su desarrollo y pruebas. Su `requirements.txt` seguirá conteniendo únicamente las dependencias necesarias para ejecutar el servicio.

Se acepta cierta repetición de dependencias de pruebas entre servicios para mantener la independencia de cada microservicio. En esta fase no se creará un `requirements-dev.txt` compartido en la raíz.

Cada `requirements-dev.txt` comenzará incluyendo `-r requirements.txt`, heredará las dependencias necesarias para ejecutar el servicio y después añadirá las dependencias específicas de desarrollo y pruebas, como `pytest` y las necesarias para `TestClient`. Así se evita duplicar las dependencias de ejecución y `requirements.txt` será la única fuente de verdad para ellas en cada servicio. Esta decisión se aplicará de forma independiente a los tres microservicios.

Las dependencias directas de desarrollo y pruebas añadidas en cada `requirements-dev.txt` se fijarán con versiones exactas mediante `==` para que el entorno de pruebas sea reproducible entre instalaciones. Las actualizaciones deberán hacerse explícitamente modificando la versión fijada, manteniendo el criterio adoptado para las dependencias directas de ejecución. Las dependencias transitivas no se gestionarán mediante un lockfile adicional en esta fase.

## Limpieza de datos de prueba

Las pruebas comenzarán con las tablas en un estado limpio. Se utilizará `TRUNCATE` para eliminar los datos de prueba; `RESTART IDENTITY` reiniciará las secuencias o autoincrementos y `CASCADE` permitirá limpiar correctamente las tablas dependientes cuando existan relaciones.

La limpieza se limitará exclusivamente a las tablas pertenecientes al servicio y a su base de datos de pruebas. `CASCADE` no se utilizará de forma que pueda afectar datos fuera de la base de datos de pruebas del servicio.

## Credenciales de PostgreSQL para pruebas

Las credenciales de los tres PostgreSQL de pruebas se proporcionarán mediante variables de entorno. Sus valores reales estarán en archivos `.env` de pruebas que no se versionarán; habrá archivos `.env.example` versionados como plantillas para preparar el entorno.

Las credenciales no aparecerán escritas directamente en el Compose de pruebas ni en otros archivos versionados. La configuración mantendrá separadas las credenciales del entorno normal y las del entorno de pruebas, y `.gitignore` cubrirá los `.env` de pruebas correspondientes.

Cada microservicio tendrá su propio `.env.test` en la raíz del servicio y un `.env.test.example` versionado como plantilla. `.env.test` contendrá únicamente valores locales de prueba y no se versionará; `.env.test.example` no contendrá secretos reales y sí se versionará. Esta ubicación mantiene juntas la configuración normal y la de pruebas de cada microservicio, diferenciadas por nombre. El directorio `tests/` quedará destinado principalmente al código de pruebas y no a la configuración de entorno.

Las pruebas utilizarán `pydantic-settings` para cargar la configuración desde el `.env.test` del servicio. El mismo archivo proporcionará las variables para configurar el PostgreSQL de pruebas mediante el Compose dedicado. Así, la configuración de pruebas no dependerá de variables configuradas manualmente en PyCharm y mantendrá el enfoque centralizado de `pydantic-settings` utilizado en el entorno normal. Cada servicio resolverá la ubicación de su `.env.test` independientemente del directorio de trabajo desde el que se ejecute `pytest`.

## Estilo síncrono de endpoints con acceso a datos

Los endpoints que accedan a la base de datos se implementarán como funciones síncronas con `def`. Esta decisión es coherente con el uso de SQLAlchemy síncrono y Psycopg 3 síncrono ya decidido. No se utilizará `async def` para endpoints que realicen acceso síncrono a PostgreSQL, evitando mezclar un modelo asíncrono con operaciones de base de datos bloqueantes sin obtener una ventaja real. Esta decisión se aplicará a los tres microservicios.

## Engine y sessionmaker por instancia de aplicación

Cada instancia FastAPI creada mediante `create_app(settings)` tendrá su propio engine y `sessionmaker`, construidos a partir de la configuración recibida por la fábrica. La ejecución normal utilizará los recursos configurados para el PostgreSQL normal; las pruebas crearán la aplicación con la configuración de `.env.test` y utilizarán el PostgreSQL de pruebas correspondiente.

No habrá un engine global creado al importar el módulo que deba sustituirse mediante overrides durante las pruebas. El ciclo de vida del engine y del `sessionmaker` se gestionará correctamente para evitar conexiones o recursos abiertos al finalizar la aplicación.

Cada aplicación FastAPI será propietaria del engine que crea mediante `create_app(settings)`. Al finalizar el lifespan de la aplicación se ejecutará `engine.dispose()` para liberar explícitamente las conexiones y recursos asociados al pool. Esto es especialmente importante durante las pruebas, donde pueden crearse y detenerse varias instancias de la aplicación dentro del mismo proceso de `pytest`; no se dependerá de la finalización del proceso para liberar los recursos del engine.

El engine y el `sessionmaker` se crearán dentro de `create_app(settings)`. `get_db` se definirá dentro de esa misma fábrica y capturará directamente el `sessionmaker`; no se utilizará `Request` ni `app.state` para localizarlo. Cada instancia de aplicación tendrá su propio `sessionmaker` asociado a su propia dependencia `get_db`, en coherencia con la fábrica de aplicaciones y los fixtures por prueba definidos. Las rutas utilizarán la dependencia correspondiente a la aplicación creada por la fábrica.

## Expiración de objetos ORM después del commit

El `sessionmaker` configurará `expire_on_commit=False`. Después de un `commit()`, los atributos ya cargados de los objetos ORM permanecerán disponibles para construir las respuestas, evitando una recarga automática innecesaria desde PostgreSQL. Esto encaja con el patrón de los endpoints, que normalmente realizan la operación, hacen commit y posteriormente construyen la respuesta.

Se acepta que un objeto ORM pueda no reflejar cambios concurrentes realizados después del commit. Esta configuración no sustituye las medidas de concurrencia ya definidas para operaciones críticas, como el ajuste atómico del stock.

## Autoflush de las sesiones

Las sesiones SQLAlchemy mantendrán `autoflush=True`. Antes de ejecutar determinadas consultas, SQLAlchemy podrá realizar automáticamente un flush de los cambios pendientes de la sesión, evitando tener que llamar manualmente a `flush()` en los casos habituales.

Se mantiene la distinción entre `flush()` y `commit()`: el flush envía cambios a la base de datos dentro de la transacción, mientras que el commit confirma la transacción. La aplicación seguirá gestionando explícitamente `commit()` y `rollback()`, según la decisión previa. No se utilizará `autoflush=False` en esta fase, al no existir una necesidad concreta de controlar manualmente cada flush.

## Estilo de mapeo ORM

Los modelos utilizarán el mapeo tipado moderno de SQLAlchemy 2.x: `DeclarativeBase` como base declarativa, `Mapped[...]` para tipar los atributos ORM y `mapped_column()` para definir las columnas. Se elige por ser el estilo moderno y recomendado de SQLAlchemy 2.x, y porque facilita el análisis estático, el autocompletado y la detección de errores. Se aplicará de forma consistente en los tres microservicios.

## Estilo de consultas ORM

Las consultas ORM nuevas utilizarán el estilo de SQLAlchemy 2.x basado en `select()`. Se utilizará `Session.scalars()` cuando el resultado esperado sean directamente instancias ORM y `Session.execute()` cuando sea necesario trabajar con resultados de consultas más generales. No se utilizará `Session.query()` para código nuevo, ya que corresponde a la API heredada de SQLAlchemy. Esta decisión mantiene la coherencia con el mapeo tipado moderno mediante `DeclarativeBase`, `Mapped` y `mapped_column()`.

## Fechas de creación generadas por PostgreSQL

Las columnas de fecha de creación utilizarán `TIMESTAMPTZ` y PostgreSQL asignará el instante de creación mediante un `server_default` con `CURRENT_TIMESTAMP`. La aplicación no generará manualmente ese valor al insertar registros. SQLAlchemy deberá recuperar el valor generado por el servidor para construir las respuestas.

La representación hacia la API seguirá respetando el contrato: ISO 8601 en UTC.

SQLAlchemy recuperará automáticamente el valor generado por PostgreSQL al insertar cuando el backend lo permita mediante `RETURNING`. No se utilizará `session.refresh()` explícitamente solo para recuperar la fecha, evitando una consulta adicional después del `INSERT`. La fecha recuperada podrá utilizarse directamente en el objeto ORM y en la respuesta de la API.

## Resultado del ajuste de stock mediante `UPDATE ... RETURNING`

El ajuste de stock continuará realizándose mediante un `UPDATE` condicional atómico. La sentencia utilizará `RETURNING` para recuperar el producto afectado y su estado actualizado en la misma operación, evitando un `SELECT` adicional cuando el ajuste tiene éxito. La respuesta `200` utilizará el producto devuelto por `RETURNING`.

Si no se actualiza ninguna fila, se mantendrá la distinción entre producto inexistente y ajuste inválido según las reglas ya definidas para el endpoint. Esta decisión es coherente con SQLAlchemy 2.x mediante `Session.execute()` y consultas basadas en `select()` y DML moderno.

Cuando `RETURNING` no devuelva ninguna fila, se realizará una consulta adicional para determinar la causa. Si el producto no existe, se devolverá `404`; si existe pero el ajuste incumple las reglas de stock ya definidas, se devolverá el error correspondiente del contrato. Esta consulta se limitará al camino de fallo y no se realizará cuando el ajuste tenga éxito. No se añadirá una expresión de diagnóstico adicional al SQL principal, para mantenerlo simple y legible.

## Aislamiento de transacciones para Productos

Las transacciones de Productos utilizarán el nivel predeterminado de PostgreSQL, `READ COMMITTED`. La protección de los ajustes de stock se basará en el `UPDATE` condicional y atómico ya decidido. No se utilizará `SERIALIZABLE` para estas operaciones ni se añadirán reintentos o lógica específica para errores de serialización.

Esta decisión mantiene la implementación sencilla y se considera suficiente para las operaciones de stock definidas en el contrato.

## Prueba de integración concurrente para el stock

Se incluirá una prueba de integración que ejecute dos ajustes concurrentes sobre el mismo producto en un escenario donde aplicar ambos dejaría el stock por debajo de cero. La prueba comprobará que nunca se alcanza un stock negativo, que solo uno de los ajustes se aplica, que el otro recibe el conflicto previsto por el contrato y que el stock final corresponde al único ajuste aplicado.

Esta prueba verificará específicamente que la estrategia `READ COMMITTED` junto con el `UPDATE` condicional y atómico protege correctamente el stock ante concurrencia.

La prueba ejecutará las dos solicitudes desde trabajadores separados, que esperarán en una barrera antes de iniciar las solicitudes. La barrera iniciará ambas de forma concurrente desde el punto de vista de la prueba, sin garantizar que lleguen a PostgreSQL exactamente al mismo instante. No se añadirá instrumentación específica en el código de producción para sincronizarlas justo antes del `UPDATE`; el objetivo es verificar que, ante solicitudes concurrentes, el `UPDATE` condicional y atómico mantiene el stock dentro de los límites definidos.

Cada trabajador de la prueba concurrente tendrá su propia instancia de `TestClient`, y cada una enviará su solicitud a la misma aplicación FastAPI. Los dos clientes se prepararán y cerrarán correctamente dentro de la prueba; no se compartirá una única instancia entre los trabajadores. Así se mantienen independientes los contextos de ejecución de las solicitudes y no se depende del comportamiento interno de un `TestClient` compartido.

Cada prueba tendrá fixtures de alcance individual que crearán y cerrarán su propia aplicación y sus recursos de cliente. El estado de la base de datos se limpiará entre pruebas según la estrategia acordada y los recursos no se reutilizarán entre distintos casos. Se priorizan el aislamiento y la predictibilidad frente a reducir inicializaciones. La prueba concurrente seguirá creando sus dos `TestClient` independientes dentro del contexto de su propio caso.

## Nombres explícitos de restricciones conocidas

Las restricciones de PostgreSQL que la aplicación necesite identificar tendrán nombres estables y explícitos en los modelos. Estos nombres permitirán reconocer violaciones de restricciones conocidas y traducirlas a los errores definidos en el contrato de la API, evitando depender de nombres generados automáticamente por PostgreSQL. Los nombres serán claros y consistentes entre los modelos. No será necesario nombrar manualmente restricciones que la aplicación no necesite distinguir.

Los nombres seguirán la convención `ck_<tabla>_<condicion_semantica>`, que identifica claramente la regla representada y evita ambigüedades cuando una columna tenga varias restricciones. Por ejemplo, `ck_productos_precio_no_negativo`. La convención se aplicará consistentemente a las restricciones que la aplicación deba reconocer.

La aplicación utilizará el diagnóstico estructurado proporcionado por Psycopg 3 e identificará la restricción incumplida mediante `constraint_name`, comparándolo con los nombres estables definidos explícitamente en los modelos. No se utilizará el texto del mensaje de error para identificar restricciones. Esto evita depender del formato o idioma del mensaje de PostgreSQL y hace más robusto el reconocimiento de errores conocidos.

Cada servicio tendrá una función auxiliar local encargada de interpretar las violaciones de restricciones conocidas. Las operaciones de escritura pasarán la excepción a esa función, que utilizará `constraint_name` del diagnóstico estructurado de Psycopg 3 y devolverá el resultado correspondiente para que la lógica de la operación lo traduzca al error definido por el contrato. Así se evita repetir la comparación en cada ruta u operación.

La función será propia de cada microservicio y no se creará un módulo compartido entre servicios. Esta decisión no introduce una nueva capa arquitectónica ni un patrón adicional de repositorios o servicios.

La función auxiliar traducirá el `constraint_name` de PostgreSQL a una clave semántica propia del servicio. La lógica de la operación trabajará con esa clave y no directamente con el nombre de la restricción SQL; la correspondencia entre ambos quedará centralizada en la función auxiliar. Esto reduce el acoplamiento de la lógica de aplicación con los nombres internos de PostgreSQL.

Las claves representarán claramente la condición semántica, por ejemplo `precio_negativo` o `stock_negativo`. No se introducirá una jerarquía de excepciones ni un sistema de errores más complejo.

Cada servicio definirá su propio `Enum` para las condiciones semánticas de restricciones que necesite reconocer. El `Enum` representará explícitamente el conjunto de condiciones conocidas por ese servicio y la función auxiliar de restricciones devolverá uno de sus valores. Se evita depender de cadenas literales dispersas por la lógica de la aplicación. El `Enum` permanecerá local al microservicio; no se creará uno compartido. Este enfoque aporta claridad y reduce errores tipográficos sin introducir una arquitectura adicional.

Un valor del `Enum` representará únicamente una condición semántica conocida por el servicio. Si el `constraint_name` no está reconocido, la función auxiliar devolverá `None`; la lógica de escritura tratará ese resultado como una excepción no reconocida, realizará `rollback()` y devolverá un error interno `500`, según la decisión previa. No se añadirá un miembro `DESCONOCIDA` al `Enum`, porque no representa una condición semántica conocida.

## Creación de productos mediante la unidad de trabajo ORM

La creación de un producto se realizará construyendo una instancia del modelo ORM `Producto`, añadiéndola a la sesión mediante `session.add()` y confirmando la transacción con `session.commit()`. SQLAlchemy gestionará el `INSERT` como parte de su unidad de trabajo. Los valores generados por PostgreSQL, como `fecha_creacion`, se recuperarán mediante el mecanismo automático de SQLAlchemy ya decidido. No se utilizará `insert(Product).returning(Product)` explícito para la creación normal de productos. El DML explícito con `RETURNING` se mantiene para operaciones donde aporta una ventaja concreta, como el ajuste atómico de stock.

## Filtrado y ordenación de `GET /productos` en PostgreSQL

Los filtros de `GET /productos` se traducirán a condiciones de la consulta SQLAlchemy para que PostgreSQL realice el filtrado y aplique `ORDER BY id ASC`. La aplicación no cargará primero todos los productos para filtrarlos y ordenarlos en Python; la consulta devolverá únicamente las filas que cumplan los filtros. Pydantic seguirá validando y normalizando los parámetros antes de construir la consulta. `categoria`, `precio_min` y `precio_max` se combinarán de acuerdo con las reglas del contrato.

## Diagnóstico del ajuste de stock cuando `RETURNING` no devuelve filas

El `UPDATE ... RETURNING` condicional sigue siendo el camino normal y atómico para aplicar el ajuste. Si no devuelve ninguna fila, se consultará el producto únicamente para diagnosticar la causa. Si no existe, se devolverá `404`; si existe y `stock_actual + ajuste < 0`, se devolverá `409 Conflict`; si existe y `stock_actual + ajuste > 2147483647`, se devolverá `422`. El diagnóstico no modificará el stock y no utilizará una consulta SQL compleja con una expresión que clasifique las causas. Antes del `UPDATE`, la API validará que `ajuste` sea un entero dentro del rango de `INTEGER` y que no sea cero.

## Sin reintentos ante un `UPDATE` de stock sin filas devueltas

`UPDATE ... RETURNING` será el único intento de aplicar el ajuste. Si no devuelve ninguna fila, se realizará la consulta diagnóstica acordada. Con `READ COMMITTED`, el stock puede cambiar entre el `UPDATE` fallido y el diagnóstico. Si el producto existe y, según el stock observado en el diagnóstico, `stock_actual + ajuste` estaría ahora dentro del rango válido, no se reintentará el `UPDATE`: se devolverá `409 Conflict`, porque el intento original no aplicó el ajuste. Este endpoint no implementará reintentos automáticos. Se mantienen las respuestas acordadas: `404` si el producto no existe, `409` si el resultado es negativo y `422` si supera el máximo de `INTEGER`.

## Prueba de integración de desbordamiento del stock

Se añadirá una prueba de integración dedicada que utilizará PostgreSQL de pruebas. La prueba creará un producto con `stock = 2147483647`, el máximo de `INTEGER`, e intentará aplicar un `ajuste` positivo cuyo resultado lo supere. La API deberá responder `422`; después, la prueba consultará el producto y comprobará que el stock continúa exactamente en `2147483647`. Se comprobarán tanto el código HTTP como la ausencia de modificación persistida. Esta prueba complementa las previstas para stock negativo y concurrencia.

## Generación del ID de Productos

El campo `id` de `productos` será un entero autoincremental generado por PostgreSQL mediante `SERIAL`, respetando el esquema SQL base del ejercicio. La aplicación no recibirá ni generará manualmente el ID al crear un producto; SQLAlchemy recuperará automáticamente el ID generado después del `INSERT`. No se utilizará `GENERATED BY DEFAULT AS IDENTITY` para este modelo.

## Valor predeterminado del stock de Productos

La columna `stock` de `productos` será `INT NOT NULL DEFAULT 0`, de acuerdo con el esquema SQL base del ejercicio. Si el cliente omite `stock` al crear un producto, el contrato de la API establece que su valor será `0`. SQLAlchemy reflejará el valor predeterminado en el modelo y PostgreSQL mantendrá su propio `DEFAULT 0` como garantía adicional de integridad. Los defaults de la API y PostgreSQL deberán ser coherentes y nunca establecer valores distintos. `stock` seguirá siendo un entero no negativo dentro del rango de `INTEGER`.

## Default de `stock` en SQLAlchemy

La columna PostgreSQL `stock` mantiene `INT NOT NULL DEFAULT 0`, y SQLAlchemy reflejará el default mediante `server_default`. La API/Pydantic seguirá definiendo `stock=0` cuando el campo se omita. No se configurará además `default=0` del lado de SQLAlchemy: la API controla el comportamiento del contrato y PostgreSQL conserva su propio `DEFAULT 0` como respaldo para inserciones que no indiquen `stock`. Ambos valores deberán permanecer coherentes. `stock` seguirá siendo un entero no negativo dentro del rango de `INTEGER`.

## Pruebas de integración de las restricciones `CHECK`

Se probarán directamente contra PostgreSQL de pruebas las restricciones de integridad del modelo: una inserción de producto con `precio < 0` deberá ser rechazada por la restricción `CHECK` correspondiente, y una inserción con `stock < 0` deberá ser rechazada por su restricción `CHECK`. Estas pruebas verificarán la integridad de la base independientemente de las validaciones de la API. Se mantienen además las pruebas de validación de API, que son responsables de devolver los errores HTTP del contrato; las restricciones y sus pruebas no eliminarán ni sustituirán esas validaciones.

## Pruebas `CHECK` con Psycopg 3 directo

Las pruebas específicas de las restricciones `CHECK` ejecutarán SQL directamente contra PostgreSQL de pruebas mediante Psycopg 3. Se intentará insertar un producto con `precio < 0` y otro con `stock < 0`; PostgreSQL deberá rechazar ambas operaciones. Cada prueba verificará el `constraint_name` del diagnóstico estructurado de Psycopg 3 para confirmar que rechazó la restricción esperada. Se usa Psycopg 3 para enfocar estas pruebas en la integridad del servidor y no en el ORM de SQLAlchemy. Son complementarias a las pruebas de API y no sustituyen las validaciones Pydantic ni las pruebas habituales mediante SQLAlchemy.

## Transacciones de las pruebas directas de restricciones

Cada inserción de las pruebas `CHECK` se ejecutará dentro de una transacción explícita e independiente. Cuando PostgreSQL rechace el `INSERT`, la prueba capturará la excepción de Psycopg 3, comprobará su `constraint_name` y hará `ROLLBACK` para dejar limpia la transacción. La conexión no quedará en estado abortado y cada escenario de inserción inválida permanecerá aislado de los demás.

## Configuración de conexión Psycopg 3 en pruebas

Las pruebas directas con Psycopg 3 utilizarán el host, puerto, nombre de base de datos, usuario y contraseña definidos mediante variables individuales en `.env.test`. No se transformará `DATABASE_URL` desde el formato `postgresql+psycopg://...` para abrir esa conexión. `.env.test` seguirá siendo la fuente de configuración del entorno de pruebas. SQLAlchemy continuará utilizando `DATABASE_URL` para el acceso de la aplicación; Psycopg 3 recibirá las mismas credenciales y el mismo destino mediante los parámetros de conexión que necesita directamente. No se duplicarán credenciales ni se permitirán valores distintos entre ambas configuraciones.

## Construcción de `DATABASE_URL` para pruebas

El `DATABASE_URL` de pruebas se construirá a partir del host, puerto, base de datos, usuario y contraseña de `.env.test` mediante `sqlalchemy.engine.URL.create()`, no concatenando manualmente una cadena. Así se manejan correctamente usuarios y contraseñas que contengan caracteres especiales reservados en URLs, sin implementar un escape manual de componentes. `.env.test` seguirá siendo la única fuente de credenciales y parámetros del entorno de pruebas. SQLAlchemy recibirá el URL construido y las pruebas directas con Psycopg 3 utilizarán los mismos parámetros individuales.

## Limpieza de tablas mediante SQLAlchemy en las pruebas

La fixture de limpieza utilizará el engine o una conexión de SQLAlchemy de pruebas para ejecutar `TRUNCATE ... RESTART IDENTITY CASCADE` sobre las tablas del servicio antes de cada test. Esta limpieza prepara el estado del entorno de pruebas y no pretende probar el comportamiento interno de PostgreSQL. Psycopg 3 directo se reservará para pruebas que examinen específicamente ese comportamiento, como las pruebas de restricciones `CHECK`; no se abrirá una conexión Psycopg adicional solo para limpiar. La fixture limpiará antes de cada test y dejará la base preparada para su ejecución aislada.

## Orden de inicialización y limpieza por prueba

El `TestClient` iniciará primero el lifespan de la aplicación. Durante ese lifespan se ejecutará `Base.metadata.create_all()`, dejando disponible el esquema y sus tablas. Una vez completada la inicialización, la fixture ejecutará `TRUNCATE ... RESTART IDENTITY CASCADE` y entregará el `TestClient` al test solo cuando termine la limpieza. La fixture no creará el esquema ni aplicará una segunda estrategia de inicialización: la aplicación crea las tablas y la fixture deja la base limpia antes de cada prueba.

## Engine SQLAlchemy independiente para la limpieza de pruebas

La fixture de limpieza creará su propio engine SQLAlchemy a partir de `TestSettings` y lo utilizará exclusivamente para ejecutar `TRUNCATE ... RESTART IDENTITY CASCADE`. El engine que `create_app(settings)` crea permanecerá encapsulado en la aplicación y no se expondrá mediante `app.state`; `get_db` seguirá utilizando el `sessionmaker` capturado por la aplicación. La fixture liberará correctamente su engine al finalizar su ciclo de vida. Se acepta que durante cada prueba existan dos engines independientes hacia la misma base —el de la aplicación y el de limpieza— para evitar acoplar las fixtures a detalles internos de `create_app()`.

## Transacción de limpieza de cada prueba

La fixture ejecutará `TRUNCATE ... RESTART IDENTITY CASCADE` dentro de un bloque `engine.begin()`. SQLAlchemy gestionará la transacción: se confirmará automáticamente al salir del bloque si la limpieza termina correctamente y se revertirá si ocurre una excepción. No se utilizará autocommit. La fixture completará la limpieza antes de entregar el `TestClient` al test.

## Lista explícita de tablas para limpieza

Cada fixture enumerará explícitamente las tablas que debe limpiar en su servicio. La lista será intencional y revisable; no se obtendrán automáticamente las tablas desde `Base.metadata`. Si se incorpora una tabla nueva, se evaluará y se añadirá explícitamente a la lista cuando corresponda. La limpieza ejecutará `TRUNCATE ... RESTART IDENTITY CASCADE` sobre las tablas seleccionadas; `CASCADE` limpiará las dependencias relacionadas según las relaciones existentes en esa base de datos.