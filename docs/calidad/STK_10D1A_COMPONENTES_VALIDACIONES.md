# STK-10D1A · Componentes, confirmaciones y validaciones preventivas

El trabajo parte de `68488f10cdd6f04781bac911cf639bfdd7acdb42`, integración de STK-10D en `origin/main`. Se revisaron la [identidad visual de STK-09A](../diseno/STK_09A_IDENTIDAD_VISUAL.md), los [componentes de STK-10A](STK_10A_USABILIDAD_NOTIFICACIONES.md), las [validaciones de STK-10B](STK_10B_VALIDACIONES_PREVENCION.md) y la [aceptación de STK-10D](STK_10D_ACEPTACION_INTEGRAL.md).

## Hallazgos y correcciones

| Recorrido | Hallazgo y causa | Corrección |
| --- | --- | --- |
| Cierre de caja | En Chromium, `dialog.card` era una caja flexible con `position: relative` por Bootstrap. En la capa modal el estilo computado resultó `position: absolute; inset: 0; display: flex`. Con márgenes automáticos y límite de alto, el diálogo ocupaba 818 de 850 px. Quitar `card` en el inspector lo redujo a 245 px con el contenido original. | El componente asegura posición fija, tamaño según contenido y altura máxima según pantalla. El título y los botones permanecen accesibles cuando el cuerpo necesita desplazarse. En el mismo viewport, el nuevo resumen de cierre midió 321 px. |
| Cierre y abonos | El cierre agrupaba importes en una frase y omitía el efectivo esperado en la confirmación. Caja y Abonos usaban avisos nativos para conciliar intentos. | El cierre presenta sesión, efectivo contado, efectivo esperado, diferencia, conciliación y consecuencias. `Cancelar` recibe el foco y `Cerrar caja` ejecuta la operación. Las conciliaciones de intentos tienen título, explicación y acción específica. |
| Diálogos y modales | El estilo de las tarjetas afectaba también al abono. Varios modales de Bootstrap crecían con formularios largos y sus acciones podían quedar fuera del alcance inmediato. | Los diálogos de Caja, Abonos, POS y bienvenida usan el mismo diseño. Los modales activos de ayuda, búsqueda, categorías, proveedores, ajustes y facturas se centran y desplazan su contenido. En confirmaciones destructivas se enfoca la acción segura. |
| Otras confirmaciones | El navegador mostraba confirmaciones genéricas para eliminar una imagen o proveedor y para aplicar movimientos. El botón de la venta anunciaba una eliminación cuando abría la revisión. | La confirmación compartida identifica la operación y su consecuencia. Para anulación, consolidación y mantenimiento se mantienen las revisiones en página, con motivos validados junto al campo. La venta ofrece `Revisar eliminación` y el paso final conserva la confirmación explícita. La importación conserva la vista previa y el comprobante. |
| Vencimiento de cotización | El servidor ya enviaba el atributo `min` y el valor a siete días. Chromium permitía editar el valor por debajo del mínimo y daba el aviso recién al enviar. El mínimo quedaba desactualizado al pasar la medianoche con la página abierta. | El calendario usa la fecha civil de Santiago. El valor escrito se conserva, el mensaje aparece junto al campo y el envío se bloquea. Se actualiza al editar, al recuperar el foco, al volver a la pestaña y cada 30 segundos mientras está visible. El envío nuevo vuelve a comprobar la fecha y Django la valida definitivamente. |
| Fiados y abonos | Un importe superior a la deuda se detectaba al revisar. El saldo del cliente ya se consultaba, pero POS podía presentar una confirmación que excedía el crédito disponible. | El abono informa el límite pendiente junto al importe. POS frena el fiado cuando el saldo conocido excede el crédito y permite consultar el saldo otra vez. Django controla cliente activo, sesión, crédito, saldo y posibles cambios concurrentes. |
| Rangos históricos y estadísticas | Algunos listados pasaban las fechas como texto directo a Django. Un valor imposible podía terminar en error de consulta. El filtro de movimientos contaba el límite final a medianoche. | Los rangos muestran un error junto al límite final y conservan las fechas válidas. Django valida períodos e incluye el día final en movimientos. Estadísticas exige ambas fechas y aplica su máximo de 3.660 días. El historial de ventas permite un límite único. Cotizaciones, Caja, precios, movimientos, ajustes, devoluciones, auditoría y exportación admiten fechas históricas. |
| Cotizaciones y facturas | Las cantidades podían superar el importe permitido por línea. Los valores incompatibles de factura podían pasar por conversiones silenciosas. La edición mostraba un control de creación de producto que dependía de una operación suspendida. | Cotizaciones calcula el máximo por producto y valida cantidades enteras y descuentos dentro del subtotal. Los borradores de factura validan importes enteros, cantidad, nombre y productos elegibles antes de guardar. Puede conservarse el vínculo histórico con un producto dado de baja. El control de creación de producto se retiró del borrador. Los mensajes de lectura de factura orientan al usuario hacia el borrador y los detalles técnicos quedan en el registro del servidor. |
| Reportes programados | Los formularios enviaban días ajenos a la frecuencia elegida. Algunos horarios o combinaciones mensuales llegaban al cálculo como texto o producían una fecha inexistente. | Alta y edición comparten un formulario Django. Se muestran los controles de día pertinentes y se verifican hora, destinatarios y fecha mensual estimada. El envío de reportes conserva su estado suspendido. |

## Decisiones de validación

- Un fiado nuevo admite un vencimiento anterior de acuerdo con el contrato de STK-07A. POS avisa que quedará vencido al registrarlo. Puede dejarse sin vencimiento. La fecha de emisión de factura acepta documentos históricos y usa el valor ISO requerido por el calendario. Compras sigue en consulta.
- Caja conserva cero para apertura y conteo, e importes positivos para movimientos. El descuento autorizado y el precio unitario de un borrador de factura admiten cero. El importe de un abono debe ser positivo y tener saldo disponible.
- El mínimo de cotizaciones se deriva del reloj del navegador para avisar al instante. El servidor usa `America/Santiago` como autoridad y devuelve el error si el reloj del dispositivo difiere. La comprobación temporal aplica a envíos nuevos, y una recuperación puede devolver una cotización ya guardada cuyo vencimiento pasó.
- La interfaz comunica procesamiento, rechazo o resultado por verificar. Caja, POS, cotizaciones, abonos, anulación, mantenimiento e importación conservan los mecanismos existentes para confirmar y recuperar resultados. Los controles de estado y los permisos se ejercitaron con Django real y con peticiones directas.

## Evidencia de Chromium

| Captura | Evidencia |
| --- | --- |
| [01 · Cierre antes](stk_10d1a_capturas/01-cierre-antes.png) | 818 px de alto en viewport de 1366 × 850. |
| [02 · Cotización antes](stk_10d1a_capturas/02-cotizacion-antes.png) | Fecha pasada escrita en el control sin aviso contiguo. |
| [03 · Cierre después](stk_10d1a_capturas/03-cierre-despues.png) | 321 px de alto, cifras separadas y botones visibles. |
| [04 · Cierre móvil oscuro](stk_10d1a_capturas/04-cierre-movil-oscuro.png) | Vista de 390 × 520 en tema oscuro. |
| [05 · Contenido extenso](stk_10d1a_capturas/05-cierre-contenido-extenso.png) | Cuerpo desplazable y acciones alcanzables por teclado en 320 × 280. |
| [06 · Cotización después](stk_10d1a_capturas/06-cotizacion-despues.png) | Aviso en línea y fecha conservada para corregirla. |
| [07 · Cotización móvil](stk_10d1a_capturas/07-cotizacion-movil.png) | Aviso con interacción táctil emulada a 390 px. |

Las capturas usan datos sintéticos y Django real. Se utilizó Chromium 156.0.8078.79 con los recursos de Bootstrap 5.3.9. La regresión [componentes-stk10d1a.mjs](../../tests/browser/componentes-stk10d1a.mjs) reproduce el calendario, los controles del diálogo, la edición de campos y la medianoche con el reloj de Playwright inicialmente configurado en otra zona horaria.

## Pruebas finales

| Entorno | Resultado |
| --- | --- |
| SQLite en memoria | 525 aprobadas, 15 omitidas. |
| SQLite en archivo | 525 aprobadas, 15 omitidas. |
| PostgreSQL 15.20 | 539 aprobadas, 1 omitida. |
| Chromium con Django real | Pasaron componentes STK-10D1A, Caja y Fiados, POS, aceptación STK-10D, anulación, historial, usabilidad e importación, y mantenimiento. |
| Google Apps Script simulado | 8 casos aprobados. |
| Verificaciones del proyecto | Pasaron `pip check`, `manage.py check`, `makemigrations --check --dry-run`, dos ejecuciones de `migrate`, `collectstatic`, Flake8, Black, `node --check` y `git diff --check`. |

Las omisiones corresponden a casos específicos del motor de base de datos. Las regresiones nuevas cubren la medianoche, reintentos, peticiones directas con rangos inválidos, inclusión del día final de movimientos, formularios de reportes, edición histórica de facturas y persistencia de las validaciones del servidor.

Para repetir la regresión visual, activa el Python del proyecto, instala Playwright y ejecuta `CHROMIUM_PATH=/ruta/a/chromium STOCKEX_CAPTURAS=/ruta/a/capturas node tests/browser/componentes-stk10d1a.mjs`. `PYTHON` y `PLAYWRIGHT_MODULE` permiten elegir instalaciones existentes. `POS_CDN_LOCAL` permite usar copias exactas de Bootstrap y sus iconos. La suite crea y retira su SQLite desechable.

## Rendimiento

Se midieron GET autenticados con Django y SQLite local, datos sintéticos, cinco calentamientos y 30 muestras por recorrido y revisión. Los tiempos corresponden a la mediana y el tamaño a HTML sin compresión.

| Recorrido | Tiempo base → entrega | Consultas base → entrega | HTML base → entrega |
| --- | ---: | ---: | ---: |
| Inicio administrativo | 14,02 → 13,24 ms | 12 → 12 | 25.027 → 25.691 B |
| Caja | 8,52 → 8,34 ms | 12 → 12 | 29.508 → 30.787 B |
| Nueva cotización | 3,32 → 3,30 ms | 5 → 5 | 23.305 → 24.145 B |
| Estadísticas | 11,25 → 11,32 ms | 13 → 13 | 26.583 → 27.381 B |
| Movimientos con filtro histórico | 12,94 → 13,86 ms | 9 → 9 | 114.242 → 114.947 B |

El CSS compartido creció 269 B y el JavaScript general 521 B en gzip. El módulo de validación pesa 2.743 B en gzip y se carga al usar los formularios que lo requieren. Las comprobaciones inmediatas se ejecutan en el navegador. El mínimo de fecha y los filtros se actualizan sin solicitudes de datos. La consulta adicional de saldo se activa a petición del usuario.

## Seguimiento para STK-10D1B

La revisión humana puede incorporar teléfonos físicos, lector de pantalla, lector de códigos y una jornada con los operadores de La Previa usando la [lista de aceptación](STK_10D_CHECKLIST_ACEPTACION_MANUAL.md). La validación móvil de esta entrega usa Chromium con tamaños, orientación, tacto y tema emulados.

## Propuesta de PR

**Título** · STK-10D1A · Confirmaciones compartidas y validaciones preventivas

**Descripción** · Ajusta el cierre de caja al contenido, muestra la conciliación completa y generaliza el comportamiento de los diálogos. Incorpora validación inmediata de fechas, rangos, importes y cantidades. Verifica los controles definitivos de Django y los recorridos de recuperación con SQLite, PostgreSQL 15 y Chromium. Incluye capturas comparables y el seguimiento para revisión humana.
