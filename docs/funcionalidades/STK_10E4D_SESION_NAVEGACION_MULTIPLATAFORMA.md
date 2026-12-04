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

## Complemento de estabilidad y recarga

El complemento parte del commit publicado `2f58a8f6f3c253ef0f486b4745f1801243a82b17`. La acción **Cuenta → Actualizar página** pide un comprobante al trabajador para abrir por GET la URL vigente, incluidos sus filtros. Cuando hay cambios sin guardar, pide confirmación y permite cancelar. Los intentos financieros con resultado incierto se recuperan con la clave original y requieren una acción explícita de reintento. Caja, el historial de ventas, el detalle de Fiados e Inteligencia comercial conservan sus controles propios de actualización cuando están disponibles.

La primera interacción usa el traspaso explícito mientras se comprueba la capacidad de navegación nativa. Un cambio de controlador o de visibilidad invalida la preparación en curso. El trabajador comprueba que todos los identificadores de origen disponibles coincidan con el emisor. Cuando faltan, exige el comprobante efímero y la coincidencia del referente con la URL del emisor. El referente sólo identifica la URL y funciona como comprobación adicional. Un documento ajeno carece de acceso al comprobante durante el flujo normal. Un comprobante ausente, caducado, consumido o perteneciente a otro método o destino se rechaza.

Firefox y WebKit pueden informar el tipo de recarga o historial y asignar un identificador al nuevo documento sin aportar el identificador del anterior. Los indicadores de recarga y de historial describen la operación del navegador. Para decidir si el documento anterior tenía autorización hace falta un vínculo adicional. Los navegadores pueden copiar estados de historial y almacenamiento de una pestaña auxiliar. Su conservación por sí sola resulta insuficiente para autorizar. La recarga nativa se mantiene con su comportamiento verificado. Cualquier concesión para admitirla sin vínculo de origen queda pendiente de aprobación expresa del propietario. [Especificación de Service Workers](https://www.w3.org/TR/service-workers/) · [Gecko, implementación del evento](https://searchfox.org/firefox-main/source/dom/serviceworkers/ServiceWorkerOp.cpp) · [WebKit 226638](https://bugs.webkit.org/show_bug.cgi?id=226638) · [Estándar HTML, almacenamiento de sesión](https://html.spec.whatwg.org/multipage/webstorage.html)

## Notificaciones, soporte y operaciones

La campana y el Centro de notificaciones validan las rutas y conservan el contrato de lectura explícita. Con un aviso sin URL válida o con un registro eliminado, la campana abre su entrada en el centro y el centro indica «Sin destino disponible». Los permisos de la vista de destino siguen aplicándose. El contador y la coordinación entre pestañas se mantienen mediante la lectura autorizada y eventos sin datos privados.

Con una operación pendiente, las consultas de historial, soporte o notificaciones se pueden abrir en un panel de lectura de la misma página. Cerrar el panel conserva los controles originales, incluidas las cantidades, los importes y los archivos seleccionados. Abrir la página completa solicita confirmación si quedan cambios sin guardar. El formulario de reporte conserva su diálogo contextual. Los intentos financieros enviados se conservan con sus claves originales mediante el mecanismo cifrado de recuperación. Consultar otra página no reenvía un intento.

El panel interpreta la respuesta en una plantilla inerte y reconstruye el contenido con texto y etiquetas permitidas. Los formularios, recursos automáticos y atributos de comportamiento quedan fuera. Los enlaces de vistas GET revisadas se recrean como botones que actualizan la consulta dentro del panel. Los demás enlaces se muestran como texto. Las vistas de origen siguen aplicando sus permisos y la lectura de una notificación requiere la acción prevista en el centro.

## Compatibilidad de plataforma

- `FetchEvent.clientId` puede estar ausente en una navegación superior. El estándar distingue el documento de origen y el reservado. WebKit mantiene abierta la implementación de `replacesClientId`. [Especificación de Service Workers](https://www.w3.org/TR/service-workers/) · [WebKit 226638](https://bugs.webkit.org/show_bug.cgi?id=226638)
- WebKit incorporó `resultingClientId` alrededor de Safari 16. Si falta el identificador reservado o falla IndexedDB, el trabajador no asigna autorización a otro documento. Las operaciones cifradas siguen dependiendo de Web Crypto y Web Locks. [WebKit 190313](https://bugs.webkit.org/show_bug.cgi?id=190313) · [Safari 15.4](https://webkit.org/blog/12445/new-webkit-features-in-safari-15-4/)
- La composición de plazos usa `AbortController` cuando faltan `AbortSignal.any()` o `AbortSignal.timeout()`. El diálogo es nativo. La interfaz suspende las interacciones durante la revalidación, incluso cuando `inert` no está disponible. BroadcastChannel y Cookie Store se detectan antes de usarse. La verificación también se dispara al volver al foco, recuperar visibilidad o restaurar un documento desde BFCache. [Safari 18.4](https://webkit.org/blog/16574/webkit-features-in-safari-18-4/) · [Notas de Safari](https://developer.apple.com/documentation/safari-release-notes/)

## Aceptación después de un futuro despliegue

1. En un iPhone físico con Safari, iniciar sesión y recorrer Inicio, Productos, Caja, Fiados, Cotizaciones y POS. Repetir como administrador y vendedor.
2. En el POS, anotar un monto de prueba sin enviar y consultar soporte y notificaciones. Cerrar el panel y comprobar que el importe sigue en el formulario. Repetir con una línea de venta detallada.
3. Comprobar la campana desde Inicio y desde el POS. Revisar el acceso a la Mesa de ayuda y a Mis reportes según el perfil. Comparar **Cuenta → Actualizar página**, la recarga nativa, Atrás y Adelante. Anotar la versión de iOS y el resultado de cada caso.
4. Alternar con otra aplicación y retomar la misma pestaña. Abrir una pestaña independiente, duplicar y restaurar una cerrada. Verificar qué recorridos exigen credenciales.
5. Hacer una consulta con una conexión interrumpida y comprobar que la interfaz conserva la separación entre sesión inválida y fallo temporal. Si se prueba una escritura de resultado incierto, usar una operación autorizada y comprobar su resultado antes de reintentar.
6. Repetir en una instalación que conserve el trabajador anterior para verificar la actualización automática. Playwright WebKit ejecuta el motor mediante un perfil emulado de iPhone. La aceptación en el dispositivo físico sigue pendiente.
