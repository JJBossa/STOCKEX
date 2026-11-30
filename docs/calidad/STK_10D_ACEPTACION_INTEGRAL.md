# STK-10D · Aceptación integral de STOCKEX

## Base y alcance

El trabajo parte de `deee3a72342947f7af02090d98d3517e871c7591`, que incorpora la fusión de STK-10C en el PR 26 y el commit `0b33964`. La base usa la migración `0032_limite_autenticacion`. Los recorridos se ejecutaron sobre bases desechables y datos sintéticos. Los correos de cierre se probaron con la integración simulada.

## Navegación

General conserva Inicio y Estadísticas. Operaciones incorpora Cotizaciones junto al POS, Historial de ventas, Caja y Fiados y abonos. Gestión reúne Productos, Categorías, Clientes y Usuarios. Se incorporan tres grupos desplegables, Inventario, Gestión comercial y Administración avanzada. Gestión también se puede plegar. La sección activa abre su grupo y se identifica con `aria-current`. En escritorio, activar un grupo desde el lateral plegado expande el lateral. En móvil, el panel tiene desplazamiento propio y conserva el foco al cerrar.

El menú de cuenta reúne Notificaciones, Favoritos, ayuda, idioma, tamaño del texto, alto contraste y salida. Productos conserva Importar Excel, Historial de precios, etiquetas y lista de precios. El inicio de ambos roles ofrece acceso a Cotizaciones según permisos. Los permisos de cada vista se comprueban en Django.

| Módulo | Clasificación | Acceso y límite |
| --- | --- | --- |
| Facturas | Operativo con restricciones | Consulta, carga y borradores con permisos de modelo. La confirmación que cambiaba stock y precios queda suspendida. El borrado exige permiso explícito. |
| Proveedores | Operativo | Consulta, alta, edición y eliminación según los permisos correspondientes. |
| Órdenes de compra | Solo consulta | Consulta de órdenes y recepciones previas. El alta heredada y la recepción quedan suspendidas. Se corrigió el ordenamiento inválido del listado. |
| Almacenes | Operativo con restricciones | Permisos de almacenes y transferencias para cada vista o acción. Consulta y registro mantienen el comportamiento de inventario vigente. |
| Movimientos de stock | Operativo con restricciones | Lectura según permiso y registro administrativo según el permiso de alta existente. |
| Ajustes de inventario | Operativo con restricciones | Consulta, alta y aprobación según permisos. La aprobación y el rechazo siguen exigiendo POST y CSRF. |
| Devoluciones | Solo consulta | Historial y detalle con permiso. Alta, procesamiento y rechazo permanecen suspendidos. |
| Reportes programados | Operativo con restricciones | Consulta y mantenimiento de definiciones según permisos. El envío permanece suspendido. |
| Exportación avanzada | Operativo con restricciones | Productos en XLSX, PDF, CSV, JSON y XML. Ventas vigentes en JSON. Permiso específico para el conjunto de datos y validación de formatos y fechas. |
| Registros de auditoría | Solo consulta | Listado, detalle y CSV con permiso de auditoría. Un identificador inexistente devuelve 404. |
| Copias de seguridad | Operativo con restricciones | El superusuario puede crear y descargar copias JSON locales de catálogo, proveedores, facturas y movimientos. La eliminación queda suspendida. |
| Notificaciones | Operativo con restricciones | Centro de la cuenta autenticada. Los avisos de fiados y compras dependen del permiso actual del módulo. |
| Mantenimiento financiero | Operativo con restricciones | Acceso según permisos vigentes. La bandera de habilitación y la confirmación controlan las escrituras. |

## Cotizaciones

| Cuenta | Lectura y PDF | Creación | Descuentos |
| --- | --- | --- | --- |
| Vendedor | Propias con `view_cotizacion` | `add_cotizacion` y `view_producto` | Restringidos en el grupo Vendedor. |
| Administrador | Todas con `view_cotizacion` y alcance administrativo | `add_cotizacion` y `view_producto` | `aplicar_descuento_cotizacion`. |
| Permisos parciales | El enlace y la ruta dependen de los permisos efectivos. La lectura ajena se limita al alcance administrativo. | Cada solicitud verifica la cuenta autenticada, permisos y CSRF. | Requiere concesión explícita. |

El cambio de política frente a STK-10C permite al vendedor usar el módulo y conserva el rechazo de acceso a cotizaciones ajenas en HTML, PDF y REST. REST y Django Admin ofrecen lectura. El formulario web usa el servicio transaccional para guardar. La conversión a venta sigue suspendida.

El servicio acepta cantidades enteras de 1 a 9.999 y hasta 100 productos activos distintos por cotización. Valida la ficha activa o el nombre del cliente ocasional, la vigencia según Santiago y los descuentos autorizados en pesos enteros. Usa el precio vigente del catálogo y guarda el nombre, precio e importe de cada línea como referencia histórica. El navegador muestra una estimación antes de guardar. La cotización incluye una fecha de vigencia y consulta de vencidas.

La clave UUID pertenece a la cuenta y se confirma en la misma transacción que la cotización y sus líneas. La misma clave y los mismos datos recuperan el número original incluso si cambió el catálogo. Con datos diferentes se devuelve conflicto. La pestaña conserva el intento durante una respuesta incierta y permite su recuperación explícita. Una cotización puede guardarse con la caja cerrada. Caja, ingresos, inventario, ventas, cuentas por cobrar y crédito conservan sus valores. El PDF indica que es una cotización sin validez tributaria.

La impresión conserva A4 y papel de 80 mm. Ambos formatos incluyen la identificación de La Previa, número, emisión, vigencia, vendedor, cliente, productos, cantidades, precios, subtotal, descuento, total y notas. ReportLab recibe texto escapado, los nombres pueden ocupar varias líneas y las cabeceras de tabla se repiten en cada página. Poppler comprueba las dimensiones y el texto extraído en documentos de 100 líneas, incluidos caracteres especiales e importes CLP.

## Migraciones

| Migración | Acción |
| --- | --- |
| `0033_permisos_modulos_administrativos` | Agrega permisos de modelo al grupo Administrador para los módulos recuperados. Mantiene las concesiones personalizadas. |
| `0034_cotizaciones_seguras` | Agrega clave y huella de solicitud, unicidad por vendedor y permiso de descuento. Concede lectura y alta a los grupos operativos correspondientes. Conserva la numeración y precios históricos. |

Las concesiones se aplican de forma aditiva. La migración inversa conserva las concesiones porque pueden ser anteriores. La reversión de esquema de `0034` retira los datos de recuperación agregados.

## Matriz de aceptación automatizada

| Recorrido | Evidencia |
| --- | --- |
| Vendedor | Inicio y permisos, apertura, venta rápida y detallada, medios de pago, vuelto, alta rápida, fiado, abonos, cotización y PDF, ingresos y retiros, consulta propia, cierre y salida. Las suites del POS y Caja comprueban errores, reintentos y los importes directamente en la base. La anulación autorizada se verifica con su suite propia. |
| Administrador | Jornada con cuenta del grupo Administrador, estadísticas y filtros, supervisión sin mutaciones, cierres, edición de catálogo y categorías, Excel y comprobante persistente, precios, exportaciones, clientes y consolidación, alta de vendedor, cotizaciones de varios usuarios, auditoría, mantenimiento y salida. |
| Administrador parcial | Permisos de módulo y de escritura separados, enlaces ocultos cuando falta permiso, acceso directo denegado y revocación en sesión existente. |
| Concurrencia PostgreSQL | Cajas independientes, ventas, abonos compartidos, continuidad tras el cierre de una caja, autenticación concurrente, cotizaciones simultáneas y reintentos con la misma clave. |
| Pérdida de respuesta y pestañas | Chromium recupera una cotización tras una confirmación sin respuesta y una recarga. POS, Caja y sesiones cubren cambio de cuenta, revocación y recuperación financiera legítima. |
| Documentos | Tickets de ventas, cotizaciones A4 y 80 mm, lista de precios, etiquetas y exportación PDF. Poppler analiza dimensiones y extracción de texto de cotizaciones. |
| Navegación adaptable | Chromium, Django real y SQLite desechable en 320, 390, 768, 1366 y 1920 px. Se comprueban menús, formularios, POS, estadísticas, listado y detalle de cotizaciones, foco, teclado, tema y ancho del documento. |

## Resultados

| Suite | Base aprobadas | STK-10D aprobadas | STK-10D fallidas | STK-10D omitidas |
| --- | ---: | ---: | ---: | ---: |
| SQLite en memoria compartida | 484 | 515 | 0 | 15 |
| SQLite en archivo | 484 | 515 | 0 | 15 |
| PostgreSQL 15.20 | 497 | 529 | 0 | 1 |
| Google Apps Script simulado | 8 | 8 | 0 | 0 |

La base omitía 14 pruebas en cada SQLite y una en PostgreSQL. SQLite omite escenarios que requieren bloqueos y conexiones independientes de PostgreSQL, incluida la nueva concurrencia de cotizaciones. PostgreSQL omite la regresión específica de bloqueo temporal de SQLite. Los casos focalizados no se suman a las suites completas.

Se agregaron 32 casos de pytest para cotizaciones, permisos, navegación y jornada administrativa. Se amplió la jornada de vendedor y se actualizó la matriz de STK-10C para reflejar el permiso de cotizaciones y el acceso más estricto a almacenes y transferencias. La comprobación de migraciones diferencia las concesiones históricas de 0026 y las de 0034. La última corrección de redirección tras cargar un borrador de factura se revalidó con las pruebas focalizadas en las tres bases. El OCR se aisló en ese caso de permisos.

Pasaron los guiones Chromium de POS, Caja, anulación, sesiones de STK-10C y aceptación de STK-10D. También pasaron `pip check`, `manage.py check`, `check --deploy` con configuración sintética, `makemigrations --check --dry-run`, `scripts/check_lint.py`, `collectstatic`, comprobación de los recursos servidos, sintaxis JavaScript y `git diff --check`. La línea base de lint conserva 1.097 hallazgos de Flake8 y 1.645 de Black, frente a 1.455 y 1.929 en el commit base.

## Rendimiento local

Se reutilizó `scripts/medir_stk09c.py` con 531 productos, 300 clientes sintéticos adicionales, 1.000 ventas históricas, cinco calentamientos y 30 muestras por operación sobre SQLite desechable. Se añadió la medición del GET de creación de cotizaciones con el mismo catálogo. Los tiempos corresponden al entorno local de pruebas.

| Flujo | Mediana en ms, base → STK-10D | Consultas SQL | Bytes de respuesta |
| --- | ---: | ---: | ---: |
| Inicio administrativo | 32.13 → 30.87 | 12 → 12 | 24.362 → 29.472 |
| Inicio del vendedor | 29.92 → 22.56 | 10 → 10 | 18.306 → 18.881 |
| Apertura del POS | 13.60 → 8.81 | 6 → 6 | 27.955 → 28.365 |
| Catálogo autorizado | 11.56 → 8.18 | 5 → 5 | 57.255 → 57.255 |
| Venta rápida en efectivo | 15.82 → 14.36 | 13 → 13 | 290 → 290 |
| Venta detallada | 19.30 → 8.49 | 15 → 15 | 707 → 707 |
| Caja activa | 22.38 → 20.15 | 10 → 10 | 1.206 → 1.206 |
| Cierre de caja | 13.16 → 23.92 | 14 → 14 | 6.606 → 6.606 |
| Panel de fiados | 102.52 → 34.56 | 9 → 9 | 29.142 → 34.079 |
| Venta fiada | 67.56 → 20.07 | 16 → 16 | 336 → 336 |
| Abono | 19.37 → 16.42 | 13 → 13 | 244 → 244 |
| Creación de cotización, administración | 69.73 → 11.34 | 7 → 5 | 443.521 → 23.289 |
| Creación de cotización, vendedor | Acceso nuevo · 8.52 | 5 | 17.174 |

La apertura de cotizaciones en administración reduce el HTML en un 94,7 %. El buscador descarga el catálogo autorizado una vez al iniciar y filtra en memoria. En Chromium la búsqueda y la edición de cantidades generaron cero solicitudes por pulsación. La pantalla agrega `cotizaciones.js` de 9.728 B y reutiliza el buscador de 9.479 B y la utilidad de claves de 837 B. La apertura del POS hizo 16 solicitudes en ambos árboles. El JavaScript principal del POS conservó sus 36.303 B.

Los flujos existentes de la tabla conservaron el número de consultas SQL. Las medianas del cierre y de los demás flujos tienen variación local bajo carga. El cierre mantuvo el mismo tamaño de respuesta y sus 14 consultas. Los datos de la muestra no incluyen tráfico de producción.

## Evidencias

- [Menú administrativo en Chromium a 390 px](stk10d/navegacion-movil.webp)
- [Formulario del vendedor con cliente y producto seleccionados](stk10d/cotizacion-escritorio.webp)
- [Detalle de cotización en modo oscuro](stk10d/cotizacion-detalle-oscuro.webp)

Chromium 156.0.8078.79 comprobó los cinco anchos en ambos temas, con menú táctil, Tab, Enter, Espacio, foco visible y desplazamiento. Se comprobó la estructura accesible con axe-core sobre el detalle oscuro. El aumento al 200 % se emuló mediante zoom CSS en la creación de cotizaciones. En el POS se emuló un lector que escribe por teclado. El checklist incluye la validación con lectores de pantalla y dispositivos del local.

## Riesgos residuales y STK-11B

- Las copias web contienen un subconjunto del catálogo y de la operación comercial. El respaldo durable y la restauración de la base y adjuntos se validan en la preparación de producción.
- Compras, confirmación de facturas, devoluciones financieras, conversión de cotizaciones y envío de reportes mantienen los estados indicados en la matriz. Su incorporación futura requiere una decisión funcional aparte.
- La recuperación de un intento depende del almacenamiento de la pestaña o de conservar su clave. Una cotización confirmada sigue visible en el listado de la cuenta propietaria.
- Verificar migraciones sobre una copia de producción, configuración definitiva, copias y restauración, monitorización y correo de cierre en STK-11B.
- El lector físico, la impresora térmica, el zoom del navegador del local, los teléfonos, las conexiones reales y la jornada con personas están pendientes. [Lista de aceptación manual](STK_10D_CHECKLIST_ACEPTACION_MANUAL.md)
