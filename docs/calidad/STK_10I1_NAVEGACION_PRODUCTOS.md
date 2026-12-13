# STK-10I.1 — Continuidad de navegación y edición de productos

Base verificada de `origin/main` · `8c36272b3dcc7f85ac79630215214aabb40b48e1` (PR #41). Rama de entrega · `fix/stk-10i1-navegacion-productos`.

## Reproducción en la base

Se revisaron las rutas, vistas y plantillas de Productos, el catálogo y la paginación JavaScript, la revalidación de sesión, la confirmación de cambios sin guardar y las pruebas existentes. La preparación siguió la guía del entorno Cloud porque la skill de inicio de STOCKEX no estaba disponible.

- En Chromium contra Django, Productos → búsqueda → consulta resumida → **Atrás** volvió a `/productos/` con la búsqueda vacía. La consulta y la ficha administrativa enlazaban a Productos sin incluir el estado del catálogo. Este guardaba la búsqueda y los filtros solo en los controles y reiniciaba la página al cargar.
- Inicio → apertura directa de una consulta → **Atrás** volvió a `/`, la página anterior de ese recorrido. Estos dos resultados se observaron en Chromium.
- Productos → consulta → edición → **Cancelar** volvió a `/`. Un alta exitosa también terminó en `/`. Las vistas de alta y edición redirigían a `inicio` en el POST válido, y ambos botones Cancelar apuntaban a esa misma ruta.

## Corrección

- Un POST válido de alta o edición redirige a Productos. El GET muestra «Producto agregado correctamente» o «Producto actualizado correctamente». Si falla la validación, la respuesta conserva los campos y muestra los errores en el formulario.
- **Volver a productos** está disponible en el alta, la edición, la consulta resumida y la ficha administrativa. **Cancelar** en la edición lleva a la ficha de origen cuando se llegó desde una ficha válida del mismo producto. Las entradas directas vuelven al catálogo. Los enlaces conservan la confirmación cuando hay cambios sin guardar.
- El listado valida `q`, `categoria`, `codigo`, `pagina` y `fila`, además de `vista=lista` y `page` para el catálogo sin JavaScript. El destino se construye con rutas de Django. El origen de una edición admite únicamente `consulta` o `ficha`. La selección viaja por URL sin persistencia compartida entre cuentas. Al volver por un enlace, el listado puede recuperar aproximadamente la fila de origen. Tras guardar, el primer contenido visible incluye el mensaje de éxito.
- El catálogo se solicita al volver después del guardado, y después de revalidar la sesión cuando el navegador restaura el documento desde su caché de navegación (BFCache). La página se ajusta al último resultado válido si el conjunto disminuye. El contador usa el catálogo administrativo completo, incluidos los inactivos, y los filtros se aplican a las filas visibles.
- El módulo actualiza la URL de la entrada actual con `replaceState`. Los enlaces y formularios usan navegación normal, de modo que Atrás y Adelante siguen el orden de páginas visitadas.

## Auditoría complementaria

| Flujo | Hallazgo |
| --- | --- |
| Eliminar producto | La confirmación exitosa, el intento bloqueado por ventas asociadas y el botón Cancelar apuntan a Inicio. `views.py` y `eliminar_producto.html`. |
| Subir factura | Después de guardar el borrador, la vista abre la edición o el detalle según el permiso. Si la cuenta tiene permiso de alta pero carece de ambos permisos de destino, cae en Inicio. `views_facturas.py`. |
| Clientes, usuarios, órdenes de compra, devoluciones y reportes programados | Varias plantillas conservan un acceso secundario «Volver al Inicio». Sus controles Cancelar revisados apuntan al detalle o a su listado correspondiente. Los desvíos a Inicio encontrados en las vistas de ajustes, devoluciones y reportes programados corresponden a ramas de autorización. |

La eliminación de productos y los demás flujos se registran como hallazgos para otra etapa. El alcance de esta corrección comprende alta, edición, consulta, ficha y listado de Productos.

## Verificación

La prueba [navegacion-productos-stk10i1.mjs](../../tests/browser/navegacion-productos-stk10i1.mjs) arranca Django real con una base SQLite temporal y datos sintéticos. La regresión [codigos-stk10i.mjs](../../tests/browser/codigos-stk10i.mjs) usa el lector de la aplicación y símbolos sintéticos.

- Chromium 156.0.8078.79, Playwright 1.62.1 y perfil iPhone 13 de 390 × 664 píxeles CSS. Se verificaron alta, edición, cancelación desde ambas fichas, protección de cambios, errores con datos conservados, recarga, acceso directo, destinos manipulados y permisos de administrador y vendedor.
- Una lectura EAN-13 por cámara simulada y una por teclado con Enter, equivalente a la entrada HID, registraron códigos consecutivos. Tras la primera, el filtro conservó la página 2 y el contador pasó de 1 a 2 productos con código. Tras la segunda, la página 2 quedó vacía, el listado mostró la página 1 y el contador subió a 3. El primer producto era activo y el segundo inactivo. Se verificaron sus SKU y códigos comerciales en la base de datos.
- Se comprobaron Atrás y Adelante nativos, el catálogo sin JavaScript y la actualización del contador al volver después de un cambio en la base. El navegador recargó el documento al retroceder. La rama de restauración desde BFCache se ejercitó con un evento `pageshow` simulado y peticiones reales de sesión y catálogo.
- Pasaron las regresiones de códigos y de navegación general en Chromium de escritorio y con perfil Android. Django registró 128 pruebas dirigidas aprobadas y 4 omitidas por requerir conexiones concurrentes de PostgreSQL. `manage.py check`, `makemigrations --check --dry-run`, Flake8, Black, la sintaxis de JavaScript y `git diff --check` pasaron.

```sh
PYTHON=/ruta/al/python-del-proyecto \
PLAYWRIGHT_MODULE=/ruta/a/node_modules/playwright \
STK10I_NODE_MODULES=/ruta/a/node_modules \
STOCKEX_CAPTURAS=docs/calidad/stk_10i1_capturas \
node tests/browser/navegacion-productos-stk10i1.mjs
```

La prueba acepta `STK10I_BROWSER` para elegir motor, `STK10I_CHANNEL=msedge` para Edge y `CHROMIUM_PATH` para un Chromium instalado. En Cloud, `POS_CDN_LOCAL` sirvió los archivos de Bootstrap 5.3.9 y Bootstrap Icons 1.11.0 desde copias que coinciden con las huellas de integridad de las plantillas.

## Capturas del recorrido móvil

| Listado antes de editar | Código capturado en la edición | Listado después de guardar |
| --- | --- | --- |
| ![Página 2 con dos pendientes y filtros activos](stk_10i1_capturas/01-listado-antes.png) | ![EAN-13 capturado en la edición de Continuidad 31](stk_10i1_capturas/02-codigo-capturado-movil.png) | ![Página 2 con mensaje de éxito, filtros activos y un pendiente](stk_10i1_capturas/03-listado-despues.png) |

## Validación pendiente

Edge no estaba instalado. Las descargas de Firefox y WebKit de Playwright fueron rechazadas con HTTP 403 por la política de red del entorno. La emulación de iPhone se ejecutó con Chromium. Queda pendiente repetir el recorrido y el gesto nativo de retroceso en Safari en el iPhone físico que el propietario usó para validar la cámara en STK-10I.
