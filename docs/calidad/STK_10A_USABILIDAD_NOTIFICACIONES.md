# STK-10A — Usabilidad y retroalimentación

## Incidencia de importación

Se reprodujo la jornada con Chromium a 390 px sobre `7995768`, Django real y SQLite desechable. La cuenta administradora cargó el Excel sintético, revisó la vista previa, volvió a elegir el archivo y confirmó. Django guardó el SKU con stock cero y devolvió un HTTP 200 de la misma vista POST. «Importación completada» sí apareció a 147 px del borde superior como un título pequeño dentro de una tarjeta genérica. El formulario para volver a cargar un archivo seguía debajo. El enlace «Volver al catálogo» resolvía a `/`, que lleva al inicio administrativo. La ausencia total de texto reportada por el propietario quedó sin reproducir.

El POST confirmado guarda los conteos del servicio en un comprobante de sesión. La vista nativa redirige mediante HTTP 303 y la vista mejorada con JavaScript abre la misma página GET. El encabezado «Importación completada», la confirmación y «Ver productos» aparecen antes del resumen. El formulario queda en una ruta independiente. Recargar el comprobante o regresar desde el catálogo solo repite el GET. El resumen cuenta las filas procesadas, los productos creados, actualizados y sin cambios, las filas con precio de $1 y los productos sin categoría. La vista previa de un archivo rechazado cuenta filas distintas con errores y conserva su detalle. El servicio aplica el lote completo o lo rechaza.

La confirmación mejorada deshabilita los controles durante la solicitud y presenta la respuesta de Django antes de mostrar éxito. Un rechazo confirmado explica cómo corregirlo. Si la conexión pierde la respuesta o pasan dos minutos sin respuesta, se muestra «Resultado por verificar» con la salida a Productos para buscar los SKU. Se verificó el caso en que el servidor ya había guardado y el navegador perdió la respuesta. El estado incierto bloquea el reenvío desde esa pantalla. El catálogo permite comprobar los SKU activos y sus precios. La confirmación explícita, la firma de la vista previa, el tratamiento por SKU, el stock inicial, las categorías y las advertencias de STK-02 se conservan.

## Matriz

`H` identifica hallazgos y permite contar cada problema una sola vez. «Código base» indica evidencia verificable en la implementación anterior. «Chromium» indica un recorrido ejecutado con Django y datos sintéticos. Las filas de control describen mecanismos conservados o cobertura pendiente.

| Módulo | Pantalla y acción | Retroalimentación esperada | Comportamiento anterior e incidencia | Prioridad | Corrección | Prueba y resultado | Pendiente |
|---|---|---|---|---|---|---|---|
| Productos | Importar Excel, confirmar | Resultado visible con conteos | H1. Título pequeño dentro de una tarjeta genérica y formulario nuevo debajo | P1 | Encabezado, aviso y comprobante GET dedicado | Chromium base y final. Conteos 3 procesadas, 1 creación, 1 actualización, 1 sin cambios. Estado de base confirmado | Confirmar con el propietario la situación original |
| Productos | Importar Excel, volver | Salida directa a Productos | H2. «Volver al catálogo» llevaba al inicio | P1 | «Ver productos» apunta a `/productos/` | Chromium. Se encontró el SKU creado y Atrás conservó el comprobante | — |
| Productos | Importar Excel, enviar y recargar | Mostrar actividad y evitar reenvíos | H3. Confirmar seguía habilitado y el resultado dependía del POST | P1 | Bloqueo durante el envío y comprobante que admite recarga | Chromium. Envío retenido, botón deshabilitado, una única confirmación, recarga y regreso sin escritura | — |
| Productos | Importar Excel, pérdida de red | Distinguir incertidumbre y confirmar por SKU | H4. El formulario nativo dependía de la pantalla de error del navegador | P1 | Aviso de verificación y enlace al catálogo | Chromium. Se perdió la respuesta después de un POST real. El SKU se guardó una sola vez | STK-10B, recuperación durable entre sesiones y concurrencia |
| Productos | Importar Excel, advertencias y rechazo | Separar advertencia y archivo rechazado | Se listaban errores y advertencias dentro del resumen | P2 | Resultado de éxito con advertencia diferenciada, conteo de filas inválidas y error de archivo claro | Chromium. Precio de $1 y sin categoría visibles. Precio inválido y formato rechazados sin escritura | — |
| Productos | Crear, editar y eliminar | Confirmación única, errores por campo y consecuencias | H5. Render doble de mensajes en formularios de producto y copias. H6. Validaciones difíciles de localizar en formularios de producto | P1/P2 | Alertas de base, resumen con enlaces a campos e identificación del error. Estado de guardado y eliminación | Chromium. Creación, edición, SKU duplicado, datos preservados y vínculo al error. Revisión de código en eliminación | Repetir eliminación de catálogo en aceptación comercial |
| Productos | Exportar, imprimir, búsqueda y fichas | Encontrar acciones y distinguir ausencia de resultados de error | Catálogo ofrece salida de exportación e impresión. El buscador diferencia resultados vacíos y error de carga | — | Se conservan los flujos | Chromium. Búsqueda por nombre/SKU, búsqueda vacía, detalle y apertura de las pantallas de impresión | Salida de impresora física y revisión de todos los formatos |
| Categorías | Crear, editar, borrar | Indicar error de guardado y recuperar una consulta | H7. El modal no presentaba las validaciones de Django y descartaba cambios. La consulta AJAX usaba un diálogo nativo genérico en caso de fallo | P1 | Modal con campos ligados al formulario y avisos en la página. Estado de carga y botón restablecido | Chromium. Error de red, reintento, nombre duplicado, valor conservado y creación confirmada | Prueba de eliminación de categoría con productos en aceptación |
| Autenticación y cuenta | Login, logout, sesión y permisos | Mensajes de credenciales y acceso claros | H8. El 403 de páginas HTML usaba la respuesta genérica de Django | P1 | Página en español con enlace a Inicio. Importación identifica la redirección de sesión vencida | Chromium. Credenciales erróneas, acceso correcto, denegación y lectura sin JS. POS y caja cubren sesión vencida | STK-10C, gestión de identidad y cierre de sesión entre pestañas |
| Usuarios | Crear, editar, activar/desactivar, contraseña, preferencias | Conservar datos válidos y orientar al campo | H9. Mensajes generales y pérdida de campos de alta/edición tras error | P1 | Campos asociados, resumen y procesamiento. Contraseñas vacías al devolver el formulario | Chromium. Usuario con contraseñas distintas, corrección y alta. Django cubre permisos, desactivación y preferencias | STK-10C, revisión de permisos. El alta operativa asigna Vendedor |
| Punto de venta | Rápida, detallada, lector, carrito, efectivo, tarjeta, transferencia y fiado | Estado del intento, total confirmado y vía de recuperación | El POS ya distinguía éxito, precio cambiado, sesión de caja y resultado incierto | — | Se conserva el flujo y el foco de trabajo | Chromium. Venta rápida/detallada, cobro y vuelto, ajustes de precio, doble envío, recuperación, caja cerrada y respuesta perdida | Lector físico y pruebas con operadores |
| Historial y anulaciones | Filtrar, comprobante, anular | Rango inválido, estado vacío, resultado de anulación | Vista parcial, filtro validado, historial de anulación y recuperación existentes | — | Se conserva el flujo | Chromium. Filtros y detalle, operación nueva, teclado, anulación, CSRF, doble envío y recuperación | — |
| Caja | Apertura, ingreso/retiro, cierre, supervisión e historial | Diferenciar progreso de éxito y conservar el resultado confirmado | H10. «Consultando el resultado» se pintaba como éxito también durante la solicitud. El detalle del cierre carecía de confirmación explícita | P2 | Etiqueta según la operación, color de éxito tras validación y aviso en comprobante. El correo se muestra aparte | Chromium. Apertura, movimientos, diferencias, cierre y recuperación con claves existentes. Navegación a supervisión e historial | — |
| Clientes | Alta, edición, validación, coincidencias, consolidación y desactivación | Conservar datos válidos y mostrar la ficha principal | H11. La edición devolvía la ficha de base tras un rechazo y listaba los errores lejos del campo | P1 | Reexhibe el envío rechazado, muestra errores cerca del campo y agrega estados de envío. Conserva la confirmación de consolidación | Chromium. Alta rápida, coincidencias y consolidación. Django. Límites, identidad y permisos | STK-10B, validación del dígito verificador en la administración |
| Fiados y abonos | Elegir titular, registrar, rechazar, conciliar y recuperar | Mostrar saldo confirmado y preservar identidad y clave | Abonos y POS ya confirmaban contra servidor y protegían cuentas inconsistentes | — | Se conserva el flujo | Chromium. Fiado rápido/detallado, límite excedido, pagos parciales y completos, recuperación y reanudación | STK-10D, jornada comercial con usuarios |
| Panel administrativo | Inicio, estadísticas, comparaciones y rangos | Diferenciar error de consulta y período sin ventas | El servidor distinguía filtros inválidos, falta de datos y error de base | — | Se conserva el flujo | Chromium. Estadísticas, filtros, importes y reflujo. Django. Excepción de base y HTTP 503 | — |
| Mantenimiento | Individual, múltiple, eliminaciones, bloqueos y dependencias | Advertencias y comprobante persistente | El flujo ya requería confirmación y estaba limitado a datos de prueba | — | Rótulo de procesamiento y comprobante con el aviso común | Chromium. Selección, bloqueos, dependencias, eliminación y reenvío idempotente. Django cubre la función deshabilitada | — |
| Correos | Cierre, estados y recuperación | Distinguir pendiente, procesamiento, enviado, fallo e incertidumbre | El cierre y el correo ya tenían estados distintos | — | Rótulos de procesamiento al gestionar un reintento o una confirmación | Chromium. Vista y conciliación autorizada. Apps Script. 8 simulaciones | Prueba de proveedor fuera de esta etapa |
| Ayuda y navegación | Acceso desde Inicio y menú, acciones siguientes | Ayuda contextual, enlaces y salidas | La ayuda administrativa y operativa estaba en sus respectivos inicios | — | Se conserva el flujo y se corrigen las salidas de importación y 403 | Chromium. Inicio, catálogo, navegación principal, temas y vistas secundarias | STK-10D, observación con usuarios |
| Copias de seguridad | Listar, crear, descargar y borrar | Mostrar una confirmación legible y una salida ante error | H5. Avisos renderizados dos veces. H12. El texto de la excepción se podía interpolar en fallos de copia o imagen | P2 | Un render en base, texto recuperable y detalle de excepción en el registro del servidor | Chromium. Apertura de Copias. Código revisado en las ramas de excepción | Ejecutar las acciones de archivo en aceptación aislada |
| Secundarios y compatibilidad | Cotizaciones, facturas/proveedores, stock/ajustes, almacenes/compras, devoluciones, cuentas históricas, búsquedas/favoritos, notificaciones, exportación avanzada, auditoría y reportes | Navegación, estados vacíos y permisos claros | Las pantallas conservan accesos secundarios y operaciones suspendidas por diseño | — | Revisión de inventario y llegada a las pantallas de listado | Chromium. Carga de las pantallas enumeradas con datos sintéticos. Rutas de escritura y API revisadas en código | STK-10D, recorrido de escrituras secundarias y permisos de cada acción |

## Inventario técnico

- Las rutas HTML operativas, de vendedor y administrativas están en [inventario/urls.py](../../inventario/urls.py). Se visitaron 35 pantallas de inicio, operación y accesos secundarios mediante Chromium con cuenta de administrador, además de los recorridos autenticados por rol. Las rutas de documentación REST y Django Admin se inventariaron en [control_stock/urls.py](../../control_stock/urls.py) e [inventario/api_urls.py](../../inventario/api_urls.py).
- Escritura HTML con POST y avisos Django en alta/edición de producto, categoría, usuario y cliente, personalización, copias, consolidación y mantenimiento. Operaciones destructivas revisadas en catálogo, usuarios, clientes, historial y limpieza. Diferencias de significado entre desactivar una cuenta, anular una venta y borrar datos de prueba.
- Solicitudes del navegador revisadas en catálogo y búsquedas, categorías, inventario, POS y alta rápida, filtros de historial, anulación, caja, fiados y abonos. El correo de cierre usa sus endpoints de integración independientes. Las rutas antiguas suspendidas de escritura financiera conservan el rechazo existente.
- Se cotejaron diálogos, redirecciones por POST, avisos persistentes, estados vacíos y respuestas de acceso. Las capturas corresponden a la ejecución local con datos sintéticos.

## Avisos y accesibilidad

Los mensajes de Django y los avisos HTML/JavaScript nuevos comparten la plantilla Bootstrap [aviso.html](../../templates/retroalimentacion/aviso.html). Éxito, error, advertencia, información y procesamiento combinan texto e iconos decorativos. Éxito, información y procesamiento usan `role=status`. Errores y advertencias usan `role=alert`. Los avisos rutinarios de Django se consumen en la respuesta y permanecen visibles hasta el cierre manual o la navegación. Los errores locales y advertencias de resultados importantes permanecen en su pantalla. El comprobante de Excel queda disponible con su URL mientras sea el más reciente de la sesión. Los comprobantes financieros existentes se conservan en sus rutas de detalle.

Los botones HTML seleccionados cambian de texto al enviar y rechazan un segundo envío. La confirmación Excel usa un aviso anunciado y protege controles mientras responde el servidor. Los formularios de producto y usuario enlazan del resumen al campo y exponen el estado inválido mediante `aria-invalid` y `aria-describedby`. El POS conserva su manejo de foco. Las pruebas usan el tema claro y oscuro, alto contraste, teclado y movimiento reducido. El rango comprobado incluye 320, 390, 768 y 1366 px para el comprobante. El ensayo con lector de pantalla y usuarios se deriva a STK-10D.

## Rendimiento

Se comparó el árbol `7995768` con la rama en Chromium 156, Django 5.2.19 y SQLite sintética con 531 productos. Se abrieron las tres pantallas autenticadas a 1366 px y se midió la mediana de seis navegaciones después de dos de calentamiento. Se usaron los mismos recursos de Bootstrap con sus verificaciones de integridad y se contaron las solicitudes del navegador durante cada navegación. HTML sin comprimir y tiempos en milisegundos.

| Pantalla | Solicitudes base → rama | Bytes HTML base → rama | Mediana DOM listo base → rama | TTFB base → rama |
|---|---:|---:|---:|---:|
| POS inicial | 15 → 15 | 27.027 → 27.027 | 662,4 → 496,6 | 94,4 → 79,6 |
| Inicio vendedor | 15 → 15 | 14.821 → 14.821 | 633,1 → 655,2 | 133,4 → 182,8 |
| Inicio administrativo | 13 → 13 | 18.977 → 18.977 | 693,5 → 606,1 | 278,1 → 202,2 |

El aumento de 22,1 ms de DOM listo en Inicio vendedor coincide con una variación mayor de TTFB en un entorno compartido con pruebas en ejecución. El tráfico y el HTML son iguales. La medición sirve como comparación local y tiene variaciones por carga de CPU. El buscador del POS siguió realizando cero solicitudes por búsqueda o cambio de cantidad en su prueba existente.

`mejoras-ux.js` creció 1.182 bytes sin comprimir y 368 bytes con gzip. `caja.js` sumó 350 bytes sin comprimir y 102 con gzip. `importar-productos.js` pesa 3.208 bytes sin comprimir y 1.048 con gzip y solo se carga en la vista con confirmación disponible. CSS agregado, 0 bytes. El comprobante añade un GET después de la confirmación. Sin sondeo periódico.

## Derivaciones y límites

- **STK-10B.** Evaluar un comprobante durable para importaciones que sobreviva a la sesión y que soporte concurrencia y recuperación entre pestañas. El comprobante actual guarda los conteos completos y muestra hasta 20 filas de precio de $1. La vista previa conserva la lista completa. Revisar la validación de dígito verificador del RUT en alta y edición administrativas. El POS ya valida ese dato al crear una ficha rápida.
- **STK-10C.** Revisar el endurecimiento de login, la identidad y el cierre de sesión entre pestañas y la cobertura de permisos en las rutas secundarias. La rama ejercita accesos denegados y conserva los controles existentes.
- **STK-10D.** Validar con el propietario la sesión original, con operadores la jornada comercial, con lector de pantalla la lectura dinámica y con dispositivos reales el lector y las impresiones. Repetir las escrituras de módulos secundarios que se auditaron por código y por apertura de sus pantallas.
- **Entorno.** Chromium local, bases desechables y correos simulados. La auditoría documenta la cobertura que se pudo ejecutar para cada operación. Migraciones nuevas, cero.

## Validación

| Herramienta o conjunto | Resultado |
|---|---|
| SQLite en memoria | 418 aprobadas y 10 omitidas |
| SQLite en archivo | 418 aprobadas y 10 omitidas |
| PostgreSQL 15.20 | 427 aprobadas y 1 omitida |
| Apps Script | 8 simulaciones aprobadas |
| pip y Django | `pip check`, `manage.py check`, `makemigrations --check --dry-run`, `collectstatic` y `findstatic` aprobados |
| Lint existente | Flake8 y Black aprobados. Se eliminaron 3 entradas históricas de Flake8 y 6 de Black |
| Chromium 156 | Django real, datos sintéticos y hojas de estilo con integridad. Resultados por flujo en la matriz y en los recorridos siguientes |

Los recorridos obligatorios se cubren entre [usabilidad-notificaciones.mjs](../../tests/browser/usabilidad-notificaciones.mjs), [punto-venta.mjs](../../tests/browser/punto-venta.mjs), [caja.mjs](../../tests/browser/caja.mjs), [anulacion-venta.mjs](../../tests/browser/anulacion-venta.mjs) y [limpieza-financiera.mjs](../../tests/browser/limpieza-financiera.mjs). También se ejecutaron `usabilidad-login.mjs`, `experiencia-vendedor.mjs`, `historial-ventas.mjs` y `estadisticas-administrativas.mjs`. `identidad-visual.mjs` pasó después de actualizar la aserción exacta de navegación para incluir Caja y Fiados, enlaces observados en Chromium tanto en la base como en la rama. El contraste calculado de las alertas de resultado fue al menos 4,5:1 en claro, oscuro y con alto contraste, que se activó mediante teclado. Las pruebas de caja y POS también se ejecutaron a 1920 px.

Para repetir la regresión de Excel, usa Python del proyecto y ejecuta `CHROMIUM_PATH=/ruta/chromium node tests/browser/usabilidad-notificaciones.mjs` con Playwright disponible. `PLAYWRIGHT_MODULE` permite apuntar a un Playwright ya instalado, `POS_CDN_LOCAL` a copias exactas del CDN y `STOCKEX_CAPTURAS` a una ruta de salida. El script prepara y retira su propia SQLite sintética. Las pruebas de caja usan destinatarios de ejemplo y simulan las transiciones del proveedor.

Las tres configuraciones Django se ejecutaron con el hash habitual. Se repitieron sobre la rama final con un hash rápido configurado únicamente en un archivo temporal de pruebas para reducir el tiempo de ejecución. Los recorridos de Chromium usaron el hash habitual.

## Capturas

| Captura | Recorrido |
|---|---|
| [00 · Pantalla original a 390 px](stk_10a_capturas/00-base-importacion-movil.png) | Resultado en el POST y formulario debajo |
| [01 · Importación completada](stk_10a_capturas/01-importacion-completada.png) | Comprobante con tres filas y acción al catálogo |
| [02 · Importación con advertencias](stk_10a_capturas/02-importacion-advertencias.png) | Precio de $1, producto sin categoría y detalle de fila |
| [03 · Formulario con errores](stk_10a_capturas/03-formulario-con-errores.png) | SKU duplicado, resumen y datos preservados |
| [04 · Producto creado](stk_10a_capturas/04-producto-creado.png) | Confirmación de la creación desde el mensaje Django |
| [05 · Búsqueda sin resultados](stk_10a_capturas/05-busqueda-sin-resultados.png) | Catálogo con un filtro sin coincidencias |
| [06 · Móvil en tema oscuro](stk_10a_capturas/06-importacion-movil-oscura.png) | Comprobante y advertencia a 390 px |
| [07 · Cierre de caja](stk_10a_capturas/07-comprobante-cierre.png) | Importe confirmado, diferencia y estado independiente del correo |
