# STK-10I · Separación del SKU y del código comercial

La separación parte de `e66e54181d1488412d30038dbe926b8bd179f450`, en la rama `feat/stk-10i-lectura-codigos-barras`. La migración `0038_producto_codigo_barras` agrega el campo comercial opcional e indexado. Los datos existentes conservan los SKU y empiezan con código `NULL`. Excel identifica las filas por SKU y las reimportaciones conservan los códigos registrados desde Productos. [Guía funcional y validación física](../funcionalidades/STK_10I_LECTURA_CODIGOS_BARRAS.md)

## Asociación vigente

El lector HID, la cámara y la consulta exacta usan una petición autenticada y privada por código completo. El servidor resuelve contra el campo comercial de productos activos. La consulta por nombre, SKU y código sigue disponible mediante el índice local de búsqueda manual. La gestión administrativa muestra el total, los registrados y los pendientes, e incluye un filtro para cada estado. Los formularios conservan el SKU al capturar o reemplazar un código, y rechazan duplicados literales y equivalencias UPC/EAN de otro producto.

Cada línea escaneada conserva el código comercial que devolvió el servidor. Antes del primer envío financiero, el POS verifica todas las líneas escaneadas en una sola petición. Un cambio marca las líneas afectadas y conserva el carrito para revisión. El registro verifica los códigos otra vez con las filas de producto bloqueadas dentro de la transacción. La recuperación de una venta registrada se resuelve por la clave y el cuerpo originales antes de volver a consultar el catálogo.

## Pruebas y medición

| Verificación | Resultado |
| --- | --- |
| Migración | Se migraron registros de la revisión 0037 con SKU nulos, mixtos y numéricos. Todas las columnas anteriores conservaron su valor y los códigos quedaron nulos |
| Excel y asignación | Se verificaron reimportación sin duplicar, SKU con ceros iniciales, asignación y retiro de código, duplicados, equivalencias UPC/EAN y edición desactualizada entre administradores |
| Navegador | Chromium 156 y Edge 159 pasaron el recorrido STK-10I con tres JPEG de 1152 × 1536, cámara simulada, HID, consulta y permisos, filtros, desconexión y confirmación de venta tras corregir una asociación |
| Concurrencia e idempotencia | PostgreSQL bloqueó la lectura de la venta hasta confirmar un cambio concurrente de código y rechazó el primer registro desactualizado. Una venta ya guardada se recuperó con la misma clave después de cambiar el código |
| Regresiones del buscador | Pasaron las matrices de Chromium con 531 y 5.000 registros |
| Regresiones anteriores del POS | Pasaron 14 recorridos automatizados. El caso de sesión vencida volvió a reproducir el fallo al intentar pulsar Registrar venta, documentado también en la base de STK-10I. La aserción visual del resumen de caja se reprodujo anteriormente en ambas revisiones |
| SQLite | 623 aprobadas y 22 omitidas |
| PostgreSQL 15.20 | 644 aprobadas y 1 omitida. Pytest informó dos conexiones de prueba abiertas durante la eliminación de la base desechable |
| Apps Script simulado | 13 pruebas aprobadas |
| Comprobaciones del proyecto | Django check, migraciones, Flake8, Black, sintaxis JavaScript y validación del diff |
| Firefox y WebKit | Las descargas de Playwright devolvieron 403 del proxy. La verificación con cámara o lector físico sigue pendiente |

La prueba HTTP midió una consulta a productos por resolución UPC/EAN. Las medianas de SQLite fueron 1,21 ms para 532 registros y 1,30 ms para 5.001. Las de PostgreSQL fueron 6,10 ms y 2,25 ms, respectivamente. Son cinco solicitudes por muestra e incluyen el tiempo de autorización local. Se observó una petición por lectura HID completa y la misma carga de catálogo que antes de escanear. Los recursos de ZXing-WASM 3.1.9 se cargan al solicitar la cámara. [Informe de los JPEG y las variantes ópticas](STK_10I_PRUEBAS_EAN13.md)

## Capturas de Chromium

1. [Venta detallada en escritorio](stk_10i_capturas/01-pos-escritorio.png)
2. [Lector HID preparado](stk_10i_capturas/02-lector-preparado.png)
3. [Código inexistente](stk_10i_capturas/03-codigo-inexistente.png)
4. [Producto encontrado y carrito](stk_10i_capturas/04-producto-encontrado.png)
5. [Cámara simulada, móvil y tema oscuro](stk_10i_capturas/05-camara-movil-tema-oscuro.png)
6. [Campos independientes y captura administrativa](stk_10i_capturas/06-asignacion-administrativa.png)
7. [Registro progresivo y filtros](stk_10i_capturas/07-registro-progresivo.png)
8. [Revisión de una asociación desactualizada](stk_10i_capturas/08-revision-asociacion.png)
