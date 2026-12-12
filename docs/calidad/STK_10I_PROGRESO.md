# STK-10I · Implementación y verificación

Base de trabajo `907b86596a522a33be73502451db2ee0e52cfc26`. La skill específica de inicio de STOCKEX no estaba disponible en el entorno. Se usaron las convenciones y la línea base de lint del repositorio.

STK-10I incorpora selección exacta mediante cámara, lector HID e ingreso manual en Venta detallada, consulta por código en Productos y captura de SKU en los formularios administrativos autorizados. El escáner reutiliza `Producto.sku`, el catálogo autorizado y el evento de selección del carrito. EAN-13 tiene prioridad. La base de datos y el contrato financiero conservan su esquema. El uso de SKU como clave de importación se revisó en el código y se documentó en la guía. [Guía funcional](../funcionalidades/STK_10I_LECTURA_CODIGOS_BARRAS.md)

| Verificación | Resultado |
| --- | --- |
| JPEG originales | Tres códigos decodificados exactamente. El informe registra tiempos, rotaciones, recortes, tamaños, contraste y reflejos |
| Chromium 156 con Playwright | Pasaron consulta de vendedor, selección exacta, repetición intencional, cámara simulada con JPEG, conteo de solicitudes, permiso denegado, cámara ausente, cancelación tardía, cambio de pestaña, invalidación de sesión simulada, restricción de edición para vendedor, asignación de SKU, reemplazo confirmado y bloqueo de duplicados |
| POS en navegador | Pasaron 14 recorridos. El caso de sesión vencida falla por tiempo de espera al intentar pulsar Registrar venta, tanto en el cambio como en la base `907b865` |
| Resumen de caja en navegador | La comprobación visual de que caben los medios de pago falla tanto en el cambio como en la base `907b865` |
| Buscador existente | Pasó en Chromium con 531 y 5.000 productos |
| SQLite | 613 aprobadas, 21 omitidas |
| PostgreSQL 15.20 | 633 aprobadas, 1 omitida. Pytest advirtió de dos conexiones abiertas durante la eliminación de la base desechable |
| Apps Script simulado | 13 aprobadas |
| Django, migraciones, Flake8, Black y JavaScript | Comprobaciones aprobadas según la configuración del repositorio |
| Firefox y WebKit mediante Playwright | Pendientes. El proxy respondió 403 para las descargas de navegador y se denegó la descarga de capas de la imagen alternativa de Playwright. Edge y los dispositivos físicos quedan pendientes |

El índice construyó 531 entradas en 0,35 ms y 5.000 en 5,84 ms. El p95 de resolución exacta fue de 0,001 ms en la medición local de ambas muestras. Los aciertos HID se resolvieron sin solicitudes adicionales al catálogo. Los dos módulos de ZXing suman 63.282 bytes y el binario WebAssembly pesa 958.792 bytes, sin compresión. La carga se inicia desde el botón de cámara. La liberación de pistas se verificó en Chromium con video simulado. [Informe de fotografías y tiempos](STK_10I_PRUEBAS_EAN13.md)

## Capturas de Chromium

1. [Venta detallada en escritorio](stk_10i_capturas/01-pos-escritorio.png)
2. [Lector HID preparado](stk_10i_capturas/02-lector-preparado.png)
3. [Código inexistente](stk_10i_capturas/03-codigo-inexistente.png)
4. [Producto encontrado y carrito](stk_10i_capturas/04-producto-encontrado.png)
5. [Cámara simulada, móvil, tema oscuro y texto al 125 %](stk_10i_capturas/05-camara-movil-tema-oscuro.png)
6. [Captura de SKU en el formulario administrativo](stk_10i_capturas/06-asignacion-administrativa.png)
