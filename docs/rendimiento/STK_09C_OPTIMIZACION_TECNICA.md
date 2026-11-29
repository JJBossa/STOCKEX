# STK-09C — Optimización técnica y rendimiento integral

La línea base es `036092083adf81ec0116e99175142be4e4d02f42`, merge del PR #22. Contiene `3342e05eaa6a2e90f56ff48098e7c9272145703f` y la migración `0030_eliminacion_controlada`. Las mediciones usan Django real y bases locales recién creadas. Toda la información generada es sintética. El código de aplicación evaluado en la rama corresponde al commit `84eda10a0e4a418c85b398fdef872db3e385d18a`.

## Diagnóstico y cambios

| Hallazgo | Evidencia y decisión | Costo o riesgo |
| --- | --- | --- |
| Transferencia del catálogo del POS | El JSON de 5.000 productos pesó 543.916 B. Se negocia gzip en el endpoint privado cuando el cliente lo admite y el resultado es más pequeño. Con red lenta simulada, el catálogo utilizable llegó en 0,73 s de mediana frente a 3,27 s. | La compresión añade CPU al HTTP 200. Se comprueba el ETag antes de comprimir y se mantienen autenticación, `private, no-store` y `Vary: Cookie, Accept-Encoding`. Los ETags débiles de gzip admiten revalidación con 304 e invalidación inmediata al cambiar productos o categorías. |
| Resúmenes de fichas | El agregado de clientes evaluaba una lista correlacionada que incluía tanto el ID directo como las fichas vinculadas. En SQLite se consulta el ID directo por igualdad y las vinculadas por su FK `principal_id`, usando los índices existentes. PostgreSQL conserva su consulta actual. Las ventas, las cuentas y los abonos conservan subconsultas independientes, los mismos importes y el indicador de conciliación. | Las pruebas comparan el orden por saldo, los importes exactos del titular y su ficha de origen, más las conciliaciones. |
| Búsqueda y POS inicial | La búsqueda local cumple las metas en 531 y 5.000 productos sin tráfico por tecla. El catálogo se solicita al entrar en el modo detallado. El HTML inicial, el loader, el foco del monto, los atajos, el carrito y los controles de caja mantienen el comportamiento probado. | El beneficio de gzip se concentra en el modo detallado y depende de la red. |
| Estadísticas e historial | Los agregados por período amplio siguen siendo el mayor costo de lectura de ventas en PostgreSQL. En rangos amplios el motor lee gran parte de la tabla, y ya usa índices de fecha o de operador para recorridos selectivos. | Se mantiene el límite de 3.660 días, con agrupación civil de Chile, métodos históricos, anulaciones y abonos separados. |
| Escrituras y contención | Los recorridos de venta, fiado, abono y cierre usan el bloqueo financiero global. Los resultados de carga y las pruebas financieras se detallan más abajo. | Se conserva la protección de saldos, claves retiradas con HTTP 410, sesión de caja esperada e idempotencia. |

La paginación previa por ID se probó para el orden por identidad en el directorio. El p50 de SQLite pasó de 438 a 433 ms en la exploración y el p95 subió de 487 a 615 ms, por lo que se descartó. En PostgreSQL se descartaron dos alternativas para el directorio. El plan base para 20 fichas tardó 12,87 ms y usó 1.309 bloques en caché. El `UNION ALL` tardó 73,04 ms y usó 4.658 bloques. La igualdad directa con un `OR` llegó a 2.061,56 ms y 82.970 bloques. Se mantuvieron el algoritmo del buscador, la revalidación sin caché persistente y el bloqueo global. Los cambios a la caché exigirían invalidar escrituras de catálogo, categorías, actualizaciones masivas y cargas de datos en todos los procesos. Las pruebas de contención y los controles financieros favorecen mantener la estrategia existente.

Se revisó la ruta de historial con la limpieza desactivada. `contexto_ventas` ya sale antes de comprobar elegibilidad. Cuando está habilitada, el plan de limpieza y la confirmación mantienen sus comprobaciones. Las anotaciones de deuda y los permisos se siguen calculando sobre los datos y la cuenta de cada solicitud.

## Método y reproducción

- Python 3.11.18, Django 5.2.19, SQLite 3.53.1 y PostgreSQL 15.20 en contenedor local. Debian 13 x86-64 y límite de dos CPU. El cliente de Django mide middleware, permisos, consultas y renderizado. En PostgreSQL se ejecutó `ANALYZE` después de generar los datos.
- Para las rutas principales se usaron cinco calentamientos, una toma instrumental para contar SQL y 30 muestras de tiempo de pared y CPU del proceso. Se usa la mediana y el rango más próximo para p95. El tiempo del cliente incluye ejecución SQL y excluye la red del navegador. El CPU reportado excluye el proceso de PostgreSQL y el RSS máximo incluye la carga de datos.
- Se reutiliza la jornada de STK-09B2 con operadores activos e inactivos, ventas con y sin responsable, cajas propias e históricas, anulaciones, fiados, abonos cruzados, consolidación e ingresos y retiros. El volumen adicional se reparte en 365 días. El benchmark confirma ventas detalladas con tres ítems, pagos en efectivo, tarjeta y transferencia, fiados, abonos, cierre e idempotencia, con comprobaciones de importes. El grueso del volumen histórico corresponde a ventas sin ítems. El cierre medido usa una caja recién abierta.
- Los volúmenes de ventas y clientes son adicionales a la jornada base. PostgreSQL usa 50.000 y 100.000 ventas con 20.000 clientes, SQLite usa 10.000 ventas con 1.000 clientes y Chromium usa 1.000 ventas con 100 clientes. Los productos incluyen catálogos de 531 y 5.000 y registros activos con stock cero.

```bash
base=$(mktemp -d)
git archive 036092083adf81ec0116e99175142be4e4d02f42 | tar -x -C "$base"
python scripts/medir_stk09c.py --arbol "$base" --ventas 10000 --clientes 1000
python scripts/medir_stk09c.py --ventas 10000 --clientes 1000

# Usar dos bases PostgreSQL desechables y vacías con prefijo stk09c_ en 127.0.0.1.
python scripts/medir_stk09c.py --arbol "$base" --ventas 50000 --clientes 20000 \
  --postgres "$STK09C_PG_BASE" --planes /tmp/stk09c-plan-base
python scripts/medir_stk09c.py --ventas 50000 --clientes 20000 \
  --postgres "$STK09C_PG_FINAL" --planes /tmp/stk09c-plan-final
# Repetir con bases nuevas y --ventas 100000 para el escenario de crecimiento.
# Escenario de concurrencia, con una base vacía por revisión.
python scripts/medir_stk09c.py --concurrencia --ventas 0 --clientes 0 --muestras 15 \
  --postgres "$STK09C_PG_CONC"
```

Para Chromium, preparar una SQLite sintética nueva por revisión con `python scripts/medir_stk09c.py --ventas 1000 --clientes 100 --sqlite /ruta/nueva.sqlite3 --solo-datos`. Usar `--arbol "$base"` para la base. Arrancar Django local apuntando a ese archivo y ejecutar `node scripts/medir_pos_stk09c.mjs --url http://127.0.0.1:8093 --cdn /ruta/copias-cdn --muestras 7`. Las copias de Bootstrap 5.3.9, Bootstrap Icons 1.11.0 y su WOFF2 son exactas. Chromium valida los atributos SRI del HTML. `node tests/browser/buscador-productos.mjs` hace 100 búsquedas cronometradas por tamaño y 25 mediciones visuales.

## Planes PostgreSQL e índices

Se capturaron `EXPLAIN (ANALYZE, BUFFERS)` sobre SELECT del historial, estadísticas, catálogo, búsqueda y ficha. Con 50.000 ventas, el agregado consolidado usa un escaneo secuencial con agregación por operador, método, estado y período. Una consulta base dedicó 70,43 ms a ese plan. El historial filtrado usó el índice FK de usuario mediante bitmap para agregar y el índice descendente de fecha e ID para paginar. Para deuda, caja e identidad se inventariaron las restricciones, el índice de caja abierta por propietario, las FK de sesión, el índice de cuentas por cliente y estado, el de abonos por cuenta y fecha, y los índices de identidad normalizada.

| Prueba de un plan a 50.000 ventas | Antes | Después | Decisión |
| --- | ---: | ---: | --- |
| Métodos históricos distintos, índice parcial de método | 48,01 ms, 1.376 bloques de tabla en caché | 0,17 ms, `Index Only Scan`, 16 KiB | Diferir. La muestra solo tenía dos filas históricas. El costo sobre escrituras y el efecto sobre p95 de la página merecen una selección histórica representativa antes de una migración. |
| 50 ventas recientes de un usuario, índice `(usuario_id, fecha DESC, id DESC)` | 0,86 ms, 196 bloques en caché | 0,49 ms, 51 bloques, 1,97 MiB | Descartar por ahora. El plan existente ya es rápido para el volumen medido y el índice agrega mantenimiento a cada venta. |

Los dos índices se crearon en una transacción de una base sintética y se retiraron con `ROLLBACK`. La rama usa la migración `0030_eliminacion_controlada`. Los tiempos de una sola toma de plan son sensibles a la carga del host. En la medición base de Estadísticas, la misma consulta de métodos históricos registró 9,57 ms.

## Navegador y recursos

Chromium 156.0.8078.79, siete lecturas por perfil y Django con SQLite temporal. El reloj de detalle empieza al pasar de venta rápida a detallada. El POS es utilizable cuando se habilita el formulario. Se registró el primer foco del monto y el fin de DOMContentLoaded. Las copias exactas del CDN hacen comparables los recursos y desactivan la caché HTTP durante el ensayo con Playwright. Se midió la revalidación 304 por separado. El ensayo lento limita las respuestas no interceptadas a 1,6 Mbit/s y usa 150 ms simulados. Los recursos CDN interceptados no incluyen la latencia externa real.

| Perfil | TTFB p50 / p95 | DOMContentLoaded p50 / p95 | POS listo p50 / p95 | Foco del monto p50 / p95 | Catálogo listo p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local | 29,90 / 81 → 21 / 106,20 | 342,90 / 602,30 → 264,10 / 410,10 | 337,50 / 596,50 → 262,60 / 408,50 | 336,80 / 595,90 → 262,10 / 408 | 213,30 / 361,70 → 249,40 / 361,60 |
| 80 ms, 10 Mbit/s | 33,50 / 113 → 18,20 / 47,80 | 540,30 / 681,80 → 483,90 / 615 | 537,50 / 678 → 482 / 613 | 536,10 / 676,90 → 481,50 / 612,30 | 1.080 / 1147,90 → 331,80 / 481,10 |
| 150 ms, 1,6 Mbit/s | 41,50 / 81,20 → 16 / 39,80 | 1158,70 / 1230,10 → 1126,10 / 1168,30 | 1157,40 / 1.229 → 1124,70 / 1162,40 | 1156,40 / 1228,50 → 1124,20 / 1161,40 | 3274,70 / 3334,70 → 726 / 748,90 |

Los tiempos están en milisegundos. La variación del HTML inicial mide ruido de ejecución y red simulada. El cambio de la rama se aplica a la respuesta del catálogo que se solicita al entrar al modo detallado. En red local, la mediana de la carga del catálogo subió de 213 a 249 ms y el p95 fue prácticamente igual. El máximo de tareas largas observado fue dos en la base y cero en la rama. La prueba del POS comprobó códigos con ceros iniciales, sufijo Enter, lecturas consecutivas, códigos desconocidos y ausencia de registros involuntarios.

| Recursos del POS | Base | Final |
| --- | ---: | ---: |
| Solicitudes HTTP iniciales | 16 | 16 |
| Solicitudes HTTP acumuladas con catálogo | 18 | 18 |
| HTTP por entrada de búsqueda | 0 | 0 |
| HTML inicial en bytes | 27.013 | 27.013 |
| CSS inicial en bytes | 375.961 | 375.961 |
| JavaScript inicial en bytes | 147.280 | 147.280 |
| Cuerpos transferidos durante el inicio en bytes | 681.018 | 681.018 |
| JSON transferido para 5.000 productos en bytes | 543.916 | 46.724 |
| Cuerpos transferidos hasta catálogo listo en bytes | 1.234.413 | 737.221 |

El total hasta el catálogo añade los 9.479 B del módulo del buscador. Los cuerpos transferidos excluyen encabezados y las copias CDN se sirvieron sin compresión de borde. Gzip usa relleno aleatorio y el tamaño final varía ligeramente entre respuestas.

## Comparación del servidor

PostgreSQL 15.20 con 50.000 ventas adicionales y 20.000 clientes adicionales. La tabla usa corridas consecutivas y sin otras suites en ejecución. La búsqueda de productos se midió en Chromium y reporta cero SQL por tecla.

| Operación | p50 base, ms | p50 final, ms | p95 base, ms | p95 final, ms | SQL base | SQL final |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Inicio del vendedor | 20,00 | 20,20 | 22,70 | 25,12 | 10 | 10 |
| POS, HTML inicial | 10,28 | 9,85 | 13,01 | 11,68 | 6 | 6 |
| Catálogo, cuerpo sin compresión | 23,19 | 21,49 | 25,66 | 24,13 | 5 | 5 |
| Catálogo, cliente acepta gzip | 21,08 | 26,79 | 24,19 | 46,49 | 5 | 5 |
| Catálogo, revalidación 304 | 21,98 | 23,18 | 31,46 | 25,79 | 5 | 5 |
| Venta rápida en efectivo | 16,06 | 15,74 | 30,02 | 18,95 | 12 | 12 |
| Venta rápida con tarjeta | 22,75 | 14,65 | 48,58 | 18,98 | 12 | 12 |
| Venta rápida por transferencia | 19,27 | 14,08 | 29,41 | 19,40 | 12 | 12 |
| Venta detallada | 19,07 | 16,35 | 25,91 | 18,74 | 14 | 14 |
| Registro de fiado | 61,20 | 59,46 | 71,66 | 68,27 | 15 | 15 |
| Registro de abono | 19,40 | 19,24 | 22,41 | 23,83 | 12 | 12 |
| Consulta de caja | 17,74 | 17,60 | 21,49 | 19,89 | 9 | 9 |
| Cierre de caja | 21,74 | 22,03 | 24,63 | 27,29 | 13 | 13 |
| Historial filtrado | 69,71 | 69,55 | 88,18 | 88,15 | 12 | 12 |
| Historial, mantenimiento habilitado | 105,43 | 100,53 | 135,23 | 124,17 | 24 | 24 |
| Inicio administrativo | 40,77 | 39,02 | 101,25 | 53,06 | 12 | 12 |
| Estadísticas consolidadas, 367 días | 82,86 | 81,94 | 104,53 | 102,05 | 12 | 12 |
| Estadísticas individuales, 367 días | 57,81 | 59,00 | 84,23 | 115,80 | 12 | 12 |
| Estadísticas de un día | 48,25 | 45,56 | 63,40 | 53,86 | 12 | 12 |
| Estadísticas semanales | 45,42 | 47,78 | 62,42 | 56,59 | 12 | 12 |
| Estadísticas mensuales | 51,28 | 51,09 | 71,70 | 59,20 | 12 | 12 |
| Búsqueda exacta de clientes | 13,89 | 14,31 | 16,30 | 21,74 | 6 | 6 |
| Búsqueda aproximada de clientes | 14,65 | 14,37 | 18,50 | 17,95 | 6 | 6 |
| Directorio de clientes | 33,38 | 34,26 | 39,79 | 75,22 | 8 | 8 |
| Ficha de cliente | 43,11 | 43,36 | 55,64 | 52,16 | 12 | 12 |
| Panel de fiados | 51,03 | 50,03 | 77,03 | 85,34 | 9 | 9 |
| Recuperación idempotente de venta | 9,61 | 10,46 | 14,73 | 12,29 | 7 | 7 |
| Búsqueda local, 531 productos | 0,10 | 0,10 | 3,50 | 4,70 | 0 | 0 |
| Búsqueda local, 5.000 productos | 0,60 | 0,60 | 7,50 | 4,40 | 0 | 0 |

CPU medio por catálogo con gzip negociado 16,75 → 21,83 ms. RSS máximo del proceso de medida 181.440 → 180.304 KiB e incluye la población de la base. El HTTP 304 sigue consultando el catálogo actualizado y devuelve un cuerpo vacío.

El p95 del directorio en PostgreSQL pasó de 39,79 a 75,22 ms, con p50 de 33,38 a 34,26 ms y ocho consultas en ambas corridas. La consulta principal conservó el plan y registró 2,49 → 2,40 ms en EXPLAIN. El p95 de estadísticas individuales también aumentó con p50 y SQL prácticamente iguales. Estas variaciones de latencia quedan registradas para contrastarlas bajo carga representativa.

Las ventas rápidas y detalladas y las estadísticas consolidadas de 50.000 ventas cumplieron los p95 orientativos. La búsqueda con 531 y 5.000 productos también cumplió sus metas locales.

| Lecturas en SQLite con 10.000 ventas | p50 base → final, ms | p95 base → final, ms | CPU medio base → final, ms | SQL base → final |
| --- | ---: | ---: | ---: | ---: |
| Directorio de clientes | 417,32 → 148,38 | 480,96 → 176,44 | 421,41 → 152,32 | 8 → 8 |
| Ficha de cliente | 54,41 → 36,92 | 90,18 → 43,42 | 59,03 → 37,74 | 12 → 12 |
| Catálogo, cuerpo sin compresión | 23,22 → 22,83 | 29,79 → 43,12 | 24,23 → 24,73 | 5 → 5 |
| Catálogo, cliente acepta gzip | 24,49 → 24,67 | 31,79 → 30,79 | 24,94 → 25,30 | 5 → 5 |
| Historial filtrado | 47,62 → 41,97 | 82,59 → 58,85 | 51,88 → 43,97 | 12 → 12 |
| Historial, mantenimiento habilitado | 64,75 → 66,70 | 77,90 → 80,11 | 66,08 → 68,54 | 24 → 24 |

| Escalabilidad a 100.000 ventas en PostgreSQL | p50 base → final, ms | p95 base → final, ms | SQL base → final |
| --- | ---: | ---: | ---: |
| Estadísticas consolidadas, 367 días | 134,46 → 325,30 | 332,92 → 389,21 | 12 → 12 |
| Estadísticas individuales, 367 días | 93,55 → 189,07 | 134,10 → 246,62 | 12 → 12 |
| Historial filtrado | 98,19 → 211,33 | 131,78 → 407,12 | 12 → 12 |

Las mediciones de 100.000 ventas se realizaron con distintas cargas de fondo en el host. Exploran el costo de escala y las diferencias de pared entre ellas no se atribuyen a la rama. La meta orientativa de 300 ms aplica a 50.000 ventas. Los períodos amplios conservan todas las filas permitidas.

CPU medio del agregado consolidado 32,84 → 37,79 ms y RSS máximo del proceso 282.120 → 282.444 KiB a 100.000 ventas.

## Concurrencia PostgreSQL

Se lanzaron 15 operaciones por participante y cinco recorridos. Las celdas muestran operaciones por segundo, p50/p95 total en ms y p95 del SELECT FOR UPDATE en ms. Este último incluye la espera, el recorrido SQL y su ida y vuelta. Las dos corridas se hicieron con otra actividad en el host. Las latencias sirven para observar contención bajo estrés. La tasa es una observación local y depende de la carga concurrente.

| Recorrido | Operadores | Base ops/s · p50/p95 · bloqueo p95 | Final ops/s · p50/p95 · bloqueo p95 |
| --- | ---: | ---: | ---: |
| Ventas en cajas distintas | 1 | 31,20 · 18,55/63,12 · 6,05 | 17,90 · 39,97/158,28 · 43,35 |
| Ventas en cajas distintas | 2 | 34,70 · 58,08/84,60 · 61,77 | 13,60 · 125,90/309,25 · 118,98 |
| Ventas en cajas distintas | 5 | 33,20 · 130,09/211,94 · 184,41 | 12,00 · 316,38/761,23 · 661,46 |
| Ventas en cajas distintas | 10 | 31,90 · 303,92/378,99 · 336,90 | 9,50 · 738,31/3395,45 · 3300,70 |
| Ventas en una misma caja | 1 | 33,00 · 17,84/61,65 · 33,38 | 17,30 · 50,40/116,96 · 10,42 |
| Ventas en una misma caja | 2 | 32,70 · 64,59/94,49 · 57,64 | 12,40 · 137,18/221,89 · 110,03 |
| Ventas en una misma caja | 5 | 30,10 · 159,86/254,19 · 197,98 | 15,10 · 292,46/530,78 · 471,00 |
| Ventas en una misma caja | 10 | 20,30 · 429,15/751,08 · 683,94 | 21,80 · 422,99/696,42 · 663,25 |
| Fiados del mismo cliente | 1 | 26,40 · 24,48/69,51 · 5,32 | 9,20 · 103,40/168,32 · 44,50 |
| Fiados del mismo cliente | 2 | 14,80 · 103,33/255,81 · 163,10 | 7,70 · 219,69/608,05 · 194,39 |
| Fiados del mismo cliente | 5 | 8,70 · 539,97/896,79 · 753,48 | 9,90 · 495,93/591,92 · 483,79 |
| Fiados del mismo cliente | 10 | 8,60 · 1048,59/1681,81 · 1502,39 | 7,80 · 1170,00/2072,62 · 1882,17 |
| Abonos en cuentas distintas | 1 | 8,50 · 105,13/197,82 · 51,03 | 15,70 · 68,27/94,08 · 39,25 |
| Abonos en cuentas distintas | 2 | 6,80 · 265,21/508,82 · 272,75 | 13,50 · 140,66/199,15 · 104,51 |
| Abonos en cuentas distintas | 5 | 8,40 · 525,47/1008,38 · 874,18 | 14,10 · 347,53/547,74 · 488,01 |
| Abonos en cuentas distintas | 10 | 8,70 · 1162,51/1380,83 · 1264,25 | 11,30 · 824,42/1150,18 · 1041,85 |
| Abonos en una misma cuenta | 1 | 12,10 · 68,17/162,16 · 43,08 | 7,50 · 108,52/299,59 · 51,86 |
| Abonos en una misma cuenta | 2 | 10,40 · 185,19/272,82 · 150,56 | 8,80 · 213,81/356,83 · 203,25 |
| Abonos en una misma cuenta | 5 | 9,60 · 420,25/822,27 · 665,51 | 11,70 · 391,59/622,98 · 524,80 |
| Abonos en una misma cuenta | 10 | 9,40 · 1074,91/1305,97 · 1196,35 | 10,90 · 802,58/1493,48 · 1335,71 |

Se comprobaron 1.350 operaciones exitosas por revisión con importes exactos, sin duplicados, conflictos ni interbloqueos. Un reintento por caso recuperó el registro original. Con diez participantes, la espera concentra buena parte de la latencia. Para el volumen inicial se conserva el bloqueo global. Si el uso real llega a varios operadores registrando de forma sostenida, conviene repetir la carga con el patrón de la tienda antes de diseñar un orden de bloqueos más granular.

## Validación

| Validación | Resultado |
| --- | --- |
| SQLite, memoria compartida | 418 aprobadas y 10 omitidas |
| SQLite, archivo | 418 aprobadas y 10 omitidas |
| PostgreSQL 15.20 | 427 aprobadas y 1 omitidas |
| Chromium con Django real | Login, experiencia de vendedor, POS, historial, cajas, abonos, fiados, clientes, estadísticas y limpieza. Ambos temas y anchos principales de 390 y 1366 px en los recorridos correspondientes. |
| Google Apps Script | 8 simulaciones aprobadas |
| Django y dependencias | pip check, check, makemigrations --check --dry-run, migración desde cero, collectstatic y findstatic aprobados |
| Lint | Flake8, Black y comprobación de la línea base aprobados |

Las omisiones de SQLite corresponden a pruebas específicas de PostgreSQL. En PostgreSQL se omite el caso específico del bloqueo de SQLite. Las suites comparan importes, permisos, aislamiento, ventas anuladas, liquidaciones, saldos auditados, consolidaciones y claves retiradas. Las pruebas explícitas de gzip verifican el contenido idéntico al descomprimir, el rechazo de gzip con calidad cero, encabezados privados y revalidación.

## Render, Supabase y trabajo posterior

Gunicorn se inicia con el comando existente del repositorio. En tres arranques locales por perfil, el worker consumió unos 106 MiB de RSS tanto con un hilo como con dos. La mediana observada hasta el primer HTTP 200 fue 5,25 s con un hilo y 7,39 s con dos. El banco de pruebas ejecutaba otras tareas, lo que limita la comparación de latencias entre perfiles. Para STK-11B, partir con un worker `sync` y medir un worker con dos hilos bajo carga sintética antes de aumentar concurrencia. Registrar RSS de los workers, tiempo hasta el primer 200, conexiones activas, p95 y errores. Cada hilo puede mantener una conexión Django. El ajuste actual de PostgreSQL conserva conexiones hasta 600 s y habilita comprobaciones de salud. Validar primero una conexión de sesión con el pooler en una instancia autorizada de pruebas y escoger el tiempo de persistencia según el tiempo de inactividad del pooler. Si se evalúa modo de transacciones, verificar cursores de servidor y el comportamiento de las conexiones antes de adoptarlo. Los arranques en frío del plan gratuito dependen del proveedor.

Mantener SRI y comprobar `collectstatic`, `findstatic` y encabezados de estáticos al validar producción. El POS carga Bootstrap y Bootstrap Icons. ZXing está en edición de facturas. Se encontró una rama opcional de SortableJS en el script heredado del dashboard y no aparece en el recorrido medido. La validación de recursos en el despliegue debe contrastar CDN real y copias versionadas con caché fría y caliente antes de incorporar archivos de terceros.

Los pendientes de identidad entre pestañas, cierre de sesión, protección frente a intentos de autenticación, permisos y consistencia de RUT corresponden a STK-10. Configuración real, respaldos, restauración, monitoreo, correos y latencias externas corresponden a STK-11B. Los datos de prueba, catálogo comercial y puesta en marcha corresponden a STK-12. El lector se emuló con eventos de teclado y sufijo Enter en Chromium. La comprobación con el lector físico queda pendiente.

Las metas locales del POS y las comprobaciones financieras permiten pasar a la validación comercial. Antes de la puesta en marcha quedan por medir la latencia de Render y Supabase en una instancia autorizada de pruebas y verificar el lector físico.
