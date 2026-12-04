# STK-10G.1 — Edición numérica del POS

Base `d51ab9305c8b1e90b0189130da1f47b2f3e8e9cc`. Rama `fix/stk-10g1-validacion-numerica-pos`.

Monto de la venta y Efectivo recibido aceptan enteros CLP sin puntos o con puntos de miles, como `5000` y `5.000`. Conservan el teclado numérico de móvil y el formato al salir del campo. Las cantidades del carrito aceptan únicamente dígitos. Los máximos son $999.999.999.999 para montos y 1.000.000 por producto. Durante la edición se puede borrar el contenido. Un monto de venta válido sigue siendo positivo y el efectivo recibido vacío indica pago exacto.

`beforeinput` comprueba el texto propuesto antes de insertarlo. El pegado valida el fragmento y el valor completo antes de que el navegador aplique el límite de longitud. Si una inserción inválida no se puede cancelar, `input` restaura el valor, el cursor y la selección. La composición se comprueba al terminar. Se conserva la edición nativa y se corrige el salto de línea interno que WebKit puede emitir al borrar después de deshacer un corte. Una agrupación incompleta puede quedar temporalmente al escribir o borrar un punto. La revisión exige un entero válido y la salida del campo da formato únicamente a los montos completos. Los rechazos muestran un aviso breve en el POS.

La revisión vuelve a validar los importes y la cantidad de cada línea antes de abrir el diálogo. La confirmación, el cálculo de vuelto, los fiados, el resumen de caja y la recuperación con la misma clave se verifican en el recorrido existente. El buscador conserva texto y SKU alfanuméricos. El cambio requiere cero migraciones.

## Archivos

- `static/js/punto-venta.js` aplica las restricciones y reutiliza `montoCL()` y `enteroPositivo()` en la validación.
- `templates/inventario/punto_venta.html` actualiza la versión del recurso JavaScript.
- `tests/browser/resumen-caja-pos.mjs` prueba teclado y portapapeles en Django real, conserva las regresiones del POS y guarda capturas sintéticas.

## Verificación

- `tests/browser/resumen-caja-pos.mjs` pasó en Chromium 156, Firefox 159 y WebKit 27.2. Usa teclado y portapapeles nativos y cubre rechazos, selección, corte, deshacer, límites, búsqueda por SKU, confirmación, cancelación, registro y actualización del resumen. El recorrido completo se ejecuta como administrador en escritorio y como vendedor en móvil emulado, con comprobaciones adicionales para los perfiles cruzados.
- `tests/browser/punto-venta.mjs` superó sus 17 escenarios en Chromium.
- `tests/test_punto_venta.py`, `tests/test_registro_ventas.py` y `tests/test_resumen_caja_pos.py` sumaron 74 pruebas aprobadas en PostgreSQL 15. Con SQLite se aprobaron 65 y se omitieron 9 casos que requieren concurrencia y bloqueos de PostgreSQL.
- Sintaxis de JavaScript, `manage.py check`, `scripts/check_lint.py` y `git diff --check` aprobados.

La composición IME y el respaldo sin `beforeinput` se probaron con eventos simulados. Firefox usa tamaño de pantalla y capacidad táctil emulados. La comprobación del teclado numérico se basa en el atributo `inputmode` de los campos y la emulación, ya que no se usó un teléfono físico.

## Capturas

Capturas de Chromium con datos de prueba.

| Estado | Escritorio | Móvil emulado |
| --- | --- | --- |
| Pegado rechazado con valor y selección conservados | [Ver captura](stk_10g1_capturas/escritorio-pegado-rechazado.webp) | [Ver captura](stk_10g1_capturas/movil-pegado-rechazado.webp) |
| Confirmación con efectivo y vuelto | [Ver captura](stk_10g1_capturas/escritorio-monto-y-vuelto.webp) | [Ver captura](stk_10g1_capturas/movil-monto-y-vuelto.webp) |
| Cantidad entera y búsqueda por SKU | [Ver captura](stk_10g1_capturas/escritorio-cantidad-y-sku.webp) | [Ver captura](stk_10g1_capturas/movil-cantidad-y-sku.webp) |
| Venta registrada y resumen actualizado | [Ver captura](stk_10g1_capturas/venta-y-resumen.webp) | |
