# STK-09B2 · Experiencia del administrador

La rama parte de `7559affcbc4386a75ae065b8cfb776bc4b3ec6cf`, que incorpora STK-09B1D (`e034768065f9ccd5072cddd602561c384dc24d12`) y la migración `0028_gestion_clientes`.

## Navegación y pantallas

El Inicio anterior dedicaba la mayor parte del espacio al catálogo. Dashboard mezclaba inventario y actividad, y Reportes volvía a calcular ventas con reglas distintas del historial. Inicio y Estadísticas leen las operaciones registradas por los servicios de ventas, caja y abonos. Productos concentra el catálogo, importación, precios, fichas, impresión y exportación. `/#productos` enlaza al catálogo desde Inicio administrativo y conserva su ancla habitual en Inicio del vendedor.

| Sección | Destinos |
| --- | --- |
| General | Inicio y Estadísticas |
| Operaciones | Punto de venta, Historial de ventas, Caja, Fiados y abonos |
| Gestión | Productos, Categorías, Clientes y Usuarios |
| Cuenta | Ayuda, favoritos, configuración disponible y cierre de sesión |

Caja mantiene Mi caja, Supervisión, Historial de cierres y la gestión autorizada de correos desde el detalle de cierre. Clientes incluye la revisión de posibles duplicados. Usuarios mantiene la edición de las preferencias individuales. Sidebar, navegación móvil, tema, contraste y bienvenida conservan las preferencias existentes.

`/dashboard/`, `/reportes/` y `/graficos-ventas/` redirigen a `/estadisticas/` con los mismos requisitos de acceso. La redirección conserva fechas explícitas y convierte los valores válidos de `dias` del formulario anterior. Estos destinos permiten `next` para quienes tienen acceso a Estadísticas. Las opciones de pantalla inicial siguen siendo las de STK-09B1.

### Inicio

La cabecera da acceso al POS, caja propia y catálogo según permisos. Los indicadores y barras de métodos representan el día civil en Santiago. Cuentas por cobrar y cajas muestran el estado actual. La tabla de actividad reúne las ocho últimas ventas autorizadas, incluidas las anuladas y las de días anteriores. Cada número abre el comprobante en el historial existente.

### Estadísticas

La vista por defecto es el mes actual y todos los operadores. Incluye indicadores, evolución, distribución por método y barras dentro de la tabla por operador. Los estados Vigente y Anulada acotan tanto las filas como los gráficos. Con Todos, el análisis usa las ventas vigentes y muestra los importes y cantidades de anulaciones en indicadores y columnas separados.

| Filtro | Opciones |
| --- | --- |
| Operador | Todos, operadores activos que pueden registrar ventas, autores históricos, operadores con abonos visibles y Sin usuario asignado cuando existen registros correspondientes |
| Período | Hoy, Ayer, Esta semana de lunes a domingo, Este mes, Mes anterior y Rango personalizado |
| Método | Efectivo, Tarjeta, Transferencia, Fiado y métodos históricos presentes en ventas |
| Estado | Todos, Vigente y Anulada |

Los rangos usan `America/Santiago`. La fecha inicial incluye su primer instante y el límite superior empieza al abrir el día posterior a la fecha final. El rango personalizado requiere ambas fechas y admite hasta 3.660 días. La vista muestra los errores de validación con los indicadores ocultos.

El servidor agrupa un solo día por hora, hasta 62 días por día, hasta 366 días por semana y períodos mayores por mes. La serie completa las horas o días sin ventas con cero. En el cambio de hora, distingue las horas repetidas mediante el desplazamiento UTC y omite la hora que no ocurre. El gráfico permite alternar monto y cantidad. La tabla de evolución muestra los valores exactos de ambos.

Los filtros se guardan en la URL. El historial conserva su paginación, búsqueda por número y filtros adicionales. El enlace Volver a Estadísticas recupera el período, operador, método y estado originales aunque se hayan ajustado los filtros del historial.

## Indicadores y atribución

| Indicador | Fuente y cálculo |
| --- | --- |
| Total vendido vigente | Suma de `Venta.total` en ventas vigentes del conjunto filtrado |
| Cantidad vigente | Conteo de ventas vigentes del conjunto |
| Promedio por venta | Total vigente dividido por el conteo vigente, redondeado al peso más cercano con empate hacia arriba. El valor es cero cuando el conteo es cero |
| Ventas fiadas | Importe y conteo de ventas vigentes con método `credito` |
| Cobros directos en ventas | Importe registrado en ventas vigentes de efectivo, tarjeta y transferencia. El efectivo usa el total de la venta, con el vuelto ya excluido |
| Abonos recibidos | Importe y cantidad de pagos existentes por su propia fecha de pago, usuario receptor y método seleccionado. La vista de anuladas se limita a ventas |
| Ventas anuladas | Importe original y cantidad, agrupados por fecha de venta. El comprobante muestra la fecha de anulación si existe auditoría |
| Saldo pendiente y vencido | Suma auditada de importe original menos importe pagado para cuentas pendientes. El saldo vencido aplica vencimiento anterior a hoy |
| Clientes con deuda | Titulares distintos de cuentas pendientes, resolviendo ficha original y principal consolidada |
| Efectivo esperado | Efectivo inicial más ventas vigentes en efectivo y abonos en efectivo, más ingresos manuales y menos retiros de la sesión |

El autor de cada venta es `Venta.usuario`. El receptor del abono es `PagoCliente.usuario`. Una venta histórica en caja compartida conserva al autor de la venta aunque su sesión haya sido abierta por otra persona. La fila Sin usuario asignado incluye los registros que perdieron esa relación. Tanto la comparación como la evolución y el total consolidado usan los mismos importes agrupados.

El monto vendido incluye el crédito otorgado. La recaudación de una deuda se reconoce mediante su abono. Los montos iniciales y movimientos manuales solo forman parte de caja. Los códigos históricos permanecen identificables en el desglose y separados de los cobros directos de medios vigentes.

Las fichas consolidadas conservan sus operaciones y sus responsables originales. El Inicio cuenta una sola vez al titular de fichas vinculadas. Si hay cuentas inconsistentes, el saldo acumulado y el vencido se marcan por verificar. Un conjunto de abonos asociado a cuentas con discrepancias también queda pendiente de conciliación.

## Permisos y consultas

`0029_consultar_estadisticas` añade `inventario.consultar_estadisticas` a Venta y lo concede al grupo Administrador. `crear_grupos_permisos` lo incluye mediante asignación aditiva. Estadísticas exige un rol administrativo activo y los permisos de Django `consultar_estadisticas` y `view_venta`. Los abonos y la deuda requieren el permiso de consulta de cuentas por cobrar. Inicio controla por separado ventas, cuentas, caja propia y supervisión. El historial del vendedor mantiene su alcance personal en servidor.

Inicio muestra hasta ocho sesiones abiertas y enlaza a la supervisión existente para consultar el resto. Las sesiones ajenas usan su vista de solo lectura. Los cierres históricos distinguen las cajas compartidas y mantienen el resumen registrado al cerrar.

Las ventas se agrupan con el ORM por operador, método, estado e intervalo en una sola lectura para conciliar los subtotales incluso con registros concurrentes. Abonos y deuda se leen mediante agregados auditados independientes. Los datos de cada caja se obtienen en la misma sentencia con subconsultas por sus relaciones indexadas. Las tarjetas de dominios distintos representan lecturas sucesivas durante la apertura o recarga de la pantalla. Las respuestas financieras usan caché privada con `no-store`. La migración conserva las operaciones existentes y aprovecha los índices actuales.

## Accesibilidad y validación

Las pantallas reutilizan los tokens claro, oscuro y de contraste. Las tablas anchas tienen regiones desplazables con foco. Los gráficos estáticos en CSS y SVG tienen alternativas con importes exactos en texto o tablas. El formulario, el selector de serie, la navegación y el detalle son utilizables por teclado. Una consulta fallida devuelve un aviso y estado 503.

| Suite completa | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria | 403 | 6 |
| SQLite en archivo | 403 | 6 |
| PostgreSQL 15.20 local | 408 | 1 |
| Simulaciones de Google Apps Script | 8 | 0 |

Las omisiones corresponden a las pruebas existentes de concurrencia y bloqueo específicas de cada motor. Se verificaron `pip check`, `manage.py check`, `makemigrations --check --dry-run`, `collectstatic`, `findstatic` y el lint completo del proyecto con Flake8 y Black. La actualización de la línea base de lint solo retira hallazgos de código reemplazado o corregido.

En Chromium 156 pasaron las pruebas administrativas y las regresiones de identidad visual, login, experiencia del vendedor, POS, historial, caja, fiados y clientes.

Chromium ejecutó Django real con datos sintéticos. Se ejercitaron Inicio, Estadísticas, temas, historial, supervisión, clientes y duplicados, sidebar, preferencias y POS. Se verificó el ancho a 390, 768, 1366 y 1920 px. El reflujo al 200 % se comprobó con un viewport efectivo de 683 px y escala de dispositivo 2. Las pruebas registraron el foco de navegación y la relación de contraste de los rótulos de indicadores destacados. Las pruebas financieras cubren montos exactos, atribución, cambio de horario chileno, fechas inválidas, estados vacíos y combinaciones de permisos.

Para repetir las capturas, se aplica `migrate` a una SQLite temporal y se ejecuta `jornada()` y `volumen(datos, 128, 24)` de `tests/datos_estadisticas.py`. Se inicializa además el catálogo sintético con `preparar_datos(con_caja=False)` de `tests/browser/punto_venta_django.py`. `STOCKEX_BROWSER_URL` indica el Django local, `STOCKEX_CAPTURAS` activa las capturas y `POS_CDN_LOCAL` proporciona copias locales de Bootstrap con las comprobaciones de integridad activas. La prueba es `node tests/browser/estadisticas-administrativas.mjs`.

## Rendimiento

Mediciones locales con Python 3.11, Django y SQLite en archivo desechable. Cada ruta se calentó antes de registrar 30 respuestas del cliente Django. La base y la rama se midieron consecutivamente con 18.011 ventas sintéticas en un rango de 180 días. La tabla registra el HTML sin comprimir y el número de consultas observado por petición. Las solicitudes HTTP se verificaron por separado en Chromium con el conjunto de 139 ventas y los mismos recursos CDN en ambos árboles.

| Vista | p50 / p95 base (ms) | p50 / p95 rama (ms) | SQL base → rama | HTML base → rama (B) | HTTP base → rama |
| --- | ---: | ---: | ---: | ---: | ---: |
| Inicio administrativo | 6,06 / 6,78 | 20,01 / 23,76 | 9 → 12 | 52.844 → 23.215 | 14 → 13 |
| Estadísticas consolidadas / Reportes previo | 1.105,63 / 1.204,60 | 111,97 / 142,04 | 28 → 12 | 53.371 → 28.004 | 13 → 13 |
| Estadísticas por operador | — | 45,55 / 52,33 | — → 12 | — → 25.454 | — → 13 |
| Historial filtrado | 28,72 / 33,14 | 34,43 / 44,62 | 11 → 12 | 59.173 → 57.820 | 14 → 14 |
| Supervisión de cajas | 4,40 / 8,15 | 4,74 / 6,10 | 6 → 6 | 14.679 → 12.904 | 13 → 13 |
| Inicio vendedor | 10,41 / 15,67 | 12,85 / 17,30 | 10 → 10 | 17.351 → 17.318 | 15 → 15 |
| POS vendedor | 3,75 / 4,36 | 3,90 / 7,29 | 6 → 6 | 27.046 → 27.013 | 15 → 15 |

La vista de Reportes anterior incluía agregados de otros módulos y sirve de referencia histórica del análisis. La prueba con 139 ventas registró una mediana de 17,12 ms en Estadísticas consolidadas y 15,95 ms en las individuales. Ambas mantienen 12 operaciones SQL con 18.011 ventas. Inicio y Estadísticas comparten `administracion.css` (7.155 B) y usan SVG y CSS para los gráficos. El POS y el Inicio del vendedor cargan la misma cantidad de recursos HTTP que en la base.

Inicio administrativo pasó de 9 a 12 consultas al incorporar caja, deuda y actividad. El historial filtrado pasó de 11 a 12 al ampliar las opciones históricas. STK-09C tiene como referencias las medianas locales de estas dos rutas y la variación observada en Inicio del vendedor. Estas cifras describen el entorno local.

La comparación del servidor se reproduce con `python scripts/medir_stk09b2.py`. El argumento `--base` acepta un árbol de referencia exportado desde Git. `--ventas 128` ejecuta el escenario pequeño.

## Capturas de Django

| Evidencia | Vista |
| --- | --- |
| Inicio administrativo de escritorio | [1366 px](stk09b2/01-inicio-escritorio.webp) |
| Estadísticas consolidadas del mes | [1366 px](stk09b2/02-estadisticas-consolidadas.webp) |
| Estadísticas del día, Ana Rojas | [1366 px](stk09b2/03-estadisticas-operador.webp) |
| Supervisión de una caja ajena | [1366 px](stk09b2/04-supervision-cajas.webp) |
| Navegación administrativa expandida | [768 px](stk09b2/05-navegacion-administrativa.webp) |
| Inicio administrativo móvil | [390 px](stk09b2/06-inicio-movil.webp) |
| Estadísticas semanales, tema claro | [1920 px](stk09b2/07-estadisticas-claro.webp) |
| Estadísticas semanales, tema oscuro | [1920 px](stk09b2/08-estadisticas-oscuro.webp) |

## Límites y trabajo posterior

Las anulaciones históricas sin evento de auditoría solo tienen disponible su fecha de venta. Los cobros directos se limitan a los tres métodos con recaudación verificable por el registro de venta. Los datos agregados describen ventas y cobros, y cada tabla indica la fuente de sus cifras.

STK-09C puede revisar el costo de las consultas de auditoría en repositorios de deuda más grandes, los planes PostgreSQL de los filtros y la latencia de despliegue. Los cambios de alcance de STK-10 quedan en su propia etapa.
