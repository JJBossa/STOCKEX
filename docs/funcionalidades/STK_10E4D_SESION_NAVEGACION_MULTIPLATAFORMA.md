# STK-10E4D · Sesión y navegación multiplataforma

El propietario autorizó que todas las pestañas del mismo navegador compartan una sesión web. El cambio continúa en `fix/stk-10e4d-sesion-navegacion-multiplataforma` sobre `a93cf3bc680728a13f244479c076911e26186633`. [Matriz y resultados](../calidad/STK_10E4D_PROGRESO.md)

## Política de sesión

La cookie HttpOnly de Django autoriza las vistas web según los permisos de la cuenta. Una sesión válida se conserva al navegar, actualizar con los controles del navegador, usar Atrás y Adelante, abrir o duplicar una pestaña, o cerrar una pestaña y abrir otra. También se conserva al volver al navegador y mientras Django considere vigente la sesión. No se agrega un plazo de inactividad ni se cambia la vigencia máxima de Django.

Cerrar sesión invalida la sesión compartida. Se requiere volver a entrar si falta la sesión, caduca, se desactiva la cuenta, cambia la contraseña y Django revoca la sesión, o se reinicia completamente el servicio. Se mantiene `SESSION_EXPIRE_AT_BROWSER_CLOSE=True`. Algunos navegadores restauran cookies de sesión al recuperar una ventana anterior. El propietario acepta que la sesión se restaure en ese caso si Django todavía la considera válida.

## Validación y revalidación

`python -m control_stock.arranque_web` genera `STOCKEX_WEB_BOOT_ID` para el arranque completo de Gunicorn. Login guarda esa referencia en la sesión. `CachePrivadaWeb` comprueba la cuenta y el arranque antes de que las vistas o Django REST Framework usen la sesión. El reemplazo de un proceso hijo de Gunicorn conserva el identificador del maestro.

Se mantienen CSRF, la cuota persistente de login, los permisos de Django y el aislamiento por vendedor. Las vistas privadas, Django Admin, la autenticación de sesión de la API, las exportaciones y los archivos privados se rigen por la sesión vigente y sus permisos. Las respuestas privadas conservan `Cache-Control: no-store`. JWT y los correos HMAC conservan su autenticación independiente.

La referencia visible de sesión ya existente permite saber si un documento contiene la identidad vigente. El servidor exige la sesión Django para compararla. Al recuperar el foco, la visibilidad o un documento del historial, la aplicación comprueba la sesión en `/sesion/vigente/`. La pantalla se oculta cuando podría contener información de otra sesión. Un aviso de cambio de cookie oculta el documento de inmediato y deja que una navegación en curso siga la redirección de Django. Un fallo de conectividad ofrece reintento y permite recuperar la misma vista. La comprobación se dispara por eventos de la página.

## Retirada del trabajador anterior

Antes, el trabajador de servicio guardaba en IndexedDB una autorización individual por documento. Dependía de los identificadores de `FetchEvent` para vincular documentos, o de un comprobante de transferencia con un POST intermedio. Firefox y WebKit podían recrear el documento sin el identificador de origen durante una recarga normal o un recorrido de historial. Django recibía la cookie y pedía nuevas credenciales por falta de la autorización individual.

La ruta estable `/stockex-sesion-worker.js` sirve una versión de retirada con `no-store`. La aplicación pide actualizar el registro existente solo si coincide la URL del script y su alcance raíz. La actualización reclama los documentos abiertos, retira el registro y solicita borrar exclusivamente la base IndexedDB `stockex-pestanas`. El cliente también elimina la marca de revisión del antiguo mecanismo de navegación. La versión de retirada no intercepta peticiones ni recarga páginas. Si un documento antiguo aún consulta el modo de navegación, recibe la señal para volver a utilizar sus enlaces y formularios nativos. Las instalaciones nuevas no registran un trabajador de sesión. El navegador termina de liberar el controlador de transición cuando salen los documentos que aún controla.

Se retiran `X-Stockex-Tab` como requisito, el protocolo de comprobantes, `/sesion/navegar/` y `navegacion-sesion.js`. El login vuelve a responder con una redirección Django. Los enlaces y formularios usan los mecanismos HTML y las vistas que cambian de página por código usan `location.assign` o `location.replace`. Se retira el botón general de recarga y las vistas conservan sus controles de actualización propios.

## Notificaciones, soporte y operaciones pendientes

La campana y el Centro validan el destino, abren en la misma pestaña y marcan como leído por acción explícita. El Centro identifica los destinos ausentes. Los permisos y contadores se conservan.

Con un borrador abierto, el panel contextual de soporte, notificaciones o historial reconstruye solo contenido de lectura. Cerrar el panel conserva el carrito, los importes y el formulario. Abrir la página completa solicita confirmación cuando corresponde.

La retirada del trabajador deja intactos el almacenamiento cifrado de recuperación, Web Locks, las claves de idempotencia y las preferencias. Una recarga o un cambio de pestaña puede mostrar un intento pendiente. Resolverlo requiere una acción explícita que usa la clave original. Se mantienen las transacciones, los bloqueos de concurrencia, la validación de caja, la conciliación de fiados, los costos históricos, las anulaciones y la auditoría.

## Aceptación física pendiente

En Safari de un iPhone físico queda por comprobar la recarga desde los controles de Safari, el historial, la duplicación y restauración de pestañas, la interrupción de red y el regreso desde otra aplicación. El recorrido incluye ambos perfiles, un importe de POS sin enviar y una instalación que conserve el trabajador anterior. Las pruebas de WebKit con perfil de iPhone se ejecutaron en un entorno emulado.
