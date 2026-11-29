# STK-09B1B · Autonomía operativa del vendedor

## Permisos efectivos

| Operación | Vendedor antes | Vendedor con STK-09B1B |
| --- | --- | --- |
| Productos y categorías | `view_producto`, `view_categoria` | Se conservan |
| Punto de venta y Mis ventas | `registrar_venta`, `view_venta` | Se conservan. Mis ventas muestra las ventas propias |
| Caja actual | Sin delegación predeterminada | `consultar_caja`, `abrir_caja`, `cerrar_caja`, `registrar_movimiento_caja` |
| Fiados y abonos | Sin delegación predeterminada | `registrar_venta_fiada`, `consultar_cuentas_por_cobrar`, `registrar_abono` |
| Alta operativa de cliente | Sin delegación predeterminada | `crear_cliente_pos`, junto con los permisos de venta y fiado |

Los codenames pertenecen a `inventario`. Caja actual y cuentas por cobrar son operaciones compartidas. Los permisos predeterminados excluyen historial general de cierres, correo de cierre, anulación de ventas, cambios de precios, importación, administración de clientes y usuarios, reportes, proveedores y operaciones heredadas suspendidas. El Administrador conserva su alta y edición de clientes y recibe el permiso de alta operativa.

### Instalación y reversión

`0026_autonomia_vendedor` crea o encuentra los tipos de contenido y permisos antes de `post_migrate` y agrega las delegaciones a los grupos. `build.sh` la ejecuta con el `migrate` existente. Tanto la migración como `crear_grupos_permisos` conservan las concesiones personalizadas y admiten ejecuciones repetidas. Los registros operativos y las cuentas de usuario permanecen intactos.

La reversión de `0026` conserva las concesiones, porque la migración no puede distinguir las preexistentes de las que agrega. Volver al código previo retira el endpoint nuevo. Si también se requiere deshacer una delegación, se debe revisar y retirar individualmente la asignación correspondiente tras comprobar los permisos anteriores.

## Jornada del vendedor

Desde Inicio o Punto de venta, **Abrir caja** dirige al formulario existente de efectivo inicial. Con caja abierta, **Gestionar caja** lleva al resumen, ingresos, retiros y conciliación. Para cerrar, se registra el efectivo contado, se justifica la diferencia cuando corresponde y se confirma el resumen vigente. El vendedor ve la instantánea del cierre confirmado en Caja. Abrir y cerrar sesión de usuario son acciones independientes de Caja.

En venta rápida o detallada, **Fiado** busca clientes activos por nombre o RUT y muestra saldo pendiente, saldo proyectado y crédito disponible. **Fiado rápido** toma el nombre o apodo escrito y ofrece coincidencias. Con un nombre identificable se puede registrar la ficha mínima. **Agregar datos opcionales** permite ingresar RUT, teléfono, correo, dirección y observaciones del cliente. El vencimiento y las observaciones del fiado se registran en el POS y también son opcionales.

El servidor confía en los permisos efectivos, exige CSRF e identidad de la cuenta y valida los campos del alta. El alta usa los valores del modelo para tipo, vigencia y límite. **Un cliente nuevo con límite cero tiene crédito ilimitado según la política vigente.** Los límites existentes solo pueden cambiarse por la vía administrativa. La deuda se crea al confirmar la venta en el núcleo financiero, con caja abierta, cliente activo y control de saldo, incluidas las deudas vencidas. El fiado recién registrado aporta cero al efectivo. En **Fiados** se pueden abonar importes parciales o el saldo completo en efectivo, tarjeta o transferencia. Cada abono se asocia a la caja receptora y queda registrado con usuario y fecha.

### Coincidencias y límites

La búsqueda comparte el debounce de 250 ms entre el POS y el formulario. Si el POS ya obtuvo el resultado para el nombre, el formulario lo reutiliza. Con RUT completo válido, la misma consulta considera tanto el formato canónico como formatos históricos. El alta comprueba el dígito verificador y rechaza un RUT existente. Los nombres coincidentes requieren revisión explícita. Una ficha con límite configurado o inactiva exige RUT válidos y distintos en las fichas para tramitar un homónimo desde el POS. Los nombres se comparan sin distinguir mayúsculas y acentos habituales. Sin un identificador único verificado no se puede garantizar la identidad de dos personas ni detectar todos los apodos, variantes y errores de escritura.

## Recuperación de un alta

Antes de enviar el alta, el POS guarda la clave, el cuerpo exacto, la cuenta autenticada y el borrador en `sessionStorage` de esa pestaña. Ante una respuesta incierta, **Recuperar alta pendiente** permite reenviar manualmente la misma solicitud. La misma cuenta y clave recuperan la ficha creada y un cuerpo diferente produce un conflicto. No se reenvían operaciones automáticamente.

Tras una respuesta definitiva se elimina el cuerpo. El borrador conserva el identificador y nombre del cliente confirmado hasta registrar la venta, sin copiar sus datos de contacto. La venta utiliza su propio intento idempotente. Si se rechaza, la ficha permanece disponible para el nuevo intento. La recuperación del borrador depende de que la pestaña conserve su almacenamiento de sesión.

Las operaciones de caja, venta y abono usan los servicios existentes. El alta nueva consulta primero por clave, revisa coincidencias y guarda la ficha dentro de la transacción existente de Caja. Un reintento confirmado consulta solo la clave, sin volver a ejecutar las búsquedas de duplicados. La edición habitual de una venta sin alta no agrega solicitudes ni consultas de Caja.

## Verificación y pendientes

`tests/test_autonomia_vendedor.py` verifica la jornada, el aislamiento de Mis ventas, las delegaciones revocadas, la validación del alta y la migración. `tests/browser/caja.mjs` usa Django real y datos sintéticos para cubrir recarga, cambio de cuenta, reintentos reales y el recorrido operativo en ambos temas a 390 y 1366 px. El script admite `STOCKEX_CAPTURAS` para guardar evidencias de Inicio, POS, Abonos y Caja.

La suite completa obtuvo 363 aprobadas y 6 omitidas en cada modalidad de SQLite y 368 aprobadas y 1 omitida en PostgreSQL 15. Una instalación vacía con dos ejecuciones de `migrate` obtuvo los 12 permisos del vendedor. Se comprobaron también las dependencias, el esquema, la recolección de estáticos, Flake8, Black y los ocho casos simulados de Google Apps Script.

STK-09C queda para la optimización transversal. Los cambios de política de crédito, incluido cualquier tope para altas operativas, requieren aprobación del propietario. El alcance de STK-10 queda pendiente de definición.
