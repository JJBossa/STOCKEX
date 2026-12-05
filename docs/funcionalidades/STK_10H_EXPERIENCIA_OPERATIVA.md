# STK-10H — Experiencia operativa

## Notificaciones

Abrir la campana o entrar al centro permite revisar la lista. Para abrir un aviso individual, selecciona su título en la campana o **Ver** en el centro. Si el aviso carece de un destino válido, **Ver** abre su mensaje. El sistema marca la lectura cuando el destino autorizado o el mensaje se ha mostrado. Las acciones **Marcar como leída** y **Marcar todas como leídas** siguen disponibles en el centro.

Cuando hay un borrador en el punto de venta, la consulta se abre encima del POS. **Volver a la operación** conserva el carrito. Si se interrumpe la consulta antes de mostrar su contenido, la notificación permanece sin leer. Si se muestra el contenido pero falla el marcado, **Reintentar lectura** vuelve a enviar la solicitud.

Django identifica la apertura únicamente en una respuesta HTML autorizada y exitosa. La lectura se confirma por el POST individual existente, con protección CSRF y comprobación de propiedad y permisos. El contador usa el total del servidor y desaparece al llegar a cero. Las otras pestañas reciben un aviso de cambio y solicitan sus propios datos.

## Mi caja

El encabezado muestra el estado de caja, la hora de apertura y las acciones permitidas. **Total vendido** reúne las ventas vigentes por todos los medios de pago. **Efectivo esperado en caja** indica el dinero físico que debería haber, incluidos el efectivo inicial, las ventas en efectivo, los abonos en efectivo, los ingresos y los retiros.

El desglose muestra Efectivo, Tarjeta, Transferencia y Fiado. Los métodos históricos aparecen cuando tienen ventas. En **Detalles de la caja** están el cálculo de efectivo, ingresos y retiros, abonos recibidos, ventas anuladas, ventas y cobros, información de apertura y movimientos.

- **Abrir caja** solicita el efectivo inicial y permite agregar observaciones. Tras confirmar, aparece **¡Caja abierta exitosamente!** y el panel habilita las acciones y el acceso al POS según los permisos.
- **Ingresar dinero** y **Retirar dinero** solicitan el importe y el motivo. El diálogo explica cómo cambia el efectivo físico. El panel actualiza el saldo esperado después de la confirmación.
- **Cerrar caja** solicita el efectivo contado, incluido cero, y muestra si falta o sobra dinero. Toda diferencia exige una observación. **Revisar cierre** abre la confirmación definitiva. Si cambian las cifras durante la revisión, el panel conserva el conteo y sus observaciones para la misma sesión y solicita revisar el nuevo resumen.

## Resultado del cierre

**¡Caja cerrada exitosamente!** presenta el efectivo contado, la diferencia y la clasificación confirmada. **Aceptar** vuelve a Mi caja. **Ver comprobante** abre el cierre del historial cuando se dispone de ese permiso. Quien acaba de cerrar su caja puede consultar la confirmación autorizada de ese cierre desde el mismo panel.

Mi caja consume el resultado del cierre y consulta automáticamente el estado vigente. Si durante ese intervalo se abre otra sesión, se muestra su propio resumen y la confirmación conserva los datos de la sesión cerrada. Si falla la consulta, la confirmación sigue visible y **Reintentar consulta** repite solamente la lectura. Si se pierde la respuesta de una operación financiera, la sección **Operaciones pendientes** permite recuperar el intento original.

El POS y Mi caja consultan sus propios datos cuando reciben una invalidación y al recuperar visibilidad después de verificar la sesión. Los envíos financieros conservan las validaciones, huellas, claves de idempotencia, recuperación cifrada, auditoría e instantáneas existentes.

## Evidencia y verificación

- [Progreso, pruebas y capturas](../calidad/STK_10H_PROGRESO.md)
- [Auditoría por panel](../calidad/STK_10H_AUDITORIA_USABILIDAD.md)
