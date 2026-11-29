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
