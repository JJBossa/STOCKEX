# STK-10D1B · Pulido visual integral

La revisión parte de `88ae0999e651d77d31755d9f9c5838756eb563ca` en `origin/main`, con STK-10D1A incorporada. Se usaron cuentas y datos sintéticos generados para Django local. Se conservaron la paleta, los permisos, el cálculo financiero y los estados de suspensión de STK-10D. [Identidad visual](../diseno/STK_09A_IDENTIDAD_VISUAL.md) · [Aceptación integral](STK_10D_ACEPTACION_INTEGRAL.md) · [Componentes y validaciones](STK_10D1A_COMPONENTES_VALIDACIONES.md)

## Pantallas y recorridos

| Rol | Recorrido revisado |
| --- | --- |
| Entrada | Login con contraseña incorrecta, recuperación del foco, visibilidad de contraseña, dos temas y envío nativo. |
| Vendedor | Inicio, Caja, POS rápido y detallado, efectivo, tarjeta, transferencia, Fiados, alta rápida, abonos, comprobantes, Mis ventas, productos, cotizaciones con caja cerrada, PDF A4 y térmico, y cierre de caja. |
| Administrador | Inicio y Estadísticas, supervisión de cajas, detalle e historial, historial de ventas, productos y categorías, importación Excel, clientes y comparación de fichas, alta y edición de usuarios, cotizaciones y exportación. |
| Administrador | Almacenes y transferencias, movimientos, ajustes, facturas y proveedores, consulta de compras y devoluciones, definiciones de reportes, auditoría, copias de seguridad, mantenimiento, notificaciones y preferencias. |
| Permisos parciales | Navegación y acceso directo con cuentas limitadas. Se comprobó el acceso a Mis ventas y los rechazos de POS y Clientes para el perfil de consulta. |

Las jornadas automatizadas combinaron navegación, formularios, estados vacíos, registros pendientes, permisos parciales, reintentos y persistencia. En Caja y POS, Chromium recuperó respuestas perdidas y ejercitó sesión vencida, procesamiento demorado y dobles envíos sobre operaciones sintéticas. Estas pruebas observan el funcionamiento de la interfaz. La comprensión de sus instrucciones se evalúa con las personas y los equipos del local.

## Hallazgos y cambios

| Prioridad | Hallazgo | Cambio |
| --- | --- | --- |
| Alta · Almacenes | El bloque de tres acciones ampliaba el documento 17 px a 320 px. El filtro solo mostraba la opción seleccionada. | Las acciones se distribuyen según el ancho disponible, el filtro tiene una etiqueta persistente y el menú conserva el acceso a Inicio. |
| Alta · POS | A 950 × 510, «Transferencia» se partía y el botón de registro quedaba debajo de la vista. Escape limpiaba importes en campos de texto. | El total precede a los medios de pago, los métodos siguen el ancho del panel y el resumen puede permanecer a la vista en escritorio al recorrer una venta larga. Escape conserva los importes y el buscador utiliza la consulta escrita mientras se carga su módulo. Se mantienen los controles de Caja, los medios de pago, el buscador y Ctrl+Enter. |
| Alta · Teclado y formularios | Axe-core señaló controles de Almacenes, Ajustes y Proveedores sin etiquetas asociadas. Varios listados anchos quedaban fuera del orden de tabulación. | Se asocian etiquetas, se nombran las acciones de solo icono y las tablas desplazables quedan como regiones para el teclado. Una preferencia permite desactivar los atajos de una sola letra en el navegador. |
| Media · Producto | En la ficha a 320 px el bloque de 400 px para una imagen ausente empujaba el título y los datos fuera de la vista. | El título y el regreso al catálogo preceden a la imagen. Un marcador de 76 px identifica la ausencia de imagen y también se activa ante errores de carga en la ficha y en Favoritos. |
| Media · Cotizaciones | Buscar y comprobar productos exigía pasar por bloques separados. El resumen continuaba al final de toda la página en escritorio. | La búsqueda comparte sección con las líneas. Cada línea identifica cantidad, precio unitario y subtotal. El estimado y Guardar ocupan una columna contigua cuando hay espacio. El listado conserva los filtros al regresar de un detalle. |
| Media · Facturas | La paginación combinaba flechas, saltos y números. Regresar de una factura perdía los filtros. | Se muestra la página actual, Anterior, Siguiente y el salto directo. Se conservan estado, proveedor y página al volver del detalle. Los importes usan CLP y alineación por columna. |
| Alta · Reflujo | Con registros poblados, los detalles de devoluciones y reportes programados desbordaban el documento a 320 px. Los almacenes inactivos bajaban el contraste de todo su contenido. | Las fichas ajustan los textos largos a su columna y los almacenes inactivos mantienen su etiqueta con el contraste habitual. |
| Media · Administración | Los conteos de Ajustes, Movimientos, Devoluciones y Auditoría ocupaban tarjetas altas. Había títulos de página usados como subtítulos y retornos repetidos. | Se muestran conteos en una línea adaptable, encabezados de página consistentes, formularios acotados y estados vacíos breves. El menú móvil revela la sección activa en paneles cortos. |

## Verificación de accesibilidad y casos límite

Se empleó Chromium 156.0.8078.79 con los recursos fijados por el proyecto. La matriz incluyó 320, 390, 768, 950, 1366 y 1920 px con alturas variadas, tema claro, oscuro, alto contraste y movimiento reducido. Se recorrieron menús, foco, filtros, controles táctiles emulados y tablas desplazables. Se contrastaron los montos grandes y nombres largos, las categorías numerosas, la ausencia de fotografías y las listas vacías y pobladas.

Con la matriz principal se hicieron 498 cargas de páginas autorizadas y se comprobaron 16 respuestas de acceso denegado esperadas. Se repitieron por separado 66 visitas a detalles poblados, incluidas las devoluciones, los reportes y la cotización de 24 líneas. Las seis resoluciones se verificaron también con una venta de 24 líneas. El menú activo y el retorno de foco se probaron a 320 px con preferencias de texto al 150 %. El zoom al 200 % se comprobó mediante emulación de reflujo en Chromium.

La [regresión específica](../../tests/browser/pulido-stk10d1b.mjs) levanta Django y SQLite desechable. Cubre el desbordamiento de Almacenes, desactivación de atajos, la navegación de Facturas con filtros, el desplazamiento horizontal por teclado, el marcador ante un error de imagen y la búsqueda sin solicitudes por pulsación.

Axe-core 4.14.1 ejecutó 104 análisis en la matriz principal y señaló problemas de contraste y nombres accesibles en cinco combinaciones. Los recorridos afectados se repitieron en 27 análisis de tema claro, oscuro y alto contraste, sin infracciones detectadas en esa repetición. Axe-core dejó casos para inspección manual, principalmente de contraste. Las comprobaciones con lector de pantalla, dispositivos físicos y operadores se registran como pendientes en la [lista de aceptación manual](STK_10D_CHECKLIST_ACEPTACION_MANUAL.md).

## Evidencias comparables

Capturas sin recorte de la ventana de Chromium con Django real. Se usó la misma resolución, el mismo rol y un registro sintético equivalente en cada par. Las coordenadas se miden desde el borde superior de la ventana.

| Pantalla | Cambio visible | Capturas |
| --- | --- | --- |
| POS, 950 × 510 | El total pasa de y=445 a y=204. El botón Registrar venta pasa de y=514–559 a y=461–506. | [Antes](stk_10d1b_capturas/pos-antes.webp) · [Después](stk_10d1b_capturas/pos-despues.webp) |
| Almacenes, 320 × 420 | El documento pasa de 337 a 320 px de ancho. Se leen el filtro Estado y las acciones. | [Antes](stk_10d1b_capturas/almacenes-antes.webp) · [Después](stk_10d1b_capturas/almacenes-despues.webp) |
| Producto, 320 × 420 | El marcador pasa de 400 a 76 px. El título pasa de y=485 a y=106 y el precio queda visible. | [Antes](stk_10d1b_capturas/producto-antes.webp) · [Después](stk_10d1b_capturas/producto-despues.webp) |
| Nueva cotización, 1366 × 850 | Después de agregar un producto, Guardar cotización pasa de y=1104 a y=584. | [Antes](stk_10d1b_capturas/cotizacion-antes.webp) · [Después](stk_10d1b_capturas/cotizacion-despues.webp) |
| Ajustes, 320 × 420 | Los conteos usan una fila adaptable. El filtro se alcanza con menos desplazamiento. | [Antes](stk_10d1b_capturas/ajustes-antes.webp) · [Después](stk_10d1b_capturas/ajustes-despues.webp) |

## Pruebas

| Entorno | Resultado |
| --- | --- |
| SQLite en memoria y en archivo | 525 aprobadas y 15 omitidas en cada modalidad. |
| PostgreSQL 15.20 | 539 aprobadas y 1 omitida. |
| Regresión focalizada final de Django | 41 aprobadas en navegación, validaciones, jornada administrativa, experiencia de vendedor y Fiados. |
| Django y SQLite desechable en Chromium | Aceptación STK-10D, componentes STK-10D1A, Caja y Fiados, POS, cotizaciones, sesiones, anulación, historial, estadísticas, experiencia de vendedor, identidad, usabilidad, importación y mantenimiento. |
| Google Apps Script simulado | 8 aprobadas. |
| Comprobaciones estáticas | `pip check`, `manage.py check`, `makemigrations --check --dry-run`, dos ejecuciones de `migrate`, `collectstatic`, Flake8 y Black con la línea base vigente, sintaxis JavaScript y `git diff --check`. |

Las omisiones de pytest corresponden a casos específicos del motor de base de datos. La regresión de identidad se actualizó para ejercer los grupos administrativos y Cotizaciones incorporados en STK-10D.

Para repetir la regresión de esta entrega, ejecuta `CHROMIUM_PATH=/ruta/a/chromium PYTHON=/ruta/a/python node tests/browser/pulido-stk10d1b.mjs`. `PLAYWRIGHT_MODULE` permite indicar una instalación existente y `POS_CDN_LOCAL` cargar copias exactas de Bootstrap 5.3.9 y de sus iconos.

## Rendimiento local

Se alternaron base y entrega en Chromium con el mismo catálogo sintético de 531 artículos, Django local y copias de los recursos CDN. Hubo un calentamiento y cinco muestras por versión y pantalla. Los bytes corresponden a los cuerpos sin comprimir registrados por Chromium tras estabilizarse la red. El tiempo es la mediana de `loadEventEnd`. Las consultas se midieron aparte con Django y SQLite sobre la misma base sintética.

| Pantalla | Solicitudes base → entrega | Cuerpos base → entrega | Carga base → entrega | Consultas SQL |
| --- | ---: | ---: | ---: | ---: |
| Inicio administrativo | 14 → 14 | 652.323 → 657.444 B | 255 → 242 ms | 7 → 7 |
| POS | 16 → 16 | 699.758 → 705.312 B | 458 → 365 ms | 3 → 3 |
| Productos | 17 → 17 | 712.166 → 717.357 B | 229 → 243 ms | 2 → 2 |
| Nueva cotización | 18 → 18 | 730.679 → 737.040 B | 364 → 325 ms | 2 → 2 |
| Estadísticas | 15 → 15 | 666.633 → 671.754 B | 372 → 276 ms | 8 → 8 |
| Facturas pendientes | 13 → 13 | 686.334 → 673.478 B | 288 → 434 ms | 25 → 25 |

El POS añadió 5.554 B sin comprimir en la carga inicial, un 0,8 %, y mantuvo 16 solicitudes. El CSS compartido creció 582 B en gzip, el CSS del POS 84 B y el buscador 22 B. El JavaScript principal del POS conserva 36.303 B. El catálogo conserva 56.705 B y tres consultas en la muestra. Se observaron cero solicitudes por pulsación o cambio de cantidad. El ensayo de búsqueda local arrojó p95 de 0,20 ms con 531 productos y 0,80 ms con 5.000.

Una repetición con mayor carga del entorno dio 720 → 827 ms para el POS y 384 → 339 ms para Facturas. Los tiempos locales sirven como referencia de estas muestras. Los recuentos de solicitudes y consultas se mantuvieron en ambas mediciones.

## Seguimiento

- Transferencias conserva avisos nativos por almacenes iguales, productos repetidos o una lista vacía. Cuando el servidor devuelve un error, la interfaz vuelve a presentar el formulario con la lista de productos vacía.
- Cuando Django rechaza una edición de proveedor, el formulario ligado aparece en el bloque de alta. Los mensajes de campo y la reapertura del diálogo quedan para la siguiente revisión de validación.
- Al marcar una notificación como leída, la interfaz quita el indicador cuando recibe confirmación. El recorrido conserva una carencia de aviso y reintento cuando falla la conexión.
- La revisión humana debe registrar comprensión, identificación de controles, lectura de advertencias, corrección de errores, ayuda requerida y finalización. Se mantienen las comprobaciones con lectores, teléfonos, impresora, teclado y lector de códigos del local antes de STK-11B.

## Propuesta de PR

**Título** · STK-10D1B · Pulido visual y accesibilidad de STOCKEX

**Descripción** · Mejora la lectura y la navegación de vendedores y administradores mediante ajustes en POS, cotizaciones, formularios y listados. Conserva los atajos, las operaciones y los permisos vigentes. Incluye evidencia de Django real en Chromium, métricas locales y una lista de aceptación para trabajadores con distintos niveles de experiencia digital.
