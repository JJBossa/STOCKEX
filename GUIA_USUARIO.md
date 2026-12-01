# Guía de Usuario - STOCKEX

## Índice
1. [Inicio de Sesión](#inicio-de-sesión)
2. [Dashboard](#dashboard)
3. [Gestión de Productos](#gestión-de-productos)
4. [Punto de Venta (POS)](#punto-de-venta-pos)
5. [Caja](#caja)
6. [Ventas](#ventas)
7. [Clientes](#clientes)
8. [Fiados y abonos](#fiados-y-abonos)
9. [Cotizaciones](#cotizaciones)
10. [Almacenes](#almacenes)
11. [Compras](#compras)
12. [Reportes](#reportes)
13. [Búsqueda Global](#búsqueda-global)
14. [Notificaciones](#notificaciones)
15. [Soporte y cuenta](#soporte-y-cuenta)

---

## Inicio de Sesión

1. Accede a la URL del sistema (por defecto: `http://localhost:8000`)
2. Ingresa tu nombre de usuario y contraseña
3. Haz clic en "Iniciar Sesión"

**Nota:** Si eres administrador, verás un panel adicional con más opciones.

---

## Dashboard

El dashboard muestra:
- **Estadísticas generales**: Total de productos, ventas del día, stock bajo
- **Gráficos interactivos**: Ventas por período, productos más vendidos
- **Accesos rápidos**: Enlaces a las funciones más usadas

### Accesos Rápidos
- **Punto de Venta**: Acceso directo al sistema de ventas
- **Agregar Producto**: Crear nuevos productos rápidamente
- **Reportes**: Ver análisis y estadísticas

---

## Gestión de Productos

### Ver Productos
- En la página principal verás todos los productos activos
- Usa la barra de búsqueda para filtrar por nombre, SKU o descripción
- Los filtros avanzados permiten buscar por categoría, precio, stock

### Agregar Producto
1. Haz clic en "Agregar Producto" (solo administradores)
2. Completa el formulario:
   - Nombre del producto (obligatorio)
   - SKU (se genera automáticamente si no se proporciona)
   - Categoría
   - Precio de venta
   - Precio de compra (opcional)
   - Stock inicial
   - Stock mínimo
   - Descripción
   - Imagen (opcional)
3. Haz clic en "Guardar"

### Editar Producto
1. Busca el producto que deseas editar
2. Haz clic en el producto para ver sus detalles
3. Haz clic en "Editar"
4. Modifica los campos necesarios
5. Guarda los cambios

### Actualizar Stock Rápido
1. En la lista de productos, haz clic en el botón de actualizar stock
2. Ingresa la nueva cantidad
3. Selecciona el tipo de movimiento (entrada/salida)
4. Confirma

---

## Punto de Venta (POS)

Comprueba el estado de caja antes de registrar. Si está cerrada, solicita la apertura al responsable o usa **Ir a apertura** si tienes permiso. Pulsa **Consultar estado de caja** para verificar la apertura sin perder lo que ingresaste. Las ventas pendientes se pueden recuperar aunque la caja esté cerrada.

### Registrar una venta rápida

1. Abre el punto de venta e ingresa el monto entero en CLP.
2. Elige efectivo, tarjeta o transferencia. Para efectivo, indica el monto recibido si necesitas calcular el vuelto.
3. Pulsa **Registrar venta**. La última venta confirmada queda visible mientras preparas la siguiente.

### Registrar una venta detallada

1. Elige **Venta detallada** y busca por nombre, SKU o categoría. Enfoca el buscador antes de usar un lector de códigos.
2. Selecciona un resultado con el mouse o las flechas y **Enter**. Repite la selección para sumar una unidad, o edita la cantidad en la línea.
3. Elige el medio de pago y registra la operación. Si cambiaron los precios, revisa el nuevo total y acéptalo antes de registrar.

Usa **Ctrl+Enter** para registrar cuando el foco esté en el formulario, fuera del buscador. Si la respuesta queda pendiente, reintenta desde la misma pestaña y cuenta. Consulta el [flujo de recuperación](docs/funcionalidades/STK_04B_INTERFAZ_PUNTO_VENTA.md).

---

## Caja

1. En **Menú → Caja**, escribe el efectivo inicial en pesos enteros, incluso si es $0, y pulsa **Abrir caja**. Al ver la sesión abierta, puedes ir al punto de venta.
2. Durante la jornada, registra cada **Ingreso** o **Retiro** con su importe y motivo. Pulsa **Actualizar** para consultar las últimas ventas y **Ver movimientos** para revisar los registros. El total vendido incluye todos los medios de pago. El efectivo esperado es el saldo teórico de la caja.
3. Al terminar, anota el efectivo contado en **Conciliación y cierre**. Si hay faltante o sobrante, explica la diferencia. Pulsa **Revisar cierre** y luego **Confirmar cierre**. Si las cifras cambian entre ambos pasos, revisa el nuevo resumen y confirma nuevamente.
4. Desde **Historial de cierres** puedes filtrar por fecha y clasificación, abrir el detalle y consultar los movimientos. El cierre es permanente. Desde ese momento quedan bloqueados los movimientos y las anulaciones de esa sesión.

Si una operación queda sin confirmar, usa **Reintentar** en la misma pestaña y cuenta. Puedes recargar la página. Si perdiste la pestaña o cambiaste de dispositivo, revisa los registros antes de volver a ingresar la operación.


### Correo de cierre

Cuando el envío esté habilitado, se programa un correo al confirmar el cierre. En **Caja → Historial de cierres**, quienes tienen permiso pueden consultar **Correo de cierre** y ver el estado por destinatario:

- **Envío deshabilitado** indica que está pausada la programación de nuevos correos. **Sin envío programado** se muestra para cierres previos a la activación.
- **Pendiente** o **En procesamiento** indican que el envío está en cola o que el procesador ya lo tomó.
- **Enviado** muestra la fecha de confirmación.
- **Fallido · reintento programado** muestra desde cuándo puede volver a intentarse. Si aparece **Fallido**, el Administrador puede programar un intento adicional tras resolver la causa.
- **Requiere revisión** indica que el correo pudo haberse enviado. Verifica la referencia con el destinatario. Con evidencia del envío, el Administrador puede usar **Registrar confirmación**. Esa acción registra la confirmación en STOCKEX.

El correo puede tardar un ciclo del procesador o más. Puedes volver a abrir el detalle para actualizar el estado y seguir usando Caja mientras el correo se procesa.

---

## Ventas

### Ver Historial de Ventas
1. Accede a "Ventas" desde el menú
2. Usa los filtros para buscar ventas específicas:
   - Número de venta
   - Método de pago
   - Rango de fechas
3. Haz clic en una venta para ver sus detalles

### Detalle de Venta
- Información completa de la venta
- Lista de productos vendidos
- Opción de imprimir ticket

### Imprimir Ticket
1. En el detalle de venta, haz clic en "Imprimir"
2. Selecciona el formato:
   - **Térmica**: Para impresoras de 58mm
   - **A4**: Formato estándar

---

## Clientes

### Listar Clientes
1. Accede a "Clientes" desde el menú
2. Verás la lista de todos los clientes activos
3. Usa la búsqueda para filtrar

### Crear Cliente
1. Haz clic en "Crear Cliente"
2. Completa el formulario:
   - Nombre (obligatorio)
   - RUT (opcional)
   - Email
   - Teléfono
   - Dirección
3. Guarda

### Ver Detalle de Cliente
- Información completa del cliente
- Historial de ventas
- Cuentas por cobrar
- Opción de crear cuenta por cobrar directamente

---

## Fiados y abonos

1. **Registrar un fiado.** Con caja abierta, prepara la venta rápida o detallada y selecciona **Fiado**. Busca al cliente por nombre o RUT y confirma el total. Puedes agregar vencimiento y observaciones. Si tienes permiso, **Crear cliente** permite darlo de alta sin perder la venta que estás preparando. Solo el nombre es obligatorio.
2. **Consultar una deuda.** Abre **Menú → Fiados**. Filtra por nombre, RUT, estado o vencimiento. El detalle del cliente muestra su saldo, cuentas e historial de abonos.
3. **Cobrar.** Desde la cuenta, escribe el importe o usa **Pagar saldo completo** para rellenarlo. Escoge efectivo, tarjeta o transferencia. Pulsa **Revisar abono** y confirma después de comprobar el saldo proyectado.
4. **Recuperar.** Si el resultado queda pendiente, pulsa **Reintentar** desde la misma pestaña y cuenta. Si el abono ya aparece confirmado y el saldo quedó desactualizado, usa **Actualizar saldo e historial**.

El fiado suma al total vendido y queda como deuda del cliente. Los abonos se registran en la sesión que recibe el pago. Solo los abonos en efectivo aumentan el efectivo esperado de Caja.

---

## Cotizaciones

### Crear Cotización
1. Accede a "Cotizaciones" → "Crear Cotización"
2. Selecciona un cliente (opcional)
3. Agrega productos al carrito
4. Aplica descuentos si es necesario
5. Establece fecha de vencimiento
6. Guarda la cotización

### Convertir Cotización en Venta
1. Abre el detalle de la cotización
2. Haz clic en "Convertir en Venta"
3. Se creará una venta con los productos de la cotización

### Imprimir Cotización
1. En el detalle de cotización, haz clic en "Imprimir"
2. Se generará un PDF con la cotización

---

## Almacenes

### Listar Almacenes
1. Accede a "Almacenes" desde el menú
2. Verás todos los almacenes del sistema

### Crear Almacén
1. Haz clic en "Crear Almacén"
2. Completa:
   - Nombre
   - Código
   - Dirección
   - Teléfono
   - Responsable
3. Guarda

### Transferencias entre Almacenes
1. Accede a "Almacenes" → "Crear Transferencia"
2. Selecciona almacén origen y destino
3. Agrega productos a transferir
4. Confirma la transferencia
5. Cuando los productos lleguen, completa la transferencia

---

## Compras

### Crear Orden de Compra
1. Accede a "Compras" → "Crear Orden"
2. Selecciona el proveedor
3. Agrega productos a comprar
4. Establece fecha esperada de recepción
5. Guarda la orden

### Recibir Mercancía
1. Abre el detalle de la orden de compra
2. Haz clic en "Recibir Mercancía"
3. Selecciona el almacén de destino
4. Confirma las cantidades recibidas
5. El stock se actualizará automáticamente

---

## Reportes

### Reportes Avanzados
1. Accede a "Reportes" desde el menú
2. Selecciona el período:
   - Últimos 7 días
   - Últimos 30 días
   - Últimos 90 días
   - Último año
   - Rango personalizado
3. Visualiza:
   - Ventas en el tiempo
   - Ventas por método de pago
   - Productos más vendidos
   - Top clientes
   - Estado de cuentas por cobrar
   - Stock por almacén

### Exportar Datos
1. Accede a "Exportación Avanzada"
2. Selecciona:
   - Tipo de datos (productos, ventas, clientes, etc.)
   - Formato (Excel, PDF, CSV)
   - Rango de fechas (opcional)
3. Haz clic en "Generar Exportación"

---

## Búsqueda Global

### Búsqueda Rápida
- Presiona **Ctrl+K** desde cualquier página
- Escribe lo que buscas
- El sistema buscará en:
  - Productos
  - Clientes
  - Ventas
  - Cotizaciones

### Historial de Búsquedas
- Accede a "Historial de Búsquedas" para ver tus búsquedas recientes

---

## Notificaciones

Pulsa la campana en la barra superior para ver hasta cinco avisos recientes y su estado de lectura. El número indica cuántos están sin leer. Si aparece `?`, abre el panel y usa **Reintentar** para comprobar la cantidad.

Elige **Ver todas las notificaciones** para abrir el centro. Puedes usar **Marcar Leída** en un aviso o **Marcar todas como leídas** desde el encabezado.

---

## Soporte y cuenta

Abre **Soporte** en la barra superior para reportar un problema, ver **Mis reportes** o consultar **Ayuda de STOCKEX**. Los administradores autorizados tienen acceso a **Mesa de ayuda**.

En Punto de venta, Caja, Fiados, Productos y Cotizaciones, **Reportar un problema** abre un diálogo en la misma pantalla. Los enlaces de consulta abren otra pestaña para conservar la operación en curso.

El tema claro u oscuro se elige en la barra superior. En **Cuenta → Accesibilidad** puedes ajustar el tamaño del texto y activar o desactivar los atajos con una sola letra. La interfaz de STOCKEX usa español.

---

## Consejos y Trucos

1. **Búsqueda Rápida**: Usa `Ctrl+K` para buscar en todo el sistema
2. **Atajos de teclado**. En el POS, usa Ctrl+Enter para registrar y las flechas y Enter para seleccionar productos.
3. **Favoritos**: Marca productos frecuentes como favoritos para acceso rápido
4. **Exportación**: Exporta datos regularmente para respaldos
5. **Notificaciones**: Revisa regularmente las notificaciones para estar al día

---

## Soporte

Si tienes problemas o preguntas:
1. Revisa esta guía
2. Consulta la documentación técnica
3. Revisa los logs del sistema (solo administradores)

