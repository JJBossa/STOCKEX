# STK-10F · Inteligencia comercial

Inteligencia comercial amplía `/estadisticas/` para analizar ventas, cobros, rentabilidad, actividad, anulaciones y cierres. El inicio administrativo conserva las operaciones del día y enlaza al panel. La ruta, el nombre `estadisticas`, los alias históricos y el regreso desde el historial siguen disponibles. Los filtros de detalle viajan en el parámetro de retorno, y el historial conserva sus propios filtros de ventas.

## Auditoría de la base

La referencia remota fue `6068f24193334897355575457fa6be45ae9094c9`, con STK-10E4C y STK-BRAND-01 integradas. La búsqueda en el espacio de trabajo y las skills disponibles no encontró una skill de inicio de STOCKEX.

| Área revisada | Contrato observado |
| --- | --- |
| `estadisticas.py`, `views_administracion.py`, `historial_ventas.py`, `filtros_ventas.py`, `filtros_fechas.py`, plantillas y navegación | Estadísticas ya agrupaba por intervalo, operador, medio y estado en SQL. El historial y Estadísticas usan intervalos UTC semiabiertos para fechas civiles en Santiago. Los alias legados redirigen a la misma vista. |
| `models.py`, `registro_ventas.py`, `api_views.py`, `serializers.py`, `signals.py`, Admin e importaciones | `Venta` y `ItemVenta` preservaban los importes de venta y el nombre del producto. El circuito seguro es el único creador activo de ítems. Las ventas rápidas pueden carecer de ítems. El costo de catálogo es mutable y las señales de `HistorialPrecio` no proporcionan una historia completa por venta. El detalle de catálogo REST y la ficha HTML podían revelar el costo vigente al vendedor. Se protegieron esas salidas y la lectura equivalente en Admin. |
| `anulacion_ventas.py`, `views_devoluciones.py`, `fiados.py`, `caja.py` | Hay ventas históricas anuladas sin evento registrado. Las devoluciones heredadas actualizaban inventario y estado, sin asiento conciliable de reembolso en caja. Las escrituras de devolución continúan suspendidas. Las cuentas tienen conciliación de abonos y agrupación de clientes vinculados. Caja conserva una instantánea al cierre. |
| `access.py`, `permissions.py`, `urls.py`, `views_extra.py`, `views_reportes.py`, `views_exportacion_avanzada.py`, `settings.py` | La ruta exige administrador, permiso de estadísticas y lectura de ventas. Permanecen las exportaciones avanzadas y sus permisos. OpenPyXL y ReportLab están instalados. La caché local sigue disponible para el resto de la aplicación. |
| Pruebas de estadísticas, núcleo seguro de ventas, POS, anulaciones, caja y fiados | La suite contiene casos de conciliación, aislamiento por operador, idempotencia y concurrencia. La prueba de la migración 0018 ahora lee el modelo proyectado de ese esquema. |

## Evidencia histórica

La migración incremental `0037_evidencia_historica_item_venta` agrega un decimal CLP nullable de hasta diez dígitos, con validación de valores no negativos, y una captura ligera de ID y nombre de categoría. La fecha, cantidades e importes de las ventas previas se preservan. Sus nuevas columnas quedan en `NULL`.

El registro seguro copia los campos dentro de la transacción, en la consulta de catálogo con `select_for_update()` que ya verifica precio y disponibilidad. Una subconsulta de esa misma lectura obtiene el nombre de categoría. El `bulk_create` persiste las capturas en ventas detalladas directas y fiadas. Los costos de catálogo ausentes, cero o inválidos se guardan como desconocidos. Una solicitud repetida reutiliza el registro guardado y los mismos ítems. La huella se forma con la solicitud validada, antes de consultar el catálogo.

El ID de categoría es una referencia escalar sin clave foránea. `NULL` en el nombre indica una captura histórica desconocida y un nombre vacío indica que el producto carecía de categoría al venderse. Los cambios posteriores de catálogo preservan importes, costo y clasificación de la venta. En un ranking se agrupan las líneas por ID de producto y se muestra un nombre histórico representativo del período. Los ítems sin ID aparecen en un grupo independiente. Los campos de evidencia son no editables, con listas explícitas de campos en las respuestas y el Admin financiero en modo de lectura.

## Definiciones

| Indicador | Cálculo |
| --- | --- |
| Ventas vigentes | Suma de `Venta.total` y conteo por venta única con `cancelada=False`, según el estado actual, incluidas las ventas rápidas, detalladas y fiadas. |
| Ticket promedio | Importe vigente dividido por el conteo. CLP entero con redondeo al más cercano, mitades hacia arriba. Sin ventas se muestra «No disponible». |
| Ventas fiadas y cobros directos | Crédito identifica las ventas fiadas. Efectivo, tarjeta y transferencia se agregan como cobros directos. Los medios históricos restantes se presentan por separado. |
| Abonos y cobros comerciales | Se agrupan por fecha de pago y medio con las reglas de conciliación de fiados. Cualquier inconsistencia impide verificar la suma afectada y los cobros comerciales. Con importes verificables, cobros comerciales = cobros directos + abonos. Los abonos quedan fuera de ventas. |
| Deuda actual y vencida | Saldo de cuentas pendientes conciliadas. Vencido con fecha de vencimiento anterior a hoy. El conteo identifica titulares consolidados. Se advierte si la auditoría detecta inconsistencias. |
| Atribución de ingresos | Se exige detalle con cantidades y líneas válidas, suma de líneas = subtotal = total, descuento cero y ausencia de devolución procesada. Los descuentos históricos sin asignación verificable, devoluciones y ventas rápidas quedan fuera de la atribución. Las categorías seleccionadas aportan únicamente sus líneas. La suma de categorías, importe de otras categorías cuando hay filtro y ventas no atribuibles concilia con la venta vigente. |
| Utilidad y margen | Ingreso analizable − suma de costo unitario histórico × unidades. Margen = utilidad / ingresos analizables × 100. Márgenes y coberturas se redondean a un decimal, mitades hacia arriba. Se admite margen negativo. |
| Cobertura | La venta es analizable cuando todos sus ítems aportan un costo válido y sus importes concilian. Cobertura monetaria = importe analizable / ventas vigentes × 100 con base positiva. También se muestran los conteos de costos completos, incompletos y ventas totalmente analizables. La rentabilidad es parcial si quedan operaciones fuera del cálculo. El ranking de utilidad usa las líneas atribuibles con costo, con margen y cobertura propios. |
| Anulaciones | Se separan las ventas originadas en el período que hoy están anuladas y los eventos con fecha de anulación dentro del período. Se cuenta por separado la falta de fecha histórica. |
| Caja | Suma de diferencias en `resumen_cierre` por fecha de cierre. Se cuenta cada clasificación y se muestran faltantes, sobrantes y diferencia neta. Una instantánea sin clasificación o diferencia verificable se identifica separadamente. El propietario y quien cerró tienen columnas distintas. |

El catálogo no registra una base tributaria común verificable entre precios y costos. La utilidad se presenta como estimación sobre importes registrados, antes de gastos e impuestos. Cuando hay devoluciones históricas procesadas se informa su monto documentado y se excluyen las ventas afectadas de la atribución. Las ventas vigentes y cobros se presentan por su contrato registrado, sin ajuste estimado de reembolsos.

## Comparación temporal

Hoy se contrasta con el mismo tramo civil de ayer y esta semana con el tramo equivalente de la semana anterior. Este mes y este año se comparan con el período calendario previo, alineados por día ordinal y hora civil para períodos parciales. Después de febrero en un año bisiesto, la equivalencia ordinal puede desplazar en un día la fecha previa. Si el período previo dispone de menos días, el comparador recorta el tramo actual al último día comparable y conserva los totales del tramo íntegro en el resumen principal. Mes anterior y otros períodos completos pueden tener distinta duración y lo indican. Un rango personalizado se compara con el intervalo contiguo anterior de igual cantidad de días civiles. Se presenta «Sin base de comparación» cuando el importe previo es cero.

Las consultas filtran `fecha` en UTC mediante límites semiabiertos. Santiago define los días civiles, que pueden durar 23 o 25 horas. Se distingue cada hora repetida por su desplazamiento UTC en la evolución diaria. Su equivalente previo conserva el reloj civil y la repetición cuando existe. Un corte en una hora inexistente pasa al inicio efectivo de ese día. El perfil horario agrupa las repeticiones bajo la misma franja civil. Los abonos conservan su fecha de pago, con total diario en el gráfico de un solo día.

Máximo de 3.660 días. Agrupación automática de ventas por hora para un día, día hasta 62 días, semana hasta 366 y mes desde 367. Las gráficas terminan en el último intervalo transcurrido. El texto distingue período completo, parcial y futuro. El corte de períodos parciales se muestra con fecha, hora y zona.

## Aplicación de filtros y permisos

| Bloque | Fecha | Operador | Medio | Estado | Modalidad | Categoría |
| --- | --- | --- | --- | --- | --- | --- |
| Ventas, serie, actividad y rentabilidad global | Fecha de venta | Registró venta | De venta | Sí | Sí | Global |
| Categorías y rankings con líneas | Fecha de venta | Registró venta | De venta | Vigentes | Sí | Captura histórica |
| Activos sin líneas de venta | Fecha de venta | Registró venta | De venta | Vigentes | Sí | Clasificación actual del catálogo |
| Anulaciones | Origen y evento separados | Registró venta | De venta | Todos o anuladas | Sí | Global |
| Abonos | Fecha de pago | Registró abono | De abono | Todos o vigentes | Independiente | Global |
| Deuda pendiente y vencida | Actual | Global | Global | Global | Global | Global |
| Cierres | Fecha de cierre | Propietario | Global | Global | Global | Global |

| Acceso | Condición |
| --- | --- |
| Panel, alias y archivos | Perfil administrativo, `consultar_estadisticas`, `view_venta` y `ventas_visibles()`. |
| Cuentas, abonos y total de cobros comerciales | Además `consultar_cuentas_por_cobrar`. |
| Cierres globales | Además `consultar_cierres_caja` y `supervisar_cajas`. |
| Activos sin líneas | Además `view_producto`. |

Los filtros inválidos responden con HTTP 400 y errores de campo. Un fallo de consulta responde con HTTP 503 y ofrece reintentar. El panel y sus archivos usan `never_cache`. Los controles de sesión y de escritura del POS siguen vigentes.

## Hallazgos y archivos

Se muestran hasta cinco hallazgos en orden de prioridad. Las reglas identifican devoluciones procesadas, conciliaciones pendientes, variaciones de al menos 15 % con cinco ventas en cada tramo, cobertura inferior al 80 % con ventas positivas, franja con al menos tres operaciones y diez ventas en el período, deuda vencida positiva y faltantes de caja. Cada afirmación cita su contador, condición o importe.

Excel y PDF se generan bajo demanda a partir de las mismas tablas de informes. Excel conserva los importes numéricos y guarda textos externos con tipo texto. El PDF usa A4, encabezado STOCKEX, encabezados repetidos en tablas paginadas y numeración. El comercio se obtiene de la configuración existente de cierre. Los informes omiten identidades de clientes, datos de contacto y operaciones individuales de venta. La fecha de generación explica posibles diferencias entre dos consultas. Ambos formatos se devuelven directamente en memoria.

## Verificación en un futuro despliegue autorizado

1. Confirmar la revisión y la disponibilidad de una copia de seguridad según el procedimiento vigente. Revisar `showmigrations inventario` y el plan de `migrate`.
2. Aplicar migraciones y verificar que `0037` figura aplicada. Confirmar con una muestra autorizada que una línea previa mantiene su importe y costo desconocido.
3. Comparar el total de ventas de un rango cerrado con el historial, verificar la cobertura y descargar los dos informes con un administrador autorizado.
4. Verificar el acceso restringido con vendedor. Cuando se registre una venta detallada real por el flujo habitual, confirmar el comportamiento esperado de su captura desde el panel.

[Progreso, pruebas y capturas](../calidad/STK_10F_PROGRESO.md) · [Rendimiento y concurrencia](../calidad/STK_10F_RENDIMIENTO.md)
