# STK-10E4D · Progreso y matriz

La política autorizada de sesión compartida continúa sobre `a93cf3bc680728a13f244479c076911e26186633` en `fix/stk-10e4d-sesion-navegacion-multiplataforma`. Los ensayos usan Django y datos sintéticos. El trabajador anterior se reproduce con el archivo exacto de `main` en `5a5d3e7b65103d9595964794437ec6452d639c12` y el archivo exacto de STK-10E4D en la revisión base. [Política y arquitectura](../funcionalidades/STK_10E4D_SESION_NAVEGACION_MULTIPLATAFORMA.md)

## Recorridos reproducibles

- `tests/browser/navegacion-stk10e4d.mjs` usa Django y SQLite temporal. Recorre los módulos de ambos perfiles, la campana desde Inicio y POS, el Centro, soporte, filtros, consultas con borrador, envío de cotización y descarga de PDF. Registra rutas, redirecciones, caché y errores de página.
- `tests/browser/estabilidad-stk10e4d.mjs` inicia Gunicorn con el comando de arranque de STOCKEX. Comprueba recarga, historial, pestañas, desconexión, logout compartido y reinicio del maestro. La prueba de retirada conserva un POS abierto con una confirmación de venta perdida. Comprueba el desregistro, el borrado de la base antigua, la conservación del cifrado y la recuperación explícita con la clave original.
- `tests/browser/sesiones-stk10c.mjs` comprueba la recuperación visual, los formularios de una identidad anterior, la rotación de CSRF, el rechazo de intentos financieros de otra cuenta y los permisos revocados.
- `STOCKEX_MOTORES`, `STOCKEX_DISPOSITIVO`, `STOCKEX_USUARIO`, `STOCKEX_CASO`, `CHROMIUM_PATH`, `EDGE_PATH`, `PLAYWRIGHT_MODULE` y `POS_CDN_LOCAL` permiten seleccionar motor, dispositivo, cuenta y dependencias locales en los recorridos correspondientes.

## Cambios en las pruebas de seguridad

La prueba de cookie sola ahora comprueba acceso autorizado a módulos, Admin y API con una cookie Django del arranque vigente. Las pruebas mantienen el rechazo de la cookie de otro arranque, la cuenta inactiva, la caducidad, el cambio de contraseña, la ausencia o invalidez de cookie y los permisos insuficientes. La referencia de un documento anterior no permite comprobar una sesión con otra identidad. Una cabecera antigua no concede acceso. Se comprueba también un JWT válido acompañado por una cookie web de otro arranque, además de las pruebas existentes de HMAC, CSRF, cuota, costos administrativos, fotografías y exportaciones.

Las pruebas de comprobantes del trabajador se sustituyeron por la retirada real de las dos versiones instaladas y la prueba del contrato de Django. La prueba de seguridad del navegador observa que los formularios suspendidos quedan bloqueados en la interfaz y que los datos anteriores son rechazados por CSRF y por la vinculación financiera a la cuenta. El contador de ventas confirma que un cambio de trabajador, abrir otra pestaña o recargar no vuelven a registrar una operación.

## Matriz de navegadores

Se probaron los perfiles administrador y vendedor con navegación de navegador, sin entregar cabeceras de autorización por pestaña al cliente. La recarga forzada se probó con las teclas del navegador en Chromium y Firefox. En los recorridos automatizados se usó la recarga del motor con la caché deshabilitada.

| Motor y dispositivo | Recarga e historial | Sesión compartida y trabajador anterior |
| --- | --- | --- |
| Chromium 156, escritorio | Recarga normal, sin caché, Atrás y Adelante | Pestañas simultáneas, logout compartido y retirada de las dos versiones. |
| Chromium 156, Android emulado | Recarga normal, sin caché, Atrás y Adelante | Pestañas simultáneas, logout compartido y retirada de las dos versiones. |
| Firefox 159, escritorio | F5, Ctrl+R, Ctrl+Mayús+R, Atrás y Adelante | Pestañas simultáneas, logout compartido y retirada de las dos versiones. |
| WebKit 27.2, escritorio | Recarga normal, sin caché, Atrás y Adelante | Pestañas simultáneas, logout compartido y retirada de las dos versiones. |
| WebKit 27.2, iPhone 13 emulado | Recarga normal, sin caché, Atrás y Adelante | Pestañas simultáneas, logout compartido y retirada de las dos versiones. |
| Microsoft Edge 158, escritorio | Recarga normal, sin caché, Atrás y Adelante | Pestañas simultáneas, logout compartido y retirada de las dos versiones. |

Las pruebas de Chromium con interfaz también usaron la duplicación nativa y Ctrl+Mayús+T para reabrir una pestaña. El modo `STOCKEX_BROWSER_NATIVE=1` de `tests/browser/complemento-stk10d1b.mjs` ejecuta esos controles con una ventana X11 y `xdotool`. Se simularon ocho horas con una sesión todavía vigente en Django. Se recicló un proceso hijo de Gunicorn y se comprobó acceso desde los dos procesos del maestro. El reinicio completo exigió login y permitió recuperar una venta incierta con su clave original.

Los recorridos de módulos incluyeron notificaciones desde Inicio y POS, soporte, el filtro GET de Fiados, el guardado de una cotización y la descarga de PDF. El administrador recorrió además los módulos de gestión, exportación, auditoría y mantenimiento. El panel contextual mantuvo el importe y las líneas del POS. En Firefox, el formulario y el PDF se verificaron en un recorrido dirigido para ambos perfiles.

## Suites

| Suite | Resultado |
| --- | --- |
| SQLite completa y repetición dirigida | 601 aprobadas, 17 omitidas. |
| PostgreSQL 15.20 completa y repetición dirigida | 617 aprobadas, 1 omitida. |
| Apps Script simulado | 13 aprobadas. |
| Django check, migraciones, Flake8, Black, sintaxis JavaScript y espacios de Git | Aprobados. Flake8 y Black usan la línea base del repositorio. |

Las dos ejecuciones completas detectaron una prueba de correo que todavía exigía autorización de pestaña. La prueba se actualizó para verificar acceso denegado con CSRF válido y sin cookie de sesión, y aprobó la repetición dirigida en ambos motores. PostgreSQL volvió a informar dos conexiones activas al retirar la base temporal, la advertencia observada en la prueba de concurrencia de soporte del complemento anterior.

Las pruebas pendientes en dispositivos físicos están descritas en la documentación funcional. El perfil de iPhone corresponde a WebKit en Linux y usa el dispositivo emulado por Playwright.
