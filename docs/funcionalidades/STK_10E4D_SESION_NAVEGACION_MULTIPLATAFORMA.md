# STK-10E4D · Sesión y navegación multiplataforma

La rama `fix/stk-10e4d-sesion-navegacion-multiplataforma` parte de `5a5d3e7b65103d9595964794437ec6452d639c12`, verificado contra `origin/main`. La skill de inicio de STOCKEX no estaba disponible. Las verificaciones usaron Django y datos sintéticos en bases desechables. [Matriz y evidencia](../calidad/STK_10E4D_PROGRESO.md)

## Reproducción

Desde el POS, la campana heredaba el destino de «Ver todas» y abría cada aviso en una pestaña nueva, con `noopener`. En Chromium, un clic en «Actualización de la mesa de ayuda» reprodujo la redirección para ambos perfiles. La nueva pestaña solicitó el destino sin autorización, Django respondió 302 y el login respondió 200. Los clics del mismo tipo desde áreas sin el atributo de apertura operativa conservaron la sesión.

En Firefox, una navegación real de Inicio a Caja reprodujo el login en la misma pestaña. WebKit con perfil de iPhone reprodujo la misma secuencia al abrir Inteligencia comercial y POS. En las solicitudes de navegación estaban vacíos los dos identificadores de origen que usa el trabajador de la versión base. El identificador de destino estaba presente. Django recibió la solicitud sin autorización y devolvió 302. La aceptación del recorrido del propietario requiere Safari en un iPhone físico.

Para registrar la reproducción se anotaron rutas, estados HTTP, redirecciones, pestañas nuevas, presencia booleana de autorización e identificadores, ciclo de vida y errores JavaScript. Los instrumentos de diagnóstico de la base quedaron fuera del código de producción.

## Transferencia de autorización

El trabajador conserva la vinculación de credenciales con documentos y usa navegación nativa cuando el motor informa el documento de origen. Cuando el motor carece de esa vinculación, un documento autorizado pide al trabajador un comprobante de 15 segundos por `MessageChannel`. El trabajador lo vincula con el documento emisor, el método y la URL de destino, y lo consume una sola vez. La página lo entrega en el cuerpo del POST. Para un GET se usa una redirección 303 y se entrega el destino original con el identificador reservado por el navegador. Para un formulario POST se retira el campo técnico antes de enviar a Django el cuerpo del formulario.

Django valida la credencial de pestaña contra la cookie de sesión y el arranque vigente. Las vistas privadas mantienen sus permisos y comprobaciones de CSRF. La referencia visible de sesión sigue siendo un indicador de identidad. Para la actualización del trabajador, `sessionStorage` guarda únicamente la marca de versión. Los comprobantes permanecen en memoria y en el cuerpo de un envío mientras se consumen. El trabajador devuelve una respuesta temporal para fallos de navegación y deja que los módulos financieros apliquen sus reglas de reintento cuando falla una escritura.

Una apertura manual, una pestaña duplicada o una restauración que se presenta como documento nuevo necesita autenticarse. Las recargas o los recorridos de historial que reutilizan un documento válido pueden conservar la sesión. Cuando el navegador vuelve a cargar un documento sin exponer un identificador de origen, la aplicación requiere autenticación. La misma restricción aplica a una recarga forzada que omite el trabajador. La sesión puede seguir vigente al regresar desde otra aplicación si el navegador conserva el documento y Django valida la cuenta y el arranque. El sistema usa eventos de la página para comprobarlo.

## Notificaciones, soporte y operaciones

La campana y el Centro de notificaciones validan las rutas y conservan el contrato de lectura explícita. Con un aviso sin URL válida o con un registro eliminado, la campana abre su entrada en el centro y el centro indica «Sin destino disponible». Los permisos de la vista de destino siguen aplicándose. El contador y la coordinación entre pestañas se mantienen mediante la lectura autorizada y eventos sin datos privados.

Con una operación pendiente, las consultas de historial, soporte o notificaciones se pueden abrir en un panel de lectura de la misma página. Cerrar el panel conserva los controles originales, incluidas las cantidades, los importes y los archivos seleccionados. Abrir la página completa solicita confirmación si quedan cambios sin guardar. El formulario de reporte conserva su diálogo contextual. Los intentos financieros enviados se conservan con sus claves originales mediante el mecanismo cifrado de recuperación. Consultar otra página no reenvía un intento.

## Compatibilidad de plataforma

- `FetchEvent.clientId` puede estar ausente en una navegación superior. El estándar distingue el documento de origen y el reservado. WebKit mantiene abierta la implementación de `replacesClientId`. [Especificación de Service Workers](https://www.w3.org/TR/service-workers/) · [WebKit 226638](https://bugs.webkit.org/show_bug.cgi?id=226638)
- WebKit incorporó `resultingClientId` alrededor de Safari 16. Si falta el identificador reservado o falla IndexedDB, el trabajador no asigna autorización a otro documento. Las operaciones cifradas siguen dependiendo de Web Crypto y Web Locks. [WebKit 190313](https://bugs.webkit.org/show_bug.cgi?id=190313) · [Safari 15.4](https://webkit.org/blog/12445/new-webkit-features-in-safari-15-4/)
- La composición de plazos usa `AbortController` cuando faltan `AbortSignal.any()` o `AbortSignal.timeout()`. El diálogo es nativo. La interfaz suspende las interacciones durante la revalidación, incluso cuando `inert` no está disponible. BroadcastChannel y Cookie Store se detectan antes de usarse. La verificación también se dispara al volver al foco, recuperar visibilidad o restaurar un documento desde BFCache. [Safari 18.4](https://webkit.org/blog/16574/webkit-features-in-safari-18-4/) · [Notas de Safari](https://developer.apple.com/documentation/safari-release-notes/)

## Aceptación después de un futuro despliegue

1. En un iPhone físico con Safari, iniciar sesión y recorrer Inicio, Productos, Caja, Fiados, Cotizaciones y POS. Repetir como administrador y vendedor.
2. En el POS, anotar un monto de prueba sin enviar y consultar soporte y notificaciones. Cerrar el panel y comprobar que el importe sigue en el formulario. Repetir con una línea de venta detallada.
3. Comprobar la campana desde Inicio y desde el POS. Revisar el acceso a la Mesa de ayuda y a Mis reportes según el perfil. Probar el botón Atrás y una actualización normal, anotando versión de iOS y resultado.
4. Alternar con otra aplicación y retomar la misma pestaña. Abrir una pestaña independiente, duplicar y restaurar una cerrada. Verificar qué recorridos exigen credenciales.
5. Hacer una consulta con una conexión interrumpida y comprobar que la interfaz conserva la separación entre sesión inválida y fallo temporal. Si se prueba una escritura de resultado incierto, usar una operación autorizada y comprobar su resultado antes de reintentar.
6. Repetir en una instalación que conserve el trabajador anterior para verificar la actualización automática. Playwright WebKit ejecuta el motor mediante un perfil emulado de iPhone. La aceptación en el dispositivo físico sigue pendiente.
