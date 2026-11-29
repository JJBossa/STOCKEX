# STK-09B1D · Identificación y gestión de clientes

La implementación parte de `034a1221545becbe240b7f0659ca74cc690529a3`, que integra STK-09B1C y la migración `0027_cajas_independientes`.

## Buscar y registrar clientes

- `Cliente #0042` muestra la clave primaria de la ficha. La numeración conserva el identificador al editar los datos. La búsqueda admite `42`, `#0042` o `Cliente #0042`.
- El buscador compara nombres y apodos sin distinguir mayúsculas ni tildes y reduce los espacios consecutivos. Normaliza el RUT con su dígito verificador. Para teléfonos chilenos admite el número nacional y las variantes con `+56`, `0056` y separadores. Una consulta parcial de teléfono puede coincidir con su terminación desde cinco dígitos.
- Los resultados distinguen coincidencias exactas, parciales y aproximadas. El POS muestra hasta 20 fichas activas y resuelve los identificadores y datos de una ficha vinculada hacia su principal activa. La selección requiere una acción del vendedor.
- El alta rápida conserva nombre o apodo obligatorio y RUT, teléfono, correo, dirección y observaciones opcionales. Sugiere fichas al escribir el nombre, RUT o teléfono. Las sugerencias aproximadas permiten continuar con el alta. Se mantienen las verificaciones de RUT registrado y de homónimos con restricciones. El borrador y las solicitudes pendientes conservan el almacenamiento y las claves de STK-09B1B.
- El POS muestra nombre, ID, RUT registrado y terminación telefónica para identificar resultados. Al elegir un cliente, consulta saldo y crédito disponible cuando corresponde el permiso de cuentas por cobrar.

## Ficha y revisión administrativa

**Clientes → Posibles duplicados** permite revisar candidatos o comparar dos identificadores directamente. Un RUT válido coincidente es una señal fuerte. Los nombres iguales o similares y los teléfonos coincidentes son señales orientativas. La ficha administrativa muestra datos, estado, fecha de registro almacenada, ventas vigentes y anuladas, cuentas y abonos. En una ficha principal, el historial incluye las operaciones de sus fichas vinculadas y señala su origen.

La revisión muestra los datos de ambas fichas, resalta sus diferencias y presenta ventas, cuentas, abonos, saldos y límites. Se puede intercambiar principal y duplicada antes de confirmar. La confirmación requiere marcar la declaración de identidad, registrar el motivo y, si los límites difieren, seleccionar explícitamente el límite indicado. La ficha principal conserva su información de contacto y sus observaciones. La ficha duplicada queda vinculada e inactiva en modo de solo lectura.

Los administradores requieren `inventario.view_cliente` e `inventario.consolidar_clientes` para revisar y consolidar. La edición y eliminación siguen usando sus permisos administrativos. La escritura de consolidación usa POST con CSRF. La vista previa firmada vincula los identificadores y el estado revisado con el administrador responsable. Una revisión vigente permite confirmar durante 15 minutos. Un reintento firmado idéntico recupera la confirmación original, con una sola fila de auditoría.

## Integridad financiera y crédito

`Cliente.principal` vincula las fichas. Las ventas, cuentas, abonos, devoluciones y cotizaciones conservan sus referencias originales. Los registros de venta y alta conservan sus claves y huellas. Las anulaciones, los vendedores, las cajas, los movimientos, las instantáneas de cierre y las filas de correo conservan sus asociaciones y valores. Los abonos y anulaciones posteriores operan sobre las cuentas y ventas originales en la caja que corresponda. El saldo disponible de la ficha principal incorpora una vez cada cuenta del grupo.

La política vigente interpreta cero como crédito ilimitado. Entre dos límites distintos se aplica, con confirmación explícita, el menor límite positivo existente. Si el saldo conjunto supera ese límite, se bloquea la operación. Una ficha inactiva solo se puede vincular a otra ficha inactiva o conservar como principal. RUT válidos incompatibles, discrepancias de cuentas, fiados sin cuenta y referencias cruzadas impiden consolidar. Si se detecta una discrepancia, la interfaz indica que se requiere conciliación.

La confirmación adquiere el bloqueo financiero de STK-09B1C y vuelve a validar fichas, saldos y operaciones. Las altas, ediciones de clientes, fiados, abonos, anulaciones y consolidaciones comparten ese bloqueo. La operación comprueba que ambas fichas son distintas, que ninguna está vinculada como duplicada y que la ficha a vincular carece de fichas dependientes. Una clave única de auditoría por duplicada protege contra envíos repetidos. El registro conserva las dos fichas, el usuario, la fecha, el motivo, el resultado, los límites y el resumen financiero revisado. Las operaciones nuevas de crédito requieren una ficha principal activa.

## Migración y reversión

`0028_gestion_clientes` incorpora claves normalizadas con índices, la referencia opcional al principal, las restricciones del vínculo y la tabla de auditoría. Calcula las claves de los clientes existentes por lotes y concede el permiso al grupo Administrador antes de `post_migrate`. `crear_grupos_permisos` también incluye el permiso para instalaciones nuevas. Cada ficha existente sigue siendo independiente al aplicar la migración.

La reversión a `0027` exige que la base carezca de vínculos y confirmaciones. La migración devuelve un error si detecta alguno de esos registros. Una corrección posterior a una consolidación requiere revisión administrativa y financiera de las operaciones posteriores.

## Rendimiento y cobertura

La búsqueda usa claves normalizadas y limita la similitud a 160 nombres del mismo bloque inicial, con hasta ocho sugerencias aproximadas. La detección usa índices, un cursor por ID, ocho fichas de origen por página y hasta doce candidatas por ficha. Los resúmenes se consultan en bloque. Los casos fuera de esas ventanas se pueden revisar directamente mediante sus IDs.

El POS conserva el debounce de 250 ms y cancela las búsquedas previas. Chromium comprueba una consulta HTTP al terminar de escribir y una consulta de saldo al seleccionar la ficha. Los recorridos de POS, detección, comparación y ficha se comprueban en ambos temas a 390 y 1366 px.

### Medición local

PostgreSQL 15.18 con 20.000 fichas, 4.000 ventas, 1.500 cuentas y 1.500 abonos sintéticos. Cada medición usa 25 solicitudes consecutivas con sesión autenticada después de tres solicitudes de calentamiento. Los tiempos incluyen la respuesta completa de Django. El recuento SQL incluye autenticación y permisos.

| Recorrido | Base SQL | STK-09B1D SQL | Base p50 / p95 | STK-09B1D p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| POS por nombre exacto | 3 | 4 | 4,3 / 6,2 ms | 9,3 / 31,9 ms |
| POS por nombre aproximado | 3 | 4 | 4,1 / 4,4 ms | 9,2 / 34,9 ms |
| POS por ID explícito | — | 3 | — | 2,0 / 2,7 ms |
| Directorio de clientes | 66 | 4 | 23,7 / 31,0 ms | 15,9 / 73,5 ms |
| Ficha con historial | 8 | 7 | 5,5 / 6,2 ms | 25,0 / 75,5 ms |
| Panel de posibles duplicados | — | 6 | — | 27,6 / 76,9 ms |
| Vista previa de dos fichas | — | 17 | — | 27,9 / 45,2 ms |

La consulta de nombre aproximado pasó de cero a dos resultados en la muestra. La ficha ahora incluye el detalle de abonos, las ventas anuladas y la verificación de cuentas, además de reunir el historial vinculado. En el directorio baja la mediana y sube el p95 de la muestra local. El rendimiento sobre el catálogo real queda fuera de esta medición.

### Validación

| Suite | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria | 375 | 6 |
| SQLite en archivo | 375 | 6 |
| PostgreSQL 15.18 | 380 | 1 |
| Chromium 156 con Django real | 18 recorridos | 0 |
| Google Apps Script | 8 simulaciones | 0 |

Las seis omisiones de SQLite requieren bloqueos de fila o conexiones de PostgreSQL. La omisión de PostgreSQL verifica una condición de base ocupada específica de SQLite. También se ejecutaron `pip check`, `manage.py check`, `makemigrations --check --dry-run`, migración repetida, `collectstatic`, Flake8, Black, comprobación de sintaxis JavaScript y `git diff --check`.

Las pruebas de consolidación comparan los registros persistidos de ventas, cuentas, abonos, anulaciones, devoluciones, cotizaciones, cajas, correos y huellas. Incluyen recuperación de solicitudes originales, fiados y abonos concurrentes, doble confirmación, una caja histórica compartida, permisos y reversión protegida.
