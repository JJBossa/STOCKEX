# STK-10H.2 · Implementación y verificación

La rama `feat/stk-10h2-optimizacion-fiados-abonos` parte de `main` en `58c28d5`.

## Decisiones técnicas

- El panel clasifica por titular consolidado y reutiliza la auditoría de STK-07A. Las cuentas inconsistentes permanecen en **Con deuda** aunque el saldo registrado sea cero. **Saldados** exige al menos un fiado pagado.
- La selección de titulares con deuda se calcula en una subconsulta sobre la cartera. El listado pagina de a 30 clientes y el selector de cuentas de a 50. La clasificación incluye las cuentas de las fichas vinculadas y mantiene acotado el número de consultas por página.
- El diálogo obtiene las cuentas pagables mediante GET paginado. La confirmación utiliza el POST de STK-07A, el almacenamiento de recuperación de STK-07B y los componentes de STK-10H.1A. Una confirmación financiera seguida de un error de lectura permite repetir exclusivamente el GET. El fragmento devuelve los indicadores, las filas y la página efectiva calculados por el servidor.
- La migración aditiva `0039_archivo_fiados` incorpora una marca de archivo en el cliente. El archivo administrativo valida nuevamente saldo, titularidad y conciliación bajo el bloqueo financiero. Una venta fiada nueva restablece la ficha en la misma transacción que crea la deuda. Las acciones administrativas confirmadas quedan en `django_admin_log`.
- La eliminación reutiliza la confirmación de Clientes y verifica las relaciones antes de borrar dentro del bloqueo. Si una ficha conserva historial, el flujo explica qué la protege y ofrece el archivo cuando es elegible.

## Recorridos y evidencia visual

| Perfil y recorrido | Antes | Después |
| --- | --- | --- |
| Vendedor · panel | [390 px](stk_10h2_capturas/antes/panel-vendedor-390.png) · [1366 px](stk_10h2_capturas/antes/panel-vendedor-1366.png) | [390 px](stk_10h2_capturas/despues/panel-vendedor-390.png) · [1366 px](stk_10h2_capturas/despues/panel-vendedor-1366.png) |
| Vendedor · abonar | [390 px](stk_10h2_capturas/antes/abono-vendedor-390.png) · [1366 px](stk_10h2_capturas/antes/abono-vendedor-1366.png) | [390 px](stk_10h2_capturas/despues/abono-vendedor-390.png) · [1366 px](stk_10h2_capturas/despues/abono-vendedor-1366.png) |
| Administrador · panel | [390 px](stk_10h2_capturas/antes/panel-administrador-390.png) · [1366 px](stk_10h2_capturas/antes/panel-administrador-1366.png) | [390 px](stk_10h2_capturas/despues/panel-administrador-390.png) · [1366 px](stk_10h2_capturas/despues/panel-administrador-1366.png) |
| Administrador · abonar | [390 px](stk_10h2_capturas/antes/abono-administrador-390.png) · [1366 px](stk_10h2_capturas/antes/abono-administrador-1366.png) | [390 px](stk_10h2_capturas/despues/abono-administrador-390.png) · [1366 px](stk_10h2_capturas/despues/abono-administrador-1366.png) |

- El vendedor usa **Con deuda → Registrar abono → Confirmar abono**. Después del pago final, accede a **Saldados → Ver historial**.
- El administrador usa **Saldados → Ver historial → Eliminar cliente**. Si hay historial protegido, puede elegir **Archivar en Fiados → Confirmar archivo**. Para volver a mostrar una ficha, usa **Archivados → Ver historial → Restaurar en Fiados**.
- [Diálogo a 320 px en oscuro, texto al 125 % y altura reducida](stk_10h2_capturas/despues/abono-vendedor-320-oscuro-125.png).
- [Consulta administrativa de archivados](stk_10h2_capturas/despues/archivados-administrador-1366.png).

## Verificación de integridad

Las ventas, cuentas y abonos de prueba son sintéticos. Las pruebas verifican el saldo del titular desde fichas vinculadas, los límites por cuenta, la sesión de caja, la idempotencia y el bloqueo concurrente. También comprueban la reaparición por nuevo crédito, las restricciones de archivo y eliminación, los permisos del vendedor, el token CSRF, la corrección de la última página y los cierres de caja existentes.

El abono conserva su sesión, responsable y forma de pago. El flujo del panel trata el saldo previsto como una ayuda visual y toma el saldo definitivo de la consulta del servidor. El historial conserva los documentos, fechas, referencias y registros de caja de STK-07A.

## Resultados de las pruebas

| Verificación | Resultado |
| --- | --- |
| Suite completa SQLite | 639 aprobadas y 22 omitidas |
| Suite completa PostgreSQL 15.20 | 660 aprobadas y una omitida. La limpieza automática dejó un aviso por conexiones pendientes. Se verificó la eliminación de la base temporal después de la suite |
| Pruebas focalizadas de interfaz, administración y concurrencia después del ajuste de consultas | 12 aprobadas en SQLite y 12 en PostgreSQL |
| Navegador Chromium 156, Vendedor y Administrador | 20 combinaciones de ancho, tema y perfil. Flujos de abono directo, respuesta perdida, refresco de solo lectura, archivo, restauración y eliminación verificados |
| Suite de navegador de Caja y POS | 18 recorridos aprobados, incluidos abonos desde la cuenta, cierres, CSRF, recuperación y consolidación |
| Migración desde 0038 con datos sintéticos | 0039 conservó el cliente, la cuenta, el abono y el saldo en ambos motores |
| Controles estáticos | Django `check`, `makemigrations --check --dry-run`, `pip check`, Flake8 y Black mediante `scripts/check_lint.py`, sintaxis de JavaScript y `git diff --check` |

## Rendimiento y consultas

Se compararon peticiones de un administrador autenticado con el cliente Django en una base de 300 clientes, 1.200 cuentas y 750 abonos sintéticos iniciales. Se actualizaron las estadísticas de ambos motores y se tomaron ocho muestras por operación después de dos calentamientos. PostgreSQL 15.20 usó JIT desactivado para la medición. Los tiempos corresponden al servidor en el entorno Cloud compartido. La tabla muestra mediana y máximo en milisegundos.

| Operación | SQLite antes → después | PostgreSQL antes → después | SQL por petición |
| --- | ---: | ---: | ---: |
| Con deuda | 101,59 / 269,51 → 134,52 / 260,95 | 6.991,03 / 12.294,95 → 175,67 / 331,17 | 6 → 6 |
| Todos | 92,71 / 110,77 → 111,35 / 383,44 | 103,29 / 110,19 → 188,02 / 239,72 | 6 → 6 |
| Búsqueda y orden por saldo | 109,01 / 283,94 → 141,73 / 217,03 | 328,63 / 479,23 → 195,17 / 336,61 | 7 → 7 |
| Ficha del cliente | 46,30 / 64,33 → 72,76 / 79,03 | 46,17 / 73,12 → 65,43 / 87,05 | 6 → 6 |
| POST de abono | 11,59 / 45,07 → 40,43 / 80,35 | 17,78 / 48,44 → 34,89 / 43,93 | 12 → 12 |
| Consulta de cuentas pagables | 11,79 / 42,43 | 14,80 / 28,23 | 5 |
| Refresco del listado | 108,11 / 157,75 | 186,50 / 343,30 | 6 |

La consulta **Con deuda** en PostgreSQL mejora al seleccionar todos los titulares en una subconsulta común para el conteo de páginas. Las medianas de las lecturas en SQLite y de **Todos** en PostgreSQL aumentaron en esta medición. El flujo con una cuenta pasa de tres GET y un POST a dos GET y un POST, contando desde el panel hasta el refresco confirmado. La suite limita el coste de consultas de la paginación y del refresco cuando un pago elimina la última fila de una página.

## Alcance de la verificación visual

La matriz usa Chromium con tamaños de vista emulados de 320, 390, 768, 950 y 1366 px, temas claro y oscuro y texto al 125 %. Se reduce la altura disponible para comprobar el espacio del diálogo con teclado. Queda pendiente la validación en dispositivos físicos con su teclado nativo.

[Guía de Fiados y abonos](../funcionalidades/STK_10H2_FIADOS_ABONOS.md)
