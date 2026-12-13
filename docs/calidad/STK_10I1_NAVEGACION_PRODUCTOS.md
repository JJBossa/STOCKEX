# STK-10I.1 — Navegación de Productos y búsqueda tolerante a errores

Base de navegación verificada en `origin/main` · `8c36272b3dcc7f85ac79630215214aabb40b48e1` (PR #41). El complemento parte del commit publicado `f0eaf6218a38069fc8b7bd2a6dff0eaf8f28e7be`. Rama de entrega · `fix/stk-10i1-navegacion-productos`.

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

La prueba acepta `STK10I_BROWSER` para elegir motor, `STK10I_CHANNEL=msedge` para Edge y `CHROMIUM_PATH` para indicar el ejecutable de Chromium o Edge. En Cloud, `POS_CDN_LOCAL` sirvió los archivos de Bootstrap 5.3.9 y Bootstrap Icons 1.11.0 desde copias que coinciden con las huellas de integridad de las plantillas.

## Capturas del recorrido móvil

| Listado antes de editar | Código capturado en la edición | Listado después de guardar |
| --- | --- | --- |
| ![Página 2 con dos pendientes y filtros activos](stk_10i1_capturas/01-listado-antes.png) | ![EAN-13 capturado en la edición de Continuidad 31](stk_10i1_capturas/02-codigo-capturado-movil.png) | ![Página 2 con mensaje de éxito, filtros activos y un pendiente](stk_10i1_capturas/03-listado-despues.png) |

## Complemento de búsqueda

Productos, Venta detallada y Cotizaciones reutilizan el índice local del buscador compartido. El buscador normaliza acentos y mayúsculas. En los nombres también compara variantes con espacios o separadores distintos. Ordena primero los SKU y códigos exactos, luego los nombres exactos, los prefijos y las coincidencias parciales. La búsqueda aproximada se ejecuta cuando esa búsqueda convencional queda vacía.

Se usa distancia Damerau-Levenshtein restringida (*Optimal String Alignment*) sobre fragmentos contiguos de nombres. Una sustitución, inserción, omisión o transposición adyacente cuesta una edición. Se admite una edición de 4 a 6 letras y dos de 7 a 40. Las consultas con dígitos o fuera de esos umbrales siguen la búsqueda convencional. La longitud del fragmento se comprueba antes de calcular la distancia, y se reutilizan tres filas de cálculo y el resultado de cada comparación repetida durante la consulta. Entre los productos a la menor distancia tienen prioridad los fragmentos más cercanos al comienzo del nombre. Se muestra una sugerencia representativa y hasta seis productos similares.

Por ejemplo, `coda` ofrece «¿Quizás quisiste decir coca?», `cocacla` y `coka cla` ofrecen «coca-cola», `pisoc` ofrece «pisco» y `GALLTEAS DE LIMÓN` ofrece «galletas de limón». `cóca cola`, `coca/cola` y el prefijo `coca-col` tienen coincidencias convencionales. Una consulta sin alternativa suficientemente cercana muestra únicamente el mensaje de búsqueda vacía.

En Productos, elegir la sugerencia conserva categoría y filtro de códigos. Elegir un producto y usar **Volver a productos** conserva la consulta y la página resultantes. En Venta detallada y Cotizaciones, aceptar la sugerencia solo rellena la búsqueda. El usuario puede elegir un producto con un clic o marcarlo con las flechas y presionar Enter. Los SKU y códigos introducidos manualmente siguen la búsqueda literal y las lecturas HID y de cámara usan el mismo resolvedor comercial.

| Sugerencia en Productos con filtros | Sugerencia en Venta detallada |
| --- | --- |
| ![Consulta coda, acción para buscar coca y productos similares](stk_10i1_capturas/04-sugerencia-productos.png) | ![Consulta coda y sugerencia de coca tras presionar Enter](stk_10i1_capturas/05-sugerencia-venta-detallada.png) |

## Verificación del complemento

- Playwright contra Django real verificó la sugerencia para administrador y vendedor, la consulta corregida y la recuperación de la página 2 al volver al listado. También verificó la selección deliberada en Venta detallada y Cotizaciones. Enter sobre `coda` dejó el carrito vacío y aceptar «coca» tampoco añadió una línea. Un código comercial con un dígito añadido quedó sin sugerencia. El código exacto seleccionó el producto asociado. El recorrido pasó con perfil iPhone 13 en Chromium 156.0.8078.79 y Microsoft Edge 159.0.4402.55.
- Pasaron las regresiones del POS y del lector de códigos con símbolos sintéticos. Las 132 pruebas dirigidas de Django pasaron con PostgreSQL 17.12 temporal, incluidas las cuatro que se habían omitido con SQLite. También pasaron Django check, la verificación de migraciones, lint, la sintaxis JavaScript y `git diff --check`.
- [buscador-productos.mjs](../../tests/browser/buscador-productos.mjs) verifica relevancia, transposiciones, dos ediciones, separadores, acentos, consultas sin alternativas razonables y el límite de similares. Mide 100 consultas por tamaño, después de calentar el índice. La medición visual registra 25 actualizaciones mixtas hasta el siguiente cuadro. Ambas usan catálogos sintéticos y registran cero peticiones HTTP adicionales al escribir.

| Productos | Búsqueda convencional p50 / p95 | Búsqueda aproximada p50 / p95 | Actualización visual mixta p95 |
| --- | ---: | ---: | ---: |
| 531 | 0,10 / 0,20 ms | 0,20 / 0,60 ms | 16,70 ms |
| 5.000 | 0,60 / 0,90 ms | 1,40 / 3,30 ms | 16,80 ms |

## Validación pendiente

Las descargas de Firefox y WebKit de Playwright fueron rechazadas con HTTP 403 por la política de red del entorno. Queda pendiente repetir el recorrido y el gesto nativo de retroceso en Safari en el iPhone físico que el propietario usó para validar la cámara en STK-10I.

Dos recorridos históricos se detuvieron antes de la búsqueda y reprodujeron el mismo fallo en el commit base del complemento. `pulido-stk10d1b.mjs` espera un control de atajos ausente y `usabilidad-notificaciones.mjs` espera el formulario de inicio de sesión en una pestaña del mismo contexto ya autenticado. La cobertura de búsqueda de Productos, Cotizaciones y Venta detallada se ejecutó en el recorrido integrado de STK-10I.1.
