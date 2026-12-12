# STK-10I · Lectura de códigos de barras en STOCKEX

## Venta detallada

Abre **Venta detallada** en el POS. Usa **Usar lector** para un lector USB o Bluetooth en modo teclado HID, o para escribir el código exacto. Configura el lector para enviar el sufijo **Enter**. El diálogo recibe el código completo, limpia el campo y conserva el foco. Escanear de nuevo en este modo agrega otra unidad. **Cancelar** devuelve el foco al control que abrió el diálogo.

Usa **Escanear con cámara** desde HTTPS o localhost. Permite el acceso a la cámara y centra el código dejando margen a ambos lados. La cámara se detiene al detectar un código. Pulsa **Escanear con cámara** para agregar otra unidad. **Cambiar cámara** y **Linterna** aparecen cuando el navegador informa disponibilidad. Si hay brillo sobre las barras, inclina un poco el envase o apaga la linterna. Si la etiqueta ocupa pocos píxeles, acércala sin cortar los márgenes.

Ante **Producto no encontrado**, revisa el código mostrado y elige buscar manualmente, escanear de nuevo o cancelar. Puedes abrir la confirmación de venta con **Registrar venta** después de incorporar los productos.

En **Productos**, los mismos controles muestran la coincidencia exacta con nombre, precio y enlace a la ficha autorizada.

## Asignar códigos

En **Agregar producto** o **Editar producto**, usa el lector, la cámara o el campo SKU. Si el código ya pertenece a otro producto, el formulario lo informa. Cuando existe un SKU anterior, el diálogo muestra ambos valores y pide confirmar el reemplazo. Revisa el producto y guarda explícitamente.

La importación Excel usa SKU como clave. Conserva el SKU vigente mientras las hojas de importación lo utilicen. Para una sustitución individual acordada, actualiza la fila correspondiente de la hoja antes de la próxima importación. Los cambios masivos y la asociación de varios códigos a un producto requieren definir otra estrategia de almacenamiento.

## Funcionamiento

- El buscador indexa los SKU activos del catálogo autorizado y conserva los códigos como texto. En caso de ausencia puede revalidar con ETag, con un intervalo mínimo de tres segundos entre intentos motivados por lecturas. Las coincidencias parciales pertenecen al buscador manual.
- Las comparaciones exactas de SKU ignoran mayúsculas y espacios en los extremos, y conservan ceros, caracteres internos y acentos. Un índice adicional reconoce equivalencias válidas entre UPC-A, UPC-E y EAN-13 con cero inicial. Si una representación corresponde a más de un producto, el diálogo pide resolver la ambigüedad. Una EAN-8 identificada por cámara usa su coincidencia literal. Un código de barras alfanumérico leído como Code 128 o Code 39 también se compara literalmente. Para un SKU interno numérico de 13 dígitos ajeno a EAN-13, el buscador manual admite el SKU histórico.
- El decodificador prioriza EAN-13 y admite EAN-8, UPC-A, UPC-E, Code 128 y Code 39. El modo de lectura comercial omite QR. Los formatos EAN/UPC leídos por cámara se verifican localmente. Una entrada HID o manual de 13 dígitos en el diálogo se valida como EAN-13.
- El diálogo nativo aísla el teclado del resto del POS mientras la lectura está activa. Durante la confirmación financiera, una secuencia de texto seguida de Enter se descarta dentro del diálogo. El dispositivo HID actúa como teclado cuando el diálogo de lectura está cerrado.
- El video se solicita sin micrófono y se procesa localmente. Se alterna la imagen completa con un recorte centrado para conservar detalle en el encuadre. Al detectar un código, se detienen las pistas antes de consultar el catálogo. Al cerrar, cambiar de página, ocultar la pestaña o entrar en un bloqueo de sesión, las pistas se liberan. Si un permiso termina después de cerrar el diálogo, las pistas recibidas se liberan inmediatamente.
- El POS usa el evento de selección que maneja su carrito y reutiliza el precio base. El mismo flujo aplica límites de cantidad, precio y líneas, y la confirmación financiera existente mantiene el registro, las validaciones del servidor y la recuperación de operaciones.

## Dependencia de cámara

`zxing-wasm` 3.1.9 incorpora el motor ZXing-C++ en WebAssembly. Es la versión estable publicada el 11 de diciembre de 2026, según el registro npm consultado el 12 de diciembre de 2026. El navegador carga sus recursos estáticos locales al abrir la cámara. El paquete tiene licencia MIT y el motor usa Apache-2.0. Los archivos de licencia se distribuyen junto al código. La biblioteca trabaja con WebAssembly y Canvas. [Repositorio del paquete](https://github.com/Sec-ant/zxing-wasm) · [Informe de pruebas EAN-13](../calidad/STK_10I_PRUEBAS_EAN13.md)

Para reproducir los recursos de esta revisión, descarga el paquete npm fijado, copia `dist/es/share.js`, `dist/es/reader/index.js`, `dist/reader/zxing_reader.wasm` al subdirectorio equivalente de `static/vendor/zxing-wasm` y conserva las licencias MIT y Apache. El motor incluido por el paquete se identifica con el commit `16f1d281f280700abb73ea14b16f6af197a98a09`. Tras actualizar, ejecuta las pruebas de decodificación e integración del informe. [Licencia del motor en ese commit](https://github.com/zxing-cpp/zxing-cpp/blob/16f1d281f280700abb73ea14b16f6af197a98a09/LICENSE)

## Dispositivos físicos

En un entorno de pruebas, registra el dispositivo, versión de navegador, cámara seleccionada, iluminación y tiempo de lectura. Prueba los tres envases con el código horizontal y vertical, con reflejo, a distintas distancias y con el teléfono orientado de ambas formas. Repite con Chrome en Android, Safari en iPhone y una cámara de computador. Comprueba permiso denegado, cambio de cámara, linterna cuando exista y el indicador físico de cámara al cerrar el diálogo. Con los lectores USB y Bluetooth, verifica modo HID, sufijo Enter y sucesivas lecturas intencionales. Confirma tres líneas, incrementos de una unidad y ausencia de ventas hasta confirmar explícitamente.
