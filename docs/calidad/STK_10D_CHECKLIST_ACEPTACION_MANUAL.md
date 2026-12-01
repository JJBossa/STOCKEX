# Lista de aceptación manual de STOCKEX

Usen una instalación de pruebas con cuentas, productos y clientes ficticios. Anoten lo que ocurrió y marquen **Aprobado**, **Falló** o **Pendiente**. Si algo falla, registren el equipo, el navegador y qué estaban haciendo. Pueden adjuntar una captura sin datos personales. Todas las filas están pendientes de una prueba con personas y equipos del local.

| ID | Rol | Operación | Resultado esperado | Resultado observado | Estado | Observaciones |
| --- | --- | --- | --- | --- | --- | --- |
| M01 | Vendedor | Iniciar sesión en el computador del local y revisar el nombre de la cuenta. | Aparecen Inicio, Punto de venta, Mis ventas, Caja, Fiados, Productos y Cotizaciones según los permisos. | | Pendiente | |
| M02 | Vendedor | Abrir caja con un efectivo inicial conocido. | La pantalla muestra la caja propia y el monto ingresado. | | Pendiente | |
| M03 | Vendedor | Escanear tres productos con el lector físico. Buscar uno también por nombre y SKU. | Se identifica cada producto, incluidos los códigos con ceros al inicio. Se puede corregir una cantidad con el teclado. | | Pendiente | |
| M04 | Vendedor | Hacer una venta rápida y otra detallada con efectivo, tarjeta y transferencia. Escribir primero un importe incorrecto. | La pantalla explica el error y conserva los datos. En efectivo muestra el vuelto correcto. | | Pendiente | |
| M05 | Vendedor | Crear una ficha rápida, registrar una venta fiada y recibir un abono parcial. | El saldo baja por el monto abonado y cada operación tiene comprobante. | | Pendiente | |
| M06 | Vendedor | Hacer una cotización con caja cerrada con una ficha existente y otra con un cliente ocasional. | Ambas aparecen en Mis cotizaciones. El cliente ocasional queda en su cotización. Caja, ventas, stock y deuda conservan sus saldos. | | Pendiente | |
| M07 | Vendedor | Abrir y descargar las cotizaciones en PDF A4 y de 80 mm. Imprimir ambas con la configuración del local. | Se leen vendedor, cliente, fechas, productos, importes en pesos y notas. El papel conserva texto y columnas completos. | | Pendiente | Verificar ancho real, márgenes, escala y corte. |
| M08 | Vendedor | Simular una interrupción de conexión tras enviar una cotización o venta de prueba. Restablecer la conexión y usar Recuperar. | Aparece un único comprobante por envío. El número se conserva al recuperar la operación. | | Pendiente | Usar una red de prueba y una operación ficticia. |
| M09 | Dos vendedores | Utilizar cuentas distintas a la vez. Intentar abrir el enlace de cotización del otro. | Cada vendedor ve sus propias ventas, caja y cotizaciones. El enlace ajeno queda denegado. | | Pendiente | |
| M10 | Vendedor | Registrar un ingreso y un retiro. Revisar efectivo esperado, ingresar conteo, cerrar caja y consultar comprobante. | El efectivo coincide con las operaciones. Si hay diferencia, se solicita una explicación. Una venta nueva queda bloqueada con la caja cerrada. | | Pendiente | |
| M11 | Administrador | Consultar Inicio, Estadísticas, filtros por vendedor, cajas abiertas y cierres. | Cada vendedor se puede revisar por separado. Consultar una caja ajena conserva sus importes y movimientos. | | Pendiente | |
| M12 | Administrador | Crear y editar una categoría y un producto. Importar un Excel de prueba, volver a abrir su comprobante y exportar el catálogo. | Los datos y precios se actualizan según lo confirmado. El comprobante vuelve a abrirse y los archivos se descargan. | | Pendiente | |
| M13 | Administrador | Revisar un par de clientes duplicados, consolidar fichas de prueba y crear un usuario vendedor. | La ficha principal conserva las operaciones correspondientes. La cuenta nueva puede entrar como vendedor. | | Pendiente | |
| M14 | Administrador | Abrir los grupos Inventario, Gestión comercial y Administración avanzada. Consultar cotizaciones de ambos vendedores. | Los enlaces autorizados abren sus páginas. Compras y Devoluciones explican su modo de consulta. Facturas y Reportes muestran sus restricciones. | | Pendiente | |
| M15 | Administrador parcial | Usar una cuenta con permiso para consultar Facturas y sin permiso para otros módulos. | Aparece Facturas y se ocultan los módulos restringidos. Los enlaces directos a módulos ajenos quedan denegados. | | Pendiente | |
| M16 | Ambos | Recorrer menús y formularios con Tab, Enter y Espacio. Cambiar tema y aumentar el zoom al 200 %. | El foco se distingue. Las acciones siguen utilizables y las tablas se pueden desplazar cuando necesitan más espacio. | | Pendiente | Probar en los navegadores y teléfonos reales. |
| M17 | Ambos | Usar los teléfonos del local en la red habitual. Completar una cotización y consultar su PDF. | Se puede abrir el menú, llenar los campos, confirmar y compartir el archivo sin perder controles. | | Pendiente | Probar en Wi-Fi y datos móviles cuando corresponda. |
| M18 | Vendedor nuevo | Realizar una jornada de prueba completa sin ayuda técnica. | Puede iniciar, vender, cotizar, cobrar, resolver un error, cerrar caja y salir sin que otra persona maneje el equipo. | | Pendiente | Anotar dudas y pasos que requirieron ayuda. |
| M19 | Ambos | Cerrar sesión y volver a la pestaña anterior en un equipo compartido. | Se solicita autenticación y la pestaña anterior deja de mostrar datos de la sesión cerrada. | | Pendiente | |
| M20 | Ambos | Si disponen de un lector de pantalla, abrir un menú, localizar una cotización y recorrer sus campos. | Se anuncian el nombre del grupo, el estado abierto o cerrado, las etiquetas de los campos y los errores de forma comprensible. | | Pendiente | Anotar el lector de pantalla utilizado. |
| M21 | Vendedor nuevo | En un teléfono estrecho, elegir una venta detallada, agregar varios productos, corregir una cantidad y cobrar en efectivo. | Identifica el total, el dinero recibido, el vuelto y el botón Registrar venta. Puede volver a los productos y corregirlos. | | Pendiente | Usar un nombre largo y un importe de siete cifras. |
| M22 | Vendedor nuevo | Con la caja cerrada, encontrar Cotizaciones desde Inicio, crear una para un cliente ocasional y regresar a un listado filtrado desde el detalle. | Encuentra la acción de guardar y las opciones A4 y térmica. Al regresar, reconoce el filtro aplicado. | | Pendiente | Probar con varios productos y al 200 %. |
| M23 | Administrador nuevo | En un teléfono, abrir el menú desde una pantalla de Administración avanzada y localizar la sección activa. Luego abrir Facturas en el computador y regresar de un detalle a la página filtrada. | Reconoce dónde está, usa el menú plegado y puede recorrer la tabla sin mover toda la página. | | Pendiente | Probar también con teclado y colores forzados del sistema operativo. |
| M24 | Administrador nuevo | Crear un almacén o una cuenta de operador de prueba. Dejar un dato obligatorio vacío, explicar el error y corregirlo. | Entiende qué pide cada campo, distingue Guardar de Cancelar y completa el formulario. | | Pendiente | Registrar el campo que generó dudas. |
| M25 | Ambos | Cambiar tema, abrir preferencias y desactivar los atajos con una sola letra. Continuar con Tab, Enter y los atajos de dos teclas. | Distingue foco y estado de cada control, y su preferencia sigue aplicada al volver a entrar en el mismo navegador. | | Pendiente | Probar con teclado, lector de pantalla y control por voz disponible. |

## Aceptación manual del complemento STK-10D1B

Usar cuentas y operaciones de prueba. Para el reinicio, usar dos procesos de Gunicorn en un entorno desechable con una base persistente. Registrar el navegador, la versión, el tipo de dispositivo y los mensajes observados.

| Caso | Recorrido | Resultado esperado | Estado |
| --- | --- | --- | --- |
| S01 | Entrar, pulsar F5, cambiar de módulo y volver desde el historial. | La misma pestaña conserva la sesión y la caja. | Pendiente |
| S02 | Abrir, duplicar y restaurar pestañas, cerrar una secundaria y luego cerrar la última pestaña de STOCKEX. | Una pestaña nueva o recuperada exige autenticación. La otra pestaña autorizada sigue operando. | Pendiente |
| S03 | Cerrar Chromium con restauración de sesión y volver con el mismo perfil. | Aparece el login antes de cualquier dato privado. | Pendiente |
| S04 | Dejar una pestaña inactiva durante la jornada y recuperar la conexión tras un corte. | La inactividad no cierra la cuenta. El retorno sin red permite reintentar la comprobación. | Pendiente |
| S05 | Reciclar un trabajador de Gunicorn y después reiniciar el servicio completo. | El reciclaje conserva la sesión. El reinicio exige volver a entrar y rechaza escrituras antiguas. | Pendiente |
| S06 | Perder la respuesta de una operación confirmada, cerrar las pestañas y entrar con otra cuenta. Entrar luego con la cuenta original y reintentar. | La cuenta ajena no ve el pendiente. La original recupera el comprobante sin duplicar la operación y continúa en la misma caja. | Pendiente |
| S07 | Abrir una ruta privada por URL directa y volver a un documento anterior tras cambiar de cuenta. | Se presenta el login para un documento sin autorización vigente. La cuenta anterior no recupera datos en el historial. | Pendiente |
| S08 | En Transferencias, elegir almacenes incompatibles, agregar un producto dos veces y enviar una cantidad que supera el stock. | Las validaciones indican dónde corregir. La respuesta del servidor mantiene las líneas válidas y los datos del formulario. | Pendiente |
| S09 | En Proveedores, enviar un dato inválido desde una edición y corregirlo. | El mismo diálogo conserva los datos, enfoca el error y guarda la ficha sin duplicarla. | Pendiente |
| S10 | Cortar la conexión al marcar una notificación y luego al marcar todas. | El botón indica el procesamiento. El cambio visual y el contador esperan confirmación. Se puede reintentar. | Pendiente |


## Registro de facilidad de aprendizaje

Inviten a trabajadores con conocimientos tecnológicos medios o bajos. Entreguen el objetivo de la tarea sin anticipar el botón ni el recorrido. Usen una fila por persona y escenario. Si pide ayuda, registren la indicación exacta y si pudo retomar después.

| Fecha y escenario | Comprendió la operación | Identificó el botón | Comprendió la advertencia | Corrigió el error | Ayuda solicitada o recibida | Finalizó | Observación |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pendiente de ejecución con personal del local | | | | | | | |
