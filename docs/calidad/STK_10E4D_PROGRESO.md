# STK-10E4D · Progreso y matriz

La revisión base fue `5a5d3e7b65103d9595964794437ec6452d639c12`. Se partió de un árbol limpio en `JJBossa/STOCKEX`. No se encontró la skill de inicio de STOCKEX ni una rama local o remota de STK-11B que se cruzara con la corrección. [Arquitectura y aceptación](../funcionalidades/STK_10E4D_SESION_NAVEGACION_MULTIPLATAFORMA.md)

## Auditoría

| Superficie | Revisión |
| --- | --- |
| Infraestructura de sesión | `inventario/sesion_web.py`, middleware, cookies de Django, arranque, login, trabajador, IndexedDB y revalidación del documento. |
| Navegación común | Plantillas base, grupos de ambos roles, plantillas de soporte y POS, enlaces tradicionales y dinámicos, filtros GET, formularios POST, historial, buscador y atajos. |
| API del navegador | Identificadores de FetchEvent, almacenamiento, Web Crypto, Web Locks, cancelación, diálogos, inert, eventos de la página, BroadcastChannel y Cookie Store. |
| Notificaciones | Campana, Centro, soporte administrativo y propio, stock, cuentas vencidas, compras, información general, permisos, contador, estados de lectura y destinos ausentes. |
| Operaciones | POS rápido y detallado, cotizaciones, caja, abonos y formularios de productos. Las consultas contextuales mantienen el formulario vivo. |
| Despliegue | Recursos con revisión actualizada, worker con URL estable y DB del navegador compatible. Los cambios no necesitan migraciones ni infraestructura nueva. |

## Verificación reproducible

`tests/browser/navegacion-stk10e4d.mjs` inicia Django con SQLite temporal y navega mediante interacción de navegador. Las variables `STOCKEX_MOTORES`, `CHROMIUM_PATH`, `PLAYWRIGHT_MODULE`, `POS_CDN_LOCAL` y `STOCKEX_CAPTURAS` permiten seleccionar motores, navegador o recursos locales y generar capturas. La ejecución estándar usa Chromium, Firefox y WebKit. El informe JSON por perfil registra rutas y estados sin valores de autorización.

## Matriz de navegación

Los números cuentan acciones de navegador consecutivas por perfil. Las capturas usan importes y datos sintéticos. Los perfiles móviles utilizaron toques reales mediante Playwright. Las consultas al panel mantuvieron el formulario de origen y la prueba verificó una pestaña independiente sin autorización.

| Motor y perfil de dispositivo | Administrador | Vendedor | Tema |
| --- | ---: | ---: | --- |
| Chromium 156, escritorio | 49 | 40 | Claro |
| Chromium 156, Pixel 7 | 49 | 40 | Oscuro |
| Firefox 159, escritorio | 48 | 40 | Claro |
| WebKit 27.2, escritorio | 49 | 40 | Claro |
| WebKit 27.2, iPhone 13 | 48 | 41 | Oscuro |
| Microsoft Edge, escritorio | 49 | 40 | Claro |

El recorrido común incluyó Inicio, Productos, Caja, Fiados, Cotizaciones, POS, Historial o Mis ventas, soporte, campana, Centro, Ver, atajo, filtro GET y trayectos repetidos. La versión final de la matriz añadió Favoritos. El recorrido administrativo también cubrió Inteligencia comercial, Categorías, Clientes, Usuarios, Almacenes, Movimientos, Ajustes, Proveedores, Facturas, Compras, Devoluciones, Reportes programados, Exportación avanzada, Auditoría y Mantenimiento. La ejecución con el usuario sintético superusuario incluyó Copias de seguridad. Los controles de permisos del vendedor se verificaron con las suites de sesión y soporte.

WebKit detectó una consulta de productos que el autocompletado global lanzaba desde el filtro de clientes de Fiados. Se acotó el autocompletado a los campos de búsqueda de productos que lo usan. La comprobación de navegador conserva el envío del filtro y verifica el destino.

### Capturas

- [Administrador en Chromium](stk_10e4d_capturas/chromium-escritorio-administrador-consulta.png)
- [Vendedor en Android emulado](stk_10e4d_capturas/chromium-android-vendedor-a-consulta.png)
- [Vendedor en Firefox](stk_10e4d_capturas/firefox-escritorio-vendedor-a-consulta.png)
- [Administrador en WebKit con perfil de iPhone](stk_10e4d_capturas/webkit-iphone-administrador-consulta.png)

## Seguridad y operaciones

| Verificación | Resultado |
| --- | --- |
| Cookie sola, otra cuenta, CSRF, autorización revocada, caché privada y suspensión de escrituras | Suite de Django y pruebas de navegador STK-10C. |
| Trabajador anterior y actualización | Chromium conservó la autorización después de actualizar el trabajador en el mismo origen. La repetición del comprobante de navegación devolvió 503. |
| Reinicio del servicio | Gunicorn arrancó con `control_stock.arranque_web`. Tras reiniciarlo, el mismo documento necesitó una autenticación nueva al abrir Caja. |
| Escritura con navegación y POST nativo | Firefox y WebKit crearon un cliente desde el formulario y siguieron la redirección de Django hasta el detalle. |
| POS y operaciones inciertas | La suite de POS verificó venta rápida y detallada, Ctrl+Enter, respuesta perdida después del registro, recuperación con la misma clave, aislamiento entre cuentas y reversión de cambios cancelados. |
| Mesa de ayuda y fotografías | La suite de soporte verificó envío y reintento idempotente, borrador del POS intacto, acceso a imágenes según cuenta y permisos tras reiniciar Django. |
| Notificaciones | Estado y contador, marcado explícito, destinos externos, registros inexistentes, tipos históricos y visibilidad por perfil. |
| Otras regresiones de negocio | Las suites SQLite y PostgreSQL cubrieron costo histórico, fiados, abonos, caja, cierre, anulaciones, cotizaciones, correo, exportaciones, Inteligencia comercial y limpieza autorizada. |

## Suites

| Suite | Resultado |
| --- | --- |
| SQLite completa | 598 aprobadas, 17 omitidas. |
| PostgreSQL 15.20 completa | 614 aprobadas, 1 omitida. Pytest informó dos conexiones activas al retirar la base de prueba. |
| SQLite dirigida después de los cambios finales de sesión y destinos | 12 aprobadas, 1 omitida. |
| PostgreSQL dirigida después de los cambios finales de sesión y destinos | 13 aprobadas. |
| Apps Script simulado | 13 aprobadas. |
| Django check, migraciones, Flake8, Black, sintaxis JavaScript y `git diff --check` | Aprobados. |

Las suites completas comenzaron antes de incorporar la prueba nueva de destinos históricos. Las suites dirigidas la ejecutaron con la versión final de la validación y de las pruebas de seguridad.

## Limitaciones de aceptación

La recarga normal desde el navegador llevó al login en Firefox y WebKit al recrear el documento sin un identificador de origen. La aplicación mantiene la exigencia de una autorización propia para esos casos. Si Atrás o Adelante requiere la misma clase de recarga, tiene la misma limitación. Las distinciones entre pestaña duplicada, restauración y documento conservado dependen de lo que expone el navegador. La verificación de suspensión de una aplicación móvil y la aceptación en Safari de iPhone físico quedan pendientes.

## Archivos de la corrección

- Autorización y recuperación de navegación en `inventario/sesion_web.py`, `inventario/urls.py`, `static/js/trabajador-sesion-web.js`, `static/js/navegacion-sesion.js`, `static/js/sesion-web.js` y `static/js/plazo-web.js`.
- Destinos y lectura en `inventario/views_notificaciones.py`, la campana superior, el Centro y `static/js/navegacion-superior.js`.
- Consultas y formularios pendientes en `static/js/consulta-operativa.js`, `static/js/mejoras-ux.js`, la plantilla base y las plantillas de navegación, POS, cotizaciones, caja y fiados. Los módulos con navegación programática comparten la función de navegación.
- Pruebas de Playwright y Django en `tests/browser/`, `tests/test_navegacion_stk10e4b.py` y `tests/test_seguridad_stk10c.py`.

## Complemento de estabilidad y recarga

El complemento continúa sobre `2f58a8f6f3c253ef0f486b4745f1801243a82b17`. Verifica la acción **Cuenta → Actualizar página**, filtros, borradores, reintentos financieros y las transiciones del trabajador. `tests/browser/estabilidad-stk10e4d.mjs` crea una base SQLite temporal, usa ambos perfiles sintéticos y ejecuta Django a través de Gunicorn. La referencia del trabajador anterior se obtiene de Git. `STOCKEX_MOTORES` y `STOCKEX_USUARIO` permiten aislar una combinación. `STOCKEX_HISTORIAL=0` permite repetir las otras verificaciones si el controlador del navegador falla durante la prueba de historial.

| Comprobación del código del complemento | Resultado |
| --- | --- |
| SQLite completa | 599 aprobadas, 17 omitidas. |
| PostgreSQL 15.20 completa | 615 aprobadas, 1 omitida y advertencia al retirar la base temporal. |
| Apps Script simulado | 13 aprobadas. |
| Pruebas Node del trabajador | 13 aprobadas. |
| Django check, migraciones, Flake8, Black, sintaxis JavaScript y espacios de Git | Aprobados. |

En PostgreSQL, el seguimiento de conexiones después de cada prueba localizó los dos procesos que permanecieron activos al ejecutar `test_doble_pulsacion_concurrente_en_postgresql`, una prueba existente de soporte. La ejecución aislada también aprobó y reprodujo por sí sola la advertencia con dos conexiones. Sus hilos llaman a `close_old_connections()`, que conserva las conexiones vigentes. Las pruebas nuevas usan Node o una base SQLite propia del navegador. El diagnóstico quedó acotado al entorno de pruebas.

| Motor | Actualización interna, ambos perfiles | Recarga nativa | Atrás y Adelante |
| --- | --- | --- | --- |
| Chromium 156 | Conservó Fiados y su filtro. | Productos, HTTP 200 en ambos perfiles. | Fiados y Caja, HTTP 200 en ambos perfiles. |
| Firefox 159 | Conservó Fiados y su filtro. | Login en ambos perfiles. | Login en ambos recorridos de historial. |
| WebKit 27.2 | Conservó Fiados y su filtro en escritorio y con el perfil de iPhone. | Login en ambos perfiles. | Atrás recuperó una página privada en escritorio. El controlador de Playwright falló durante Adelante. El par completo queda pendiente en ambos perfiles. |

Los tres motores completaron el clic con capacidad retenida, el doble clic con un solo comprobante, la interrupción de preparación por señales de visibilidad y de controlador, la actualización desde el trabajador anterior y el reinicio de Gunicorn. Cada perfil confirmó el acceso de soporte, el tratamiento de avisos históricos y sin destino, y la reapertura de una dirección privada en una pestaña independiente con retorno al login. El POS conservó el importe al cancelar y recuperó el intento incierto con la misma clave. El botón de actualización no produjo un envío de venta adicional. La consulta reconstruida dejó fuera un formulario, un recurso incrustado y atributos activos incluidos en una respuesta sintética.

Las pruebas del trabajador simularon caducidad, repetición, método o ruta incorrectos, otro documento, identificadores contradictorios, reinicio entre preparación y consumo y pérdida de red. La prueba de otro documento con identificadores ausentes usó un referente distinto del emisor. La duplicación y restauración desde los controles nativos quedaron pendientes. La prueba de reapertura automatizada verifica un documento independiente con la cookie de la misma sesión.

El comportamiento de recarga nativa en Firefox y WebKit queda sujeto a la protección estricta. Un cambio de ese requisito necesita aprobación del propietario. Safari en un iPhone físico, la suspensión al cambiar de aplicación y los casos de historial pendientes requieren comprobación en el dispositivo.
