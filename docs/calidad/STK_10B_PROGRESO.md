# STK-10B · Progreso

Rama `fix/stk-10b-validaciones-prevencion`. Base `845128fcdbab11b7683e1bd0a20f4c6d7de26106`, merge del PR #24 de STK-10A. Se actualizó `origin/main` con el árbol limpio y se revisaron las guías de STK-10A, STK-09C, STK-09B1B/C/D y STK-09B3.

## A · Diagnóstico

| Prioridad | Hallazgo | Reproducción |
| --- | --- | --- |
| P1 | La importación pierde su referencia y conteos al perder el POST, cambiar de sesión o guardar una segunda importación. | La referencia se genera después de la escritura y el GET lee un único comprobante de la sesión. La misma vista previa confirmada dos veces devuelve dos referencias y conteos diferentes. |
| P1 | Un RUT inválido entra por administración y los formatos equivalentes pueden duplicar la identidad. | El alta administrativa guarda el texto del formulario. La edición y Django Admin aplican la unicidad sobre el texto literal. POS sí comprueba dígito y clave normalizada. |
| P2 | El POS pierde el carrito detallado sin guardar al recargar o abandonar la página. | El carrito vive en memoria antes del envío, salvo cuando forma parte de un alta rápida pendiente. El intento de venta enviado ya dispone de recuperación. |

Se identificaron los controles de CLP entero, límites, productos activos, precio vigente, bloqueo financiero, caja esperada, claves por actor y recuperación de registros retirados. La validación debe comprobarlos antes de considerar cambios al núcleo. Se inició la línea base de SQLite compartida, SQLite en archivo y PostgreSQL 15 en bases desechables.
