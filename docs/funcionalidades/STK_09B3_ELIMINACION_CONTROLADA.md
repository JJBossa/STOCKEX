# STK-09B3 · Eliminación controlada de ventas y cajas de prueba

La rama parte de `89cd914ca4d9ec9197faaa773d2a4e4725f46223` e incorpora STK-09B2 mediante el PR remoto #21. La migración de partida es `0029_consultar_estadisticas`.

## Anulación y eliminación

La anulación es el procedimiento comercial. Conserva el comprobante y su auditoría y excluye la venta de los totales vigentes.

La eliminación definitiva es una acción de mantenimiento para pruebas verificadas por el administrador. Retira el conjunto confirmado de los registros financieros y deja un comprobante independiente. La interfaz carece de una operación de restauración. El historial, Inicio, Estadísticas, Mis ventas, Fiados y los cierres consultan los registros que siguen existiendo.

## Respaldo previo

1. Programa una ventana sin operaciones y comprueba que puedes identificar cada prueba. Conserva una copia de los cierres y comprobantes pertinentes para revisar la selección.
2. Obtén un respaldo completo de PostgreSQL antes de habilitar la limpieza. Puedes usar un respaldo disponible en Supabase o generar un archivo `pg_dump` con una conexión directa o de sesión autorizada. Usa una variable segura para la conexión y conserva el archivo fuera del repositorio.
3. Verifica que el respaldo existe y que permite recuperar el esquema, los registros financieros, la auditoría y las claves retiradas. Cuando uses un archivo de `pg_dump`, revisa el inventario y prueba una restauración en una base desechable y aislada.

```bash
pg_dump --format=custom --no-owner --no-acl --file=stockex-antes-de-limpieza.dump "$STOCKEX_DB_RESPALDO_URL"
pg_restore --list stockex-antes-de-limpieza.dump
pg_restore --exit-on-error --no-owner --no-acl --dbname="$STOCKEX_DB_RESTAURACION_PRUEBA_URL" stockex-antes-de-limpieza.dump
```

Restaura en una base de prueba vacía, con su propia URL. Una eventual recuperación de datos comerciales requiere revisar por separado las operaciones realizadas después del respaldo.

## Activar y desactivar en Render

La variable exacta es `LIMPIEZA_DATOS_PRUEBA_HABILITADA`. Su valor predeterminado es `false`.

1. Con la migración `0030_eliminacion_controlada` aplicada y el respaldo verificado, abre el servicio web de STOCKEX en Render y entra en **Environment**.
2. En **Environment Variables**, agrega o edita `LIMPIEZA_DATOS_PRUEBA_HABILITADA` con el valor `true`. Guarda con la opción que aplica el cambio al servicio y espera a que esté **Live**.
3. En STOCKEX abre **Cuenta → Mantenimiento financiero** y comprueba que aparece **Limpieza de pruebas habilitada**.
4. Después de revisar los comprobantes y antes de comenzar las operaciones comerciales, vuelve a **Environment**, fija el valor en `false`, guarda y espera a que se aplique.
5. Comprueba el estado **Limpieza de pruebas deshabilitada** y que desaparecieron las acciones de eliminación del historial. Los comprobantes de auditoría siguen disponibles para quienes tengan acceso.

## Ventas individuales y múltiples

- Para eliminar una venta, abre su comprobante y pulsa **Eliminar definitivamente**. La primera acción abre la vista previa. Para varias ventas entra en **Historial de ventas**, marca las filas o elige las ventas elegibles de la página actual y pulsa **Revisar eliminación de seleccionadas**.
- Revisa números de venta, fecha, operador, método, importe original, estado, caja y bloqueos. El lote admite hasta 50 ventas visibles y verifica la selección completa.
- Escribe el motivo, marca la declaración de datos de prueba y escribe `ELIMINAR`. Guarda la referencia de solicitud si vas a verificar el resultado posteriormente.
- Desde el comprobante puedes regresar al historial con los filtros y la página de origen.

La venta debe estar anulada con su comprobante, ser financieramente coherente y conservar verificables el autor, el cobro y los ítems. Una caja abierta mantiene su efectivo esperado y recibe una nueva versión del resumen. Las ventas que pertenecen a un cierre requieren revisar la sesión completa. Una venta histórica sin caja puede retirarse si cumple las mismas verificaciones. Una venta fiada puede retirarse individualmente si su única cuenta segura está cancelada, auditada y sin abonos. La conciliación pendiente de cuentas en la caja abierta también bloquea la operación.

## Sesiones completas

1. En **Cuenta → Mantenimiento financiero**, selecciona las cajas cerradas y pulsa **Revisar eliminación de sesiones**. Una caja abierta requiere conciliación y cierre previo por su operador.
2. Revisa las ventas, anulaciones, cuentas, abonos, movimientos y correos asociados. La instantánea del cierre se contrasta con las operaciones y se retira junto con la sesión cuando el conjunto es válido.
3. Si el fiado se originó en A y se abonó en B, sigue **Revisar las cajas vinculadas** y selecciona expresamente A y B. El sistema informa las cajas siguientes si el conjunto está conectado a más sesiones.
4. Confirma el conjunto exacto con el mismo motivo y la misma declaración de datos de prueba.

El máximo es de 10 sesiones y 5.000 registros financieros relacionados por solicitud. Se conservan los cierres no seleccionados, las fichas de clientes y las consolidaciones. Se bloquean las cuentas sin origen verificable y los abonos sin caja o clave reconocible. Las cajas compartidas históricas requieren una instantánea conciliable.

### Correos de cierre

Se admite retirar un correo pendiente o fallido definitivo únicamente si su registro acredita que nunca se intentó, reservó, autorizó, confirmó ni recuperó. Cualquier rastro de procesamiento, intento o envío bloquea el conjunto. Se conserva la trazabilidad de correos enviados e inciertos. En PostgreSQL las filas de correo se bloquean antes de revalidar, de forma que el procesador concurrente y la eliminación compiten por la misma fila.

## Permisos, relaciones y concurrencia

La migración aditiva `0030_eliminacion_controlada` crea la auditoría y el registro técnico de claves retiradas. También asigna mediante suma de permisos los códigos `inventario.eliminar_ventas_definitivamente` e `inventario.limpiar_sesiones_prueba` al grupo Administrador. `crear_grupos_permisos` incluye ambos. El servidor exige rol administrativo y consulta de ventas. Para sesiones solicita además consulta de cierres, cuentas por cobrar y correos. La reversión está protegida si existen comprobantes o claves retiradas.

| Relación original | Protección y tratamiento |
| --- | --- |
| `ItemVenta.venta` y `RegistroVenta.venta` | `CASCADE`. Retiro explícito y comprobado antes de la venta |
| `AnulacionVenta.venta` y `CuentaPorCobrar.venta` | `PROTECT`. Se validan y retiran como parte del mismo conjunto |
| `PagoCliente.cuenta_por_cobrar` y `PagoCliente.sesion_caja` | `PROTECT`. Aplican coherencia de cuenta y selección expresa de las dos cajas |
| `Venta.sesion_caja`, `MovimientoCaja.sesion` y `EnvioCierreCaja.sesion` | `PROTECT`. La limpieza completa retira primero las dependencias permitidas |
| `Devolucion.venta` e `ItemDevolucion.item_venta` | `CASCADE`. Bloquean la operación para preservar el historial de devoluciones |
| `Cotizacion.convertida_en_venta` y `MovimientoLote.venta` | `SET_NULL`. Bloquean la operación para conservar sus relaciones |
| Productos, usuarios y clientes | Permanecen en la base con sus configuraciones y referencias externas |

La página firma sus identificadores habilitados. La vista previa dura diez minutos y vincula al administrador, los identificadores exactos, el tipo de operación, las relaciones y el estado. Las acciones de revisión y confirmación requieren POST y CSRF. El servidor revalida la vista previa con `transaccion_caja`, escribe el comprobante y las constancias y borra en orden de dependencias dentro de la misma transacción. Un cambio concurrente o un fallo revierte el conjunto.

## Idempotencia y auditoría

Las claves de ventas, abonos, movimientos, aperturas y cierres retirados conservan una huella SHA-256 con su ámbito original. La comprobación se realiza bajo el bloqueo financiero aunque el mantenimiento esté deshabilitado. Un reintento antiguo recibe HTTP 410 con `operacion_retirada`. Las constancias excluyen importes, datos de clientes y las claves en claro.

La misma solicitud de eliminación ya confirmada devuelve su comprobante. Usa la referencia de la vista previa para consultarlo si se pierde la respuesta. La auditoría registra actor, fecha y hora, motivo, operación, identificadores retirados por clase, cantidad, importe original y resultado. Las transacciones fallidas conservan el conjunto original. La auditoría tiene lectura administrativa y queda fuera de las estadísticas comerciales.

## Pruebas y evidencia

| Suite completa | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria | 417 | 10 |
| SQLite en archivo | 417 | 10 |
| PostgreSQL 15.20 local | 426 | 1 |
| Simulaciones de Google Apps Script | 8 | 0 |

En SQLite se omitieron diez casos exclusivos de bloqueo de PostgreSQL. En PostgreSQL se omitió una prueba específica del bloqueo de SQLite. Los cuatro escenarios nuevos de concurrencia pasaron en PostgreSQL. Se verificaron instalación desde cero, actualización con datos históricos y protección de reversión con auditoría o claves. Pasaron `pip check`, `manage.py check`, `makemigrations --check --dry-run`, las comprobaciones de estáticos, Flake8, Black y el lint existente.

Chromium 156 validó la limpieza en tema claro y oscuro a 390 y 1366 px. También pasaron las pruebas de navegador de Historial y POS.

Se usó Chromium con Django real y datos sintéticos. La prueba revisa el acceso individual, el lote de ventas, los filtros al regresar, la confirmación, las dependencias entre cajas, la recuperación del comprobante y la ausencia de acciones de limpieza en Mis ventas.

| Captura | Vista |
| --- | --- |
| [Detalle de venta](stk09b3/01-detalle-venta.webp) | Acción individual |
| [Selección múltiple](stk09b3/02-seleccion-multiple.webp) | Selección de la página e importe original |
| [Confirmación móvil](stk09b3/03-confirmacion-movil-oscura.webp) | 390 px, tema oscuro |
| [Cajas vinculadas](stk09b3/04-cajas-vinculadas.webp) | Dependencia de abonos entre sesiones |
| [Comprobante de sesiones](stk09b3/05-comprobante-de-sesiones.webp) | Auditoría y referencias retiradas |

Para repetir Chromium, habilita la variable únicamente en un Django de pruebas con una SQLite nueva, ejecuta `migrate` y carga `tests.browser.limpieza_financiera_django.preparar_datos()`. Con el servidor local disponible, ejecuta `node tests/browser/limpieza-financiera.mjs`. `STOCKEX_BROWSER_URL` identifica el servidor y `STOCKEX_CAPTURAS` guarda las imágenes.

## Alcance de mantenimiento

El administrador identifica las operaciones de prueba de cada conjunto. Los datos históricos ambiguos, los vínculos con inventario, los correos con actividad, las cuentas inconsistentes y las sesiones relacionadas que exceden el límite requieren revisión antes de cualquier intervención.
