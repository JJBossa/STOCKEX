# STK-10B · Validaciones, prevención e integridad operativa

La rama `fix/stk-10b-validaciones-prevencion` parte de `845128fcdbab11b7683e1bd0a20f4c6d7de26106`, que incorpora STK-10A mediante el PR #24. La implementación inicial llega al commit `98c5b3e`.

## Resumen

- La importación web asigna una referencia al generar una vista previa válida. Los cambios del catálogo y los conteos del comprobante se guardan en la misma transacción. Confirmar otra vez esa vista previa devuelve el mismo comprobante. Si se pierde la respuesta, la cuenta responsable puede consultar el resultado desde otra sesión.
- El alta, la edición y Django Admin aplican el dígito verificador y la detección de RUT equivalentes. El RUT sigue siendo opcional. Las altas web vinculan la clave a la cuenta y las ediciones históricas pueden conservar un RUT existente si el campo queda intacto.
- El POS advierte al abandonar un carrito detallado sin enviar y conserva la clave de una venta cuando su comprobante no coincide con los importes esperados. Los cálculos, validaciones, bloqueos e idempotencia financiera siguen a cargo del servidor.

## Matriz de verificación

| ID | Módulo | Escenario | Comportamiento anterior | Resultado esperado | Corrección | Prueba | Estado |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 10B-01a · P1 | Excel | Doble envío, pestañas y confirmación repetida | Cada POST generaba otra referencia. El segundo podía reemplazar los conteos por un lote sin cambios. | Una referencia y los conteos del primer resultado confirmado. | Referencia de vista previa y comprobación bajo el bloqueo de catálogo. | Confirmación HTTP repetida. Dos conexiones simultáneas en PostgreSQL. | Corregido |
| 10B-01b · P1 | Excel | Respuesta perdida, recarga y nueva sesión | El resultado dependía de la sesión y el usuario debía buscar SKU por separado. | Consultar la referencia o entrar a las importaciones recientes con la misma cuenta. | Estado durable por responsable y enlace de consulta anterior al envío. | Chromium con respuesta abortada tras guardar. Django con sesión independiente y otra cuenta autorizada. | Corregido |
| 10B-01c · P1 | Excel | Catálogo modificado después de la vista previa | El bloqueo y la revisión ya protegían planes con cambios. El rechazo no dejaba referencia. | Rechazo consultable si el plan confirmado ya quedó obsoleto. | Se registra el rechazo bajo el mismo bloqueo. | Dos vistas previas con valores diferentes para el mismo SKU en PostgreSQL. | Corregido |
| 10B-01d · P1 | Excel | Operación interrumpida antes del commit o vista previa vencida | Se revertía el lote ante un fallo, sin comprobar el vínculo con el nuevo comprobante. | Sin cambios parciales. Un resultado que aún puede estar procesándose permanece verificable. | Alcance transaccional compartido. Vencimiento de 15 minutos para confirmar el pendiente. | Fallo forzado al guardar el comprobante, caducidad y estado pendiente. | Verificado |
| 10B-02a · P2 | Productos | Compra y promoción iguales o superiores a la venta | La validación distribuida podía marcar el campo de venta o detenerse en el primer conflicto. | Mostrar ambos errores en los campos de origen y mantener los otros datos. | Validación conjunta con las mismas reglas de precios. | POST directo con dos relaciones inválidas, SKU duplicado y corrección en Chromium. | Corregido |
| 10B-02b · P2 | Categorías | Color inválido, identificador manipulado y corrección | El color solo tenía límite de longitud. Un identificador no numérico podía provocar una excepción. | Rechazo legible y posibilidad de corregir una categoría nueva o existente. | Formato hexadecimal en el modelo, validación del identificador y reenvío con el estado del formulario. | POST inválido, duplicado y corrección en Chromium. | Corregido |
| 10B-02c · P2 | Clientes | Límite negativo, decimal, excesivo o menor que la deuda | El servidor lo rechazaba, con parte de los avisos lejos del campo. | Mantener datos válidos y explicar el rechazo junto al límite. | Se asocia el error al campo en alta y edición. | Django, incluido el caso de deuda preexistente en ambos formularios administrativos. | Corregido |
| 10B-03a · P1 | RUT | DV incorrecto, K, RUT opcional o duplicado equivalente | POS validaba el RUT. En administración el texto literal podía guardarse inválido o duplicado. | Aceptar RUT válido u omisión y reconocer formatos equivalentes. | Normalización compartida y revisión de claves de identidad en altas y ediciones administrativas. | Alta nativa, edición, Django Admin, RUT legado, homónimos y Chromium con K minúscula. | Corregido |
| 10B-03b | Clientes | Coincidencias y consolidación | Existían revisión explícita, id interno y bloqueo financiero para validar saldos y titularidad. | Mantener sugerencias, confirmación y trazabilidad de fichas. | Se conservan los servicios y el alta rápida. | Gestión de clientes, autonomía del vendedor y casos de fiado y consolidación. | Verificado |
| 10B-04a | Ventas y fiados | CLP inválido, totales manipulados, carrito vacío, producto inactivo, cambio de precio, crédito excedido | Las APIs validaban importes y recalculaban con datos vigentes bajo bloqueo. | Rechazo sin efectos en ventas, inventario ni crédito. | Se mantiene la validación de servidor y la venta de producto activo con stock cero. | Suites de registro, POS, fiados y casos de precio concurrente. | Verificado |
| 10B-04b | Caja, abonos y anulación | Importes fuera de rango, saldo insuficiente, caja cerrada, conciliación o anulación incompatible | Los servicios ya aplicaban reglas de CLP, estado y correspondencia. | Conservar los importes permitidos, incluidos los ceros legítimos de caja. | Se conservan restricciones, cálculo y auditoría. | Suites de caja y abonos, anulación, cierres y concurrencia. | Verificado |
| 10B-05a · P1 | Alta administrativa | POST sin clave o formulario abierto desde otra cuenta | El POST nativo podía crear fichas sin clave. La referencia era un UUID sin firma de cuenta. | Una ficha para el mismo intento y rechazo de un formulario ajeno. | Clave firmada por cuenta. El JSON conserva su contrato de clave idempotente. | Formulario nativo, clave repetida, cuerpo diferente, ausencia de clave y cambio de cuenta. | Corregido |
| 10B-05b | Idempotencia | Envíos simultáneos, misma clave con otros datos y operaciones retiradas | Las escrituras financieras ya distinguían la recuperación, el conflicto y la clave retirada. | Evitar duplicados y conservar recuperaciones legítimas. | Se conserva el bloqueo financiero y la consulta de claves retiradas. | PostgreSQL, mantenimiento, doble clic y Ctrl + Enter en Chromium. | Verificado |
| 10B-06 | Cajas independientes | Dos vendedores, pestaña obsoleta, venta o abono durante un cierre | La operación nueva verifica la caja esperada dentro de la transacción. La recuperación identifica primero la clave original. | Cada escritura pertenece a la caja correcta y un reintento conserva la sesión original. | Se conserva la asociación y el bloqueo global existentes. | Cajas independientes, abonos concurrentes, cierre y recuperación en Django y Chromium. | Verificado |
| 10B-07 · P2 | POS | Abandono accidental del carrito detallado | Las líneas sin enviar vivían en memoria. Recargar podía descartarlas. | Advertencia de salida mientras queden líneas sin guardar. | Evento nativo de salida, registrado mientras el borrador corre riesgo. | Chromium cancela una recarga y comprueba el total y que no se escriba una venta. | Corregido |
| 10B-08 · P1 | POS | Respuesta de venta coherente en estructura, con importe que no corresponde al intento | En ventas de contado se verificaban tipos y rangos, pero el recibo podía mostrar un importe distinto y descartar la clave. | Conservar el intento hasta verificar su total, recibido y vuelto. | El POS coteja la confirmación con el intento exacto y permite recuperar manualmente la misma clave. | Chromium modifica el total de una respuesta de una venta ya guardada, conserva la clave y recupera una sola venta. | Corregido |
| 10B-V | Administración | Usuarios, cuenta, contraseñas, preferencias, filtros de historial y estadísticas, consolidación y mantenimiento | Formas de Django, validadores de filtros y revisiones explícitas ya estaban disponibles. | Conservar campos válidos, permisos, avisos en español y contraseñas descartadas al rechazar. | Se reutiliza la retroalimentación de STK-10A. | Suites de seguridad, preferencias, historial, estadísticas y mantenimiento. | Verificado |

## Archivos, persistencia y compatibilidad

- [Importación](../../inventario/importacion_productos.py), [vista del comprobante](../../inventario/views_importacion_productos.py), [plantilla](../../templates/inventario/importar_productos_excel.html) y [JavaScript](../../static/js/importar-productos.js). El modelo agrega UUID, responsable, fecha, vencimiento, resultado y motivo de rechazo. Conserva conteos y hasta 20 referencias de SKU y fila para advertencias de $1. El Excel y el contenido completo de sus filas se descartan al terminar la solicitud.
- [Migración 0031](../../inventario/migrations/0031_comprobante_importacion.py) crea una tabla e índice por responsable y fecha. El despliegue requiere aplicar la migración antes de usar la importación web. Las vistas previas abiertas antes de la actualización requieren generarse de nuevo. Los comprobantes previos siguen accesibles mientras permanezcan en la sesión que los guardó.
- [Alta](../../inventario/alta_cliente.py), [edición](../../inventario/views_clientes.py) y [modelo](../../inventario/models.py) de clientes. No se reescribieron fichas históricas. El alta rápida conserva su persistencia por cuenta y pestaña. La consolidación continúa siendo explícita.
- [Formulario de producto](../../inventario/forms.py), [vista de categorías](../../inventario/views_categorias.py) y [POS](../../static/js/punto-venta.js). El bloqueo financiero, las transacciones de venta, las reglas de inventario y el buscador instantáneo conservan su comportamiento.
- [Regresiones de importación](../../tests/test_importacion_productos_excel.py), [validaciones administrativas](../../tests/test_validaciones_administrativas.py), [Chromium de usabilidad](../../tests/browser/usabilidad-notificaciones.mjs) y [Chromium de POS](../../tests/browser/punto-venta.mjs).

## Estados del comprobante de Excel

**Pendiente** significa que todavía no consta un resultado y que el plazo para confirmar sigue abierto. **Resultado por verificar** indica que no hay un resultado visible cuando termina el plazo o cuando el navegador pierde la respuesta. Una confirmación admitida a tiempo puede seguir ejecutándose. **Completada** indica que el catálogo y los conteos quedaron guardados. **Rechazada** aparece cuando el servidor guarda un rechazo bajo el bloqueo de importación, por ejemplo, al intentar confirmar después del plazo o al detectar que cambió el catálogo. Los errores corregibles de archivo se informan en el formulario.

La revisión posterior a STK-10B reprodujo el problema en PostgreSQL 15.20 con dos conexiones. Se pausó una confirmación tras escribir el catálogo y antes de confirmar la transacción. Una consulta posterior al vencimiento mostraba un rechazo, aunque el POST terminó con HTTP 303 y un único producto creado. El detalle y la lista ahora muestran el resultado por verificar hasta que la base registra el desenlace. Las consultas mantienen sus lecturas habituales y no esperan el bloqueo. Una confirmación que llega tarde sin resultado previo registra el vencimiento en el campo existente. Se conservan los 15 minutos, los conteos originales y la recuperación mediante la misma referencia. El ajuste no requiere otra migración.

## Límites y seguimiento

- La pantalla inicial muestra las últimas 20 referencias de la cuenta. Una referencia anterior sigue disponible por enlace mientras exista la cuenta responsable. La retención de vistas previas abandonadas queda como una decisión operativa futura.
- La advertencia al abandonar el POS depende del soporte de `beforeunload` del navegador. Una terminación abrupta del proceso o del dispositivo puede descartar un borrador que todavía no se ha enviado. El intento financiero ya enviado se recupera en la pestaña según la persistencia disponible. El comprobante de Excel se consulta desde otra sesión con la misma cuenta.
- STK-10C cubre el ciclo general de autenticación y los cambios de sesión entre pestañas. STK-10D cubre aceptación en una jornada, lector físico y validación con vendedores. Los recorridos de esta etapa usaron datos sintéticos y el lector se emuló con teclado.

## Validación

| Suite | Base aprobadas / fallidas / omitidas | Rama aprobadas / fallidas / omitidas |
| --- | ---: | ---: |
| SQLite 3.53.1 en memoria compartida | 418 / 0 / 10 | 429 / 0 / 12 |
| SQLite 3.53.1 en archivo | 418 / 0 / 10 | 429 / 0 / 12 |
| PostgreSQL 15.20 | 427 / 0 / 1 | 440 / 0 / 1 |
| Selección de concurrencia y recuperación en PostgreSQL | — | 46 / 0 / 1 |
| Google Apps Script simulado | 8 de referencia | 8 / 0 / 0 |

Las dos nuevas omisiones en SQLite corresponden a confirmaciones de importación con conexiones PostgreSQL reales. PostgreSQL omite el caso de contención propio de SQLite. Se ejecutaron también `python -m pip check`, `python manage.py check`, `makemigrations --check --dry-run`, migración repetida en una base local nueva, `collectstatic`, `python scripts/check_lint.py`, `node --check` y `git diff --check`. El inventario histórico de lint solo registra eliminaciones.

Chromium 156 con Django real verificó usabilidad y notificaciones, POS, caja y abonos, anulación, historial, mantenimiento, experiencia del vendedor y estadísticas. Las pantallas nuevas se comprobaron a 390 y 1366 px, con tema claro y oscuro, navegación por teclado, confirmación de salida, ausencia de desborde y conservación de datos válidos tras un error. Se mantuvieron también los tamaños y escenarios existentes de cada guion. Los recursos de Bootstrap se sirvieron desde copias de prueba verificadas con los mismos hashes de las plantillas.

- [Comprobante de importación recuperado en una sesión nueva](stk_10b_capturas/10b-comprobante-recuperado.png)
- [RUT inválido en tema oscuro y con los datos válidos conservados](stk_10b_capturas/10b-rut-invalido-movil.png)

La configuración de CI dispara las suites de GitHub en `main`, `develop` y sus PR. Para la rama de esta etapa se ejecutaron localmente las comprobaciones correspondientes. El historial de validación queda en esta rama junto con los casos agregados y las capturas sintéticas.

## Rendimiento

Se compararon la base y la rama en la misma máquina, en ejecuciones consecutivas. En Chromium, el POS mantuvo 15 solicitudes al abrir, 27.027 bytes de HTML y 9.479 bytes para el buscador. La búsqueda y los cambios de cantidad hicieron cero solicitudes HTTP. El JavaScript del POS creció de 35.829 a 36.303 bytes sin comprimir (+474 bytes). La mediana de carga pasó de 176,4 a 159,7 ms. El refresco visual permaneció en 16,7 ms y las medianas de registro rápido y detallado pasaron de 17,2 a 13,0 ms y de 17,3 a 15,1 ms.

El [banco de STK-09C](../../scripts/medir_stk09c.py) ejecutó 30 muestras y cinco calentamientos por recorrido sobre PostgreSQL 15.20. Cada ejecución partió de 531 productos, 500 ventas históricas sintéticas y 200 clientes adicionales.

| Operación | SQL base / rama | Mediana base / rama (ms) | P95 base / rama (ms) |
| --- | ---: | ---: | ---: |
| Abrir POS | 6 / 6 | 6,47 / 6,12 | 33,66 / 6,90 |
| Catálogo completo | 5 / 5 | 5,43 / 5,54 | 5,72 / 6,23 |
| Catálogo condicional, HTTP 304 | 5 / 5 | 5,48 / 5,65 | 6,41 / 18,37 |
| Venta rápida en efectivo | 12 / 12 | 9,15 / 8,73 | 12,00 / 9,98 |
| Venta detallada | 14 / 14 | 10,21 / 10,27 | 11,66 / 16,14 |

El tamaño de las respuestas y las consultas SQL del POS se mantuvieron en los cinco escenarios. Los percentiles de cola variaron en esta muestra local. La importación web suma una escritura pequeña en la vista previa y una lectura y escritura del comprobante al confirmar. La consulta inicial del historial usa el índice de responsable y fecha. El importador de línea de comandos mantiene su recorrido.
