# ADR-002: observabilidad y autenticación básica

**Estado:** aceptado para la Fase 2.

## Contexto

La Fase 2 del ejercicio añade registros por solicitud, gestión de secretos y autenticación al flujo de compra. Se mantienen los tres servicios independientes y la interfaz web existentes.

## Decisiones

- Cada API emitirá un registro JSON por solicitud con `timestamp`, `servicio`, `endpoint`, `metodo`, `status_code` y `duracion_ms`. No se registrarán cuerpos, contraseñas, claves ni tokens.
- Usuarios añadirá `POST /usuarios/login`. El token será JWT firmado con HS256, usando `JWT_SECRET` compartido por Usuarios y Ventas, y expirará a los 30 minutos.
- Solo `POST /ventas` exigirá `Authorization: Bearer <token>`. Ventas validará firma y vencimiento y exigirá que el `usuario_id` de la solicitud coincida con el `sub` autenticado. Las lecturas y las APIs de Productos y Usuarios indicadas como públicas por el ejercicio seguirán siendo públicas.
- La web permitirá iniciar sesión y enviará el token al confirmar la compra. El token se mantiene solo en memoria de la página; al recargar, la persona vuelve a iniciar sesión.
- Los secretos locales permanecerán en `.env`, ignorados por Git; los archivos de ejemplo contendrán únicamente valores de sustitución.
- Se utilizará PyJWT para firma y validación. Gitleaks verificará el repositorio completo, incluidos los archivos rastreados y no rastreados que forman parte del proyecto.

## Consecuencias

El inicio de sesión se agrega al contrato de Usuarios y la creación de ventas pasa a requerir una credencial, sin cambiar el cuerpo acordado para la venta. La identidad del token evita atribuir compras a otro usuario. Los registros permiten correlacionar solicitudes por servicio y ruta sin exponer datos de autenticación.
