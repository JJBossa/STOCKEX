# STK-10E4C · Ajustes visuales de la barra superior

La barra superior de vendedor y administrador alinea los controles de notificaciones, soporte, tema y cuenta en una sola fila. El título de la sección usa el espacio restante. La barra mide 60 px con el tamaño de texto predeterminado.

## Cuenta

Desde 576 px, el botón muestra la inicial, el nombre de usuario y el indicador de apertura. Los nombres que superan el espacio del botón llevan puntos suspensivos. El nombre completo queda disponible en el menú, en el nombre accesible del botón y en su tooltip. En pantallas más estrechas, el botón muestra la inicial y conserva un área táctil de al menos 44 × 44 px.

El menú se alinea con el borde derecho de los controles y mide hasta 24 rem. En pantallas angostas ocupa el ancho disponible con márgenes laterales. Su encabezado muestra la inicial, el nombre completo en varias líneas cuando hace falta y el rol. Los enlaces, Accesibilidad y Cerrar sesión usan filas con iconos alineados y separadores entre secciones. El menú se desplaza internamente cuando la altura disponible es reducida.

## Soporte y teclado

Soporte se abre desde un botón independiente con un signo de interrogación en círculo. Desde 576 px incluye la etiqueta visible **Soporte**. En pantallas más estrechas, el icono conserva el tooltip nativo y el nombre accesible **Soporte**.

Tab permite recorrer los controles con foco visible. Enter abre el menú desde el control enfocado. Escape lo cierra y devuelve el foco al botón. También se puede cerrar con un clic fuera del menú. El tema se controla desde la barra. Accesibilidad mantiene los controles de tamaño de texto y atajos con una sola letra.

## Confirmaciones y validación de operaciones

Los cuadros de confirmación indican qué se guardará y muestran el importe, la ficha o el destinatario cuando corresponde. La apertura de caja y los movimientos de efectivo se revisan antes de generar el intento. El cierre conserva su revisión de contado, esperado y diferencia. El POS registra las ventas habituales con su flujo de siempre. La anulación revisa el número, el importe y la consecuencia antes de enviar. Los fiados y abonos conservan su revisión con el cliente y los importes.

La edición de productos pide confirmación cuando cambian los precios o las existencias. La edición de clientes la pide al cambiar el límite de crédito o el estado, y la edición de usuarios al desactivar una cuenta. También se revisan el cambio de contraseña, los ajustes de inventario, la transferencia entre almacenes y el cierre o resolución de un reporte. En correo, el diálogo muestra el destinatario y confirma que el documento quedará en cola. El historial distingue el registro pendiente del envío confirmado.

Cancelar o pulsar Escape conserva lo ingresado y devuelve el foco al control de origen. Los formularios protegidos piden confirmar el descarte antes de salir mediante enlaces internos o sus atajos. El reporte contextual conserva el borrador al cerrar su ventana y permite continuar al volver a abrirla. La eliminación de datos de prueba conserva la vista previa, el motivo, la declaración y la palabra `ELIMINAR`.

La validación preventiva señala el campo que requiere cambios. Django confirma los resultados y mantiene sus verificaciones de permisos, datos y controles financieros. Si una operación financiera queda incierta, el módulo indica cómo consultar el estado o reintentar con la misma clave y los mismos datos.

## Revalidación de sesión al volver a una pestaña

Una pestaña viva con la misma referencia de sesión conserva su vista, formularios, carrito, importes y posición de desplazamiento durante la comprobación. La interacción queda suspendida y el trabajador de servicio bloquea las escrituras de ese documento. Si la respuesta demora más de 800 ms, aparece un aviso discreto. Una respuesta válida restablece la interacción y el foco.

Una referencia ausente o distinta, o una página recuperada del historial, activa la protección visual hasta verificar la identidad. Una sesión inválida oculta el documento protegido y redirige a inicio de sesión. Si falla la conexión, el contenido permanece protegido y el aviso ofrece **Volver a intentar**.

La referencia visual acompaña la cookie de sesión. Django sigue comprobando la sesión, el arranque del servidor y la autorización del trabajador para el documento. F5 conserva una pestaña autorizada. Una pestaña nueva, duplicada o restaurada por el navegador requiere autenticación. El reinicio real del servidor invalida las sesiones anteriores. La comprobación se activa por eventos de la pestaña, el cambio de cuenta o un reintento.

[Resultados y capturas comparativas](../calidad/STK_10E4C_PROGRESO.md)
