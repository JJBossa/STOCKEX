# STK-10B · Progreso

Rama `fix/stk-10b-validaciones-prevencion`. Base `845128fcdbab11b7683e1bd0a20f4c6d7de26106`, merge del PR #24 de STK-10A. Se actualizó `origin/main` con el árbol limpio y se revisaron las guías de STK-10A, STK-09C, STK-09B1B/C/D y STK-09B3.

## A · Diagnóstico

| Prioridad | Hallazgo | Reproducción |
| --- | --- | --- |
| P1 | La importación pierde su referencia y conteos al perder el POST, cambiar de sesión o guardar una segunda importación. | La referencia se genera después de la escritura y el GET lee un único comprobante de la sesión. La misma vista previa confirmada dos veces devuelve dos referencias y conteos diferentes. |
| P1 | Un RUT inválido entra por administración y los formatos equivalentes pueden duplicar la identidad. | El alta administrativa guarda el texto del formulario. La edición y Django Admin aplican la unicidad sobre el texto literal. POS sí comprueba dígito y clave normalizada. |
| P2 | El POS pierde el carrito detallado sin guardar al recargar o abandonar la página. | El carrito vive en memoria antes del envío, salvo cuando forma parte de un alta rápida pendiente. El intento de venta enviado ya dispone de recuperación. |

Se identificaron los controles de CLP entero, límites, productos activos, precio vigente, bloqueo financiero, caja esperada, claves por actor y recuperación de registros retirados. La validación debe comprobarlos antes de considerar cambios al núcleo. Se inició la línea base de SQLite compartida, SQLite en archivo y PostgreSQL 15 en bases desechables.

## B · Importación y formularios

- La migración aditiva `0031` registra una referencia al generar una vista previa válida. La confirmación conserva el resultado bajo el bloqueo de importadores y en la misma transacción que los cambios de catálogo. El responsable puede consultar su historial en otra sesión.
- El alta, la edición y Django Admin validan el RUT normalizado. La edición permite conservar sin cambios un RUT histórico. La alta administrativa web exige la clave generada y la cuenta del formulario. POS conserva su flujo de coincidencias y recuperación.
- Los formularios muestran el error de RUT y del límite en su campo. Productos informa las dos relaciones de precios inválidas. Categorías valida el color y el identificador enviado.
- La línea base reprodujo 418 aprobadas y 10 omitidas en cada SQLite, y 427 aprobadas y 1 omitida en PostgreSQL 15. Las pruebas de regresión y las suites finales están en ejecución.

## C · Operación financiera y recuperación

- El POS avisa al salir con líneas sin guardar. Cancelar la salida conserva el carrito. Si ya existe un intento recuperable, el control usa ese intento.
- El comprobante de venta debe coincidir con el total, efectivo recibido, vuelto y contexto de la solicitud. Si llega una respuesta incoherente, el POS conserva la clave hasta que el vendedor consulte el mismo intento.
- Se ejecutó la selección de PostgreSQL 15 para concurrencia, reintentos y recuperación. Pasaron 46 casos y se omitió uno específico de SQLite. Incluye cajas independientes, límites de fiado, abonos, cierre, anulación, mantenimiento, precio vigente y confirmación de Excel desde dos conexiones.
- La primera pasada completa detectó compatibilidad insuficiente con el formulario nativo de alta. Se corrigió con una clave firmada que vincula la cuenta sin cambiar el campo existente. Chromium detectó que el formulario devolvía la cadena `None` como identificador de una categoría nueva al corregir un error. Se corrigió el valor del campo oculto. Las suites finales se repitieron tras ambos cambios.

## D · Validación y entrega

- SQLite en memoria compartida y en archivo obtuvieron 429 aprobadas y 12 omitidas cada una. PostgreSQL 15.20 obtuvo 440 aprobadas y 1 omitida. Google Apps Script obtuvo 8 aprobadas.
- Pasaron ocho guiones de Chromium con Django real. La prueba de pérdida de respuesta cerró Chromium y recuperó el mismo comprobante tras autenticar una sesión nueva. Se guardaron dos capturas sintéticas.
- Pasaron dependencias, comprobaciones de Django, migraciones, estáticos, lint y sintaxis JavaScript. Se mantuvieron los recuentos SQL de los recorridos medidos del POS y cero solicitudes HTTP al buscar o cambiar cantidades.
- La matriz de resultados, las limitaciones y los datos comparativos están en [la documentación definitiva](STK_10B_VALIDACIONES_PREVENCION.md).

## Revisión puntual del vencimiento

Una regresión con dos conexiones PostgreSQL reprodujo el rechazo prematuro en `62cef5b`: el comprobante indicaba vencimiento mientras la confirmación seguía abierta y, al liberarla, el catálogo y el comprobante se guardaban. La consulta ahora distingue el plazo vencido del resultado todavía por verificar. Solo una confirmación evaluada bajo el bloqueo existente puede guardar el rechazo por vencimiento. No se agregaron migraciones ni consultas al comprobante.

La suite focalizada obtuvo 37 aprobadas en PostgreSQL 15.20 y 34 aprobadas con tres omisiones específicas de PostgreSQL en SQLite. Pasaron `pip check`, `manage.py check`, el control de migraciones, `collectstatic`, lint y `git diff --check`.
