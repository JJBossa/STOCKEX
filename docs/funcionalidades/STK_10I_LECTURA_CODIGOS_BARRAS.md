# STK-10I · Lectura de códigos de barras en STOCKEX

## Venta detallada

Abre **Venta detallada** en el POS. Usa **Usar lector** para un lector USB o Bluetooth en modo teclado HID, o para escribir el código exacto. Configura el lector para enviar el sufijo **Enter**. El diálogo recibe el código completo, limpia el campo y conserva el foco. Escanear de nuevo en este modo agrega otra unidad. **Cancelar** devuelve el foco al control que abrió el diálogo.

Usa **Escanear con cámara** desde HTTPS o localhost. Permite el acceso a la cámara y centra el código dejando margen a ambos lados. La cámara se detiene al detectar un código. Pulsa **Escanear con cámara** para agregar otra unidad. **Cambiar cámara** y **Linterna** aparecen cuando el navegador informa disponibilidad. Si hay brillo sobre las barras, inclina un poco el envase o apaga la linterna. Si la etiqueta ocupa pocos píxeles, acércala sin cortar los márgenes.

Ante **Producto no encontrado**, revisa el código mostrado y elige buscar manualmente, escanear de nuevo o cancelar. Puedes abrir la confirmación de venta con **Registrar venta** después de incorporar los productos.

En **Productos**, los mismos controles muestran la coincidencia exacta con nombre, precio y enlace a la ficha autorizada. El buscador manual también encuentra productos por nombre, SKU interno o código de barras comercial, aunque estén pendientes de registrar.

## Asignar códigos

En **Agregar producto** o **Editar producto**, usa el lector, la cámara o escribe en **Código de barras (opcional)**. La captura solo rellena ese campo. Si el código o una representación equivalente ya pertenece a otro producto, el formulario bloquea la asignación. Para reemplazar un código existente, confirma el valor anterior y el nuevo y luego guarda el producto. Si otra persona cambió el código mientras el formulario estaba abierto, vuelve a cargar el producto antes de intentar otro reemplazo.

La gestión de **Productos** muestra el total de registros, los que tienen código y los pendientes. Usa **Todos**, **Con código de barras** o **Sin código de barras** para registrar las etiquetas progresivamente. La gestión incluye productos inactivos, identificados en la tabla. La consulta de vendedores muestra solo productos activos.

## Migración y Excel

La migración `0038_producto_codigo_barras` agrega `Producto.codigo_barras`, un texto opcional de hasta 50 caracteres. La ausencia se representa mediante `NULL`. Cada valor informado tiene unicidad e índice. Los productos existentes conservan sus SKU, identificadores y datos previos y comienzan con el campo nuevo en `NULL`.

Excel conserva el SKU como clave y mantiene sus columnas. Al reimportar, la operación actualiza los productos reconocidos por SKU y conserva sus códigos comerciales asignados. Los productos nuevos importados quedan pendientes de código. Un cambio de código comercial se guarda en **Productos** y la hoja sigue usando el mismo SKU.

## Funcionamiento

- El índice local mantiene rápida la búsqueda manual por nombre, SKU o código comercial. Para el lector y la cámara, una petición privada por código completo verifica la asociación vigente entre productos activos. Si falla, muestra el error y conserva el carrito. La resolución usa el índice único de la base de datos y evita descargar el catálogo completo.
- Los códigos se guardan en mayúsculas con los espacios exteriores quitados. Se conservan los ceros iniciales y los caracteres internos. El servidor comprueba equivalencias válidas entre UPC-A, UPC-E y EAN-13 con cero inicial. EAN-8, Code 128 y Code 39 identificados por cámara se consultan de forma literal. Si hay varias coincidencias, el diálogo informa de la ambigüedad. El SKU histórico se consulta desde el buscador manual.
- El decodificador prioriza EAN-13 y admite EAN-8, UPC-A, UPC-E, Code 128 y Code 39. El modo de lectura comercial omite QR. Los formatos EAN/UPC leídos por cámara se verifican localmente. Una entrada HID o manual de 13 dígitos en el diálogo se valida como EAN-13.
- El diálogo nativo aísla el teclado del resto del POS mientras la lectura está activa. Durante la confirmación financiera, una secuencia de texto seguida de Enter se descarta dentro del diálogo. El dispositivo HID actúa como teclado cuando el diálogo de lectura está cerrado.
- El video se solicita sin micrófono y se procesa localmente. Se alterna la imagen completa con un recorte centrado para conservar detalle en el encuadre. Al detectar un código, se detienen las pistas antes de consultar el catálogo. Al cerrar, cambiar de página, ocultar la pestaña o entrar en un bloqueo de sesión, las pistas se liberan. Si un permiso termina después de cerrar el diálogo, las pistas recibidas se liberan inmediatamente.
- El POS usa el evento de selección que maneja su carrito y reutiliza el precio base. Guarda en cada línea escaneada el código comercial exacto que devolvió el servidor. Tras confirmar la venta, verifica esas líneas antes del primer envío financiero. Si una asociación cambió, conserva el carrito y marca las líneas que hay que quitar y volver a agregar.
- El registro compara de nuevo el código observado dentro de la transacción que bloquea las filas de producto. La validación se ejecuta al crear una venta. La recuperación de una operación enviada usa su cuerpo y clave originales y, si ya se registró, devuelve el resultado histórico. La operación sigue aplicando las reglas existentes de caja, cantidad y precio.

## Dependencia de cámara

`zxing-wasm` 3.1.9 incorpora el motor ZXing-C++ en WebAssembly. Es la versión estable publicada el 11 de diciembre de 2026, según el registro npm consultado el 12 de diciembre de 2026. El navegador carga sus recursos estáticos locales al abrir la cámara. El paquete tiene licencia MIT y el motor usa Apache-2.0. Los archivos de licencia se distribuyen junto al código. La biblioteca trabaja con WebAssembly y Canvas. [Repositorio del paquete](https://github.com/Sec-ant/zxing-wasm) · [Informe de pruebas EAN-13](../calidad/STK_10I_PRUEBAS_EAN13.md)

Para reproducir los recursos de esta revisión, descarga el paquete npm fijado, copia `dist/es/share.js`, `dist/es/reader/index.js`, `dist/reader/zxing_reader.wasm` al subdirectorio equivalente de `static/vendor/zxing-wasm` y conserva las licencias MIT y Apache. El motor incluido por el paquete se identifica con el commit `16f1d281f280700abb73ea14b16f6af197a98a09`. Tras actualizar, ejecuta las pruebas de decodificación e integración del informe. [Licencia del motor en ese commit](https://github.com/zxing-cpp/zxing-cpp/blob/16f1d281f280700abb73ea14b16f6af197a98a09/LICENSE)

## Dispositivos físicos

En un entorno de pruebas, registra el dispositivo, versión de navegador, cámara seleccionada, iluminación y tiempo de lectura. Prueba los tres envases con el código horizontal y vertical, con reflejo, a distintas distancias y con el teléfono orientado de ambas formas. Repite con Chrome en Android, Safari en iPhone y una cámara de computador. Comprueba permiso denegado, cambio de cámara, linterna cuando exista y el indicador físico de cámara al cerrar el diálogo. Con los lectores USB y Bluetooth, verifica modo HID, sufijo Enter y sucesivas lecturas intencionales. Confirma tres líneas, incrementos de una unidad y ausencia de ventas hasta confirmar explícitamente.
