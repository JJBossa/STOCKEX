# STK-10H.2 · Fiados y abonos

## Consultar clientes

Abre **Fiados** y selecciona **Con deuda**, **Saldados** o **Todos**. **Con deuda** es la vista inicial e incluye las cuentas que requieren conciliación, aunque su saldo registrado parezca cero. **Saldados** reúne clientes con al menos un fiado pagado y sin cuentas pendientes ni inconsistentes. **Todos** incluye también clientes sin historial. El administrador puede seleccionar **Archivados**.

El total pendiente y el número de clientes con deuda abarcan toda la cartera. Busca por nombre, RUT, teléfono o ID. **Más filtros** permite elegir clientes activos o inactivos, vencimiento y orden por saldo. **Más indicadores** conserva las cifras de cuentas pendientes, deuda vencida y abonos del día chileno.

Una ficha consolidada muestra la deuda y el historial de sus fichas vinculadas. Cada fila indica el saldo, el número de cuentas y si hay deuda vencida, pagos parciales o cuentas por conciliar. Los importes que requieren conciliación se presentan como **Por conciliar**. Las cuentas coherentes del mismo cliente se pueden seguir abonando.

## Registrar un abono

1. Pulsa **Registrar abono** en la fila del cliente. Si hay una cuenta disponible, aparece seleccionada. Si hay varias, elige por documento y saldo. **Ver más cuentas** muestra el siguiente bloque cuando corresponde.
2. Ingresa un importe entero en pesos o pulsa **Pagar saldo completo**. Selecciona el medio y, si corresponde, completa la referencia y las observaciones. El diálogo muestra el saldo vigente de la cuenta y el saldo previsto.
3. Pulsa **Confirmar abono**. El servidor valida la cuenta, el importe y la sesión vigente de tu caja. El abono se registra en la cuenta seleccionada.
4. El panel actualiza el saldo consolidado, los indicadores y la página. Si se pagó la última deuda y la cuenta está conciliada, el cliente pasa a **Saldados**. Si se registra un nuevo fiado, vuelve a **Con deuda**.

**Reintentar abono pendiente** recupera una solicitud incierta con la misma clave y los mismos datos. Puedes hacerlo desde la misma pestaña o consultar la cuenta asociada antes de decidir. Si el abono se confirmó y falló la lectura del panel, **Reintentar actualización del listado** vuelve a consultar el servidor. La búsqueda, el estado y los filtros se conservan. Cuando la página ya no existe, el panel muestra la última disponible.

**Ver historial** abre las cuentas pendientes, los fiados pagados y el historial de abonos. Al consultar un abono puedes ver fecha de registro, responsable, caja, referencia y observaciones disponibles. Los datos del cliente y las condiciones de crédito quedan bajo demanda. El detalle de una cuenta conserva el enlace a la venta autorizada y ofrece su comprobante cuando está disponible.

## Gestionar clientes como administrador

En **Ver historial → Gestión del cliente**, usa **Archivar en Fiados** para retirar una ficha sin deuda pendiente ni inconsistencias de los listados habituales. La ficha comercial sigue operativa y conserva sus ventas, cuentas y abonos. En **Archivados**, abre el historial y confirma **Restaurar en Fiados** para devolver al cliente a los listados. Un nuevo fiado restaura automáticamente una ficha archivada.

**Eliminar cliente** está disponible para administradores con ese permiso. La pantalla de confirmación explica si hay historial financiero o dependencias. Si corresponde, ofrece el archivado. El servidor vuelve a verificar las relaciones y registra las operaciones administrativas confirmadas con su responsable en el registro de auditoría de Django.

[Implementación, pruebas y capturas](../calidad/STK_10H2_PROGRESO.md)
