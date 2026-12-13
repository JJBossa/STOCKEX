# STK-10H.1A · Paneles operativos

El alcance aprobado comprende Inicio del vendedor, Fiados y abonos, Cotizaciones e Historial de ventas. Los módulos compartidos muestran sus acciones según los permisos actuales.

## Inicio del vendedor

**Caja abierta** presenta primero **Punto de venta** y deja **Mi caja** a la vista. **Caja cerrada** explica qué operaciones requieren apertura y ofrece **Abrir caja** cuando la cuenta tiene ese permiso. Desde Inicio se puede consultar productos, entrar a Fiados, crear o buscar cotizaciones y revisar las ventas propias según los permisos de la cuenta.

**Mis ventas de hoy** muestra siempre el total vendido vigente y la cantidad de ventas vigentes del día chileno. El total de una sesión de caja se consulta en **Mi caja**. La búsqueda rápida de productos sigue disponible y **Últimas ventas** despliega los registros recientes.

## Fiados y abonos

Usa nombre, RUT, teléfono o ID para buscar. **Con deuda** filtra la lista. En **Más filtros** están el estado del cliente, las deudas vencidas y el orden. Cada ficha se identifica por nombre, saldo y estado textual. **Resumen de saldos y abonos** reúne los indicadores de deuda y los abonos del día.

La ficha muestra el saldo y las cuentas por cobrar. Con una cuenta pendiente, **Registrar abono** abre el diálogo de esa cuenta. Con varias, **Elegir cuenta para abonar** lleva a la lista y cada cuenta elegible tiene su propio enlace. Al volver se recuperan la consulta, la página y los cursores de la ficha cuando corresponden. El historial conserva la trazabilidad de las fichas vinculadas y **Datos del cliente y condiciones de crédito** muestra el contexto complementario.

1. Verifica el nombre, el documento y la sesión de Mi caja.
2. Ingresa un importe en pesos, o usa **Pagar saldo completo**, y elige el medio. Referencia y observaciones son opcionales.
3. Pulsa **Revisar abono**. Compara el saldo vigente, el importe, el medio y el saldo previsto. El foco empieza en **Volver**.
4. Pulsa **Confirmar abono**. La cuenta muestra la confirmación y actualiza los saldos y el historial con la respuesta del servidor.

Si el resultado queda incierto, **Reintentar abono pendiente** recupera la solicitud original. Cuando el abono ya quedó confirmado y falla la consulta posterior, **Reintentar actualización de saldo e historial** repite la lectura. Una caja cerrada o una cuenta que requiere conciliación muestra el motivo en contexto.

## Cotizaciones

En el listado, filtra por cliente y estado. **Más filtros** contiene número y fechas. Desde un listado filtrado, abrir el detalle, crear una cotización y volver o cancelar conserva el contexto. Si un filtro ya tiene menos páginas, el listado muestra la última página disponible. Cuando el alta se abre desde el acceso de Inicio y se elige Cancelar, vuelve a ese panel.

En el alta, elige una ficha de cliente o escribe el nombre, revisa la vigencia y agrega productos. Aceptar la corrección del buscador actualiza la consulta. Selecciona después el producto para agregarlo. Cantidades y subtotales se editan junto a cada producto. Contacto, descuento autorizado y notas se despliegan por separado de los campos obligatorios. El total estimado y **Guardar cotización** comparten una barra que cede espacio durante la edición móvil.

Al guardar o recuperar una cotización, el listado muestra una confirmación y un enlace al detalle si la cuenta puede consultarla. Si falla la validación, corrige los datos en el formulario. **Impresión, descarga y correo** reúne las variantes de documento y muestra la opción de envío o historial que corresponda. La conversión a venta sigue suspendida.

## Historial de ventas

Busca por número, elige un período y pulsa **Filtrar**. **Rango personalizado** muestra las fechas Desde y Hasta. **Filtros avanzados** incluye medio, estado, modalidad y operador según el perfil. La etiqueta **Activos** indica si alguno de esos filtros está aplicado.

El resumen muestra el total vigente y las cantidades de ventas del período. En móvil, cada fila presenta número, fecha, medio, total, estado y **Ver detalle** en el ancho de pantalla. Las ventas anuladas muestran su estado y su importe original. Promedio, monto original anulado y desglose por medio están en una sección secundaria.

El detalle conserva el retorno al listado con su consulta, la información histórica y los comprobantes disponibles. Cuando la venta ya fue anulada, la caja asociada está cerrada o la cuenta carece de permiso, la vista explica la restricción aplicable. Las anulaciones autorizadas conservan la revisión y confirmación.

[Informe de implementación y verificación](../calidad/STK_10H1A_PROGRESO.md)
