# STK-09B1 · Experiencia del vendedor y operaciones diarias

La rama parte de `6f4b75941ae8a5457db50a1b4c64890a33c8536b`, merge de STK-09A. Conserva la paleta azul petróleo, los temas, el lateral plegable y los componentes Bootstrap compartidos.

## Operación diaria

- Inicio del vendedor saluda por nombre y prioriza Punto de venta, Mis ventas y Productos y precios según los permisos efectivos. Muestra el estado de Caja para quienes pueden vender, consultar o abrir. Cuando corresponde, indica quién puede abrirla.
- El resumen de Inicio usa los límites civiles de `America/Santiago` y el agregado vigente del Historial. Excluye las anulaciones del total y de la cantidad. La lista presenta las cinco ventas propias más recientes, incluidas las anuladas con su etiqueta. El Inicio administrativo sigue mostrando su catálogo y sus accesos.
- Venta rápida agrupa importe, métodos, efectivo opcional, vuelto y registro en una columna compacta. Venta detallada separa buscador, carrito y pago donde el espacio lo permite. Conserva el foco, Ctrl+Enter, la semántica de efectivo exacto, el último comprobante confirmado y la recuperación de intentos pendientes.
- POS identifica Caja abierta, cerrada o estado no disponible. La consulta de estado sigue siendo manual. Con estado desconocido o cerrado se bloquea un registro nuevo en la interfaz y se mantiene el reintento pendiente.
- Historial mantiene Hoy como período inicial, la paginación, los filtros, el desglose, la visibilidad de anuladas y el alcance. Mixto aparece en el resumen vigente cuando existen ventas vigentes de ese tipo.

## Catálogo operativo

| Ruta | Uso |
| --- | --- |
| `/productos/` | Catálogo de productos activos, filtro de categoría y búsqueda local por nombre, SKU o lector que envía el SKU. |
| `/productos/?vista=lista` | Alternativa paginada en HTML cuando JavaScript está deshabilitado. |
| `/productos/<id>/` | Ficha operativa de un producto activo, con SKU, categoría, precio de venta y descripción. |

El catálogo y su ficha requieren `inventario.view_producto`. `/#productos` sigue apuntando a una sección válida en Inicio y el menú lleva a la pantalla independiente. Las rutas de inventario existentes siguen disponibles según sus controles de acceso. La ficha operativa utiliza el precio CLP de la operación vigente del POS. Las búsquedas ignoran tildes y mayúsculas, admiten varias palabras y reutilizan el índice local de STK-03. Los estados «No hay productos activos» y «No hay coincidencias para esta búsqueda» indican situaciones distintas. La tabla incluye productos activos con stock cero.

## Personalización por cuenta

La sección **Personalización** vive en la edición existente de usuarios. El formulario permite guardar Inicio, Punto de venta, Productos o Mis ventas, activar individualmente la bienvenida y editar o previsualizar el mensaje de hasta 140 caracteres. El formulario de personalización guarda sus propios campos. El formulario de edición general conserva las preferencias.

La migración aditiva `0025_preferencias_operativas` crea una tabla uno a uno con el usuario de Django. Una cuenta sin fila conserva Inicio y bienvenida desactivada. El servidor valida el destino al guardar y al iniciar sesión. Si se revoca acceso, el destino vuelve a Inicio. Un `next` local para una pantalla reconocida y autorizada tiene prioridad, preserva consulta y fragmento y se devuelve como ruta relativa. El historial verifica el alcance cuando `next` apunta al detalle de una venta. El guardado mantiene `auth.change_user`, las restricciones sobre la cuenta gestionada y el token CSRF de la vista existente.

## Bienvenida circular

El diseño usa fondo `#101C24`, marca tipográfica de 28 px, peso 700, espaciado de 4 px, círculo de 36 px y borde de 3 px. STOCK usa `#F1F5F7` y EX y el segmento activo usan `#58B4CA`. El texto «Preparando tu espacio de trabajo...» usa `#B5C6CF`. La rotación dura 850 ms y se desactiva con `prefers-reduced-motion`. La bienvenida mantiene el fondo oscuro en ambos temas.

El mensaje configurable se escapa en Django y la vista previa asigna texto mediante `textContent`. Ante un campo vacío, el saludo usa el nombre de la cuenta autenticada. La sesión guarda temporalmente la bienvenida para el destino autenticado y la consume al renderizarlo. El componente comienza oculto y se activa durante la carga del documento. Desaparece en `DOMContentLoaded`, si se abandona la página o al enfocar un control disponible. Usa un mensaje de estado accesible y funciona sin temporizadores, porcentajes ni solicitudes de recursos visuales externos. Con JavaScript deshabilitado, el destino se muestra con sus controles habituales y la bienvenida queda oculta.

Esta etapa utiliza CSS y texto. Para incorporar recursos posteriormente, se debe definir un catálogo estático con revisión de los archivos y selección por identificador. Una eventual subida desde el panel debería usar almacenamiento de objetos persistente, con autorización, tamaños y formatos validados y sanitización si se admite SVG.

## Rendimiento

La referencia publicada para STK-09A fue 343 ms en Inicio, 307 ms en POS y 321 ms en Caja con administrador. La comparación de esta rama usa siete pares alternados por vista, con contextos nuevos de Chromium, datos idénticos, recursos CDN servidos desde una copia local y cuentas con la bienvenida desactivada. Los tiempos son medianas de `loadEventEnd` y los tamaños son bytes sin compresión.

| Cuenta y vista | Carga (ms) | HTML (B) | CSS propio (B) | JS propio (B) | HTTP | SQL frío / caliente |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Administrador · Inicio | 358 → 347 | 156540 → 156613 | 35468 → 35468 | 39063 → 39424 | 14 → 14 | 12/11 → 12/11 |
| Administrador · POS | 348 → 314 | 29627 → 29911 | 42933 → 44477 | 59797 → 60365 | 15 → 15 | 6/6 → 6/6 |
| Administrador · Caja | 323 → 310 | 25250 → 25316 | 35632 → 35632 | 53879 → 53906 | 15 → 15 | 12/12 → 12/12 |
| Vendedor · Inicio | 323 → 304 | 106627 → 14698 | 35468 → 38108 | 39063 → 39424 | 14 → 15 | 12/11 → 10/10 |
| Vendedor · POS | 306 → 332 | 20373 → 20634 | 42933 → 44477 | 59797 → 60365 | 15 → 15 | 6/6 → 6/6 |

El tiempo hasta habilitar el formulario POS fue de 333 → 309 ms en el administrador y de 300 → 325 ms en el vendedor. La muestra registró un aumento en el POS del vendedor aun con los mismos recuentos SQL y HTTP. El CSS propio del POS creció 1544 B y el JavaScript 568 B. La carga de Inicio del vendedor redujo cerca del 86 % de HTML y agregó una petición para su hoja de estilos.

La lectura de preferencias agrega una consulta durante el login, de 9 a 10 en ambas cuentas. El panel agrega una consulta de estado, una agregación de ventas y una lectura de cinco registros sin N+1, mientras retira el trabajo del catálogo administrativo. Productos añade una carga inicial del catálogo y ninguna petición por tecla. El índice de STK-03 obtuvo p95 de .50 ms con 531 productos y 2.70 ms con 5000 en la prueba local.

| Suite | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria compartida | 349 | 6 |
| SQLite en archivo | 349 | 6 |
| PostgreSQL 15 | 354 | 1 |

Las mediciones individuales, consultas y resultados automatizados acompañan las capturas en el ZIP de revisión.

## Validación y evidencias

- Pruebas completas en SQLite compartida en memoria, SQLite en archivo y PostgreSQL 15. Pruebas adicionales de aislamiento, permisos, compatibilidad, preferencias, migración y redirecciones seguras. Verificación de dependencias, chequeos de Django, migraciones, lint y simulación de Google Apps Script.
- Las pruebas de Chromium usan Django real, cuentas y datos sintéticos. Cubren venta rápida y detallada, Caja, historial, anulaciones, fiados, abonos, recuperación, consulta de catálogo y personalización. La prueba de bienvenida retiene un recurso real del POS desde el navegador para inspeccionar el loader y lo libera para comprobar su retiro al quedar lista la página.
- Se revisaron los temas claro y oscuro a 390, 768, 950, 1366 y 1920 px. Axe-core registró cero infracciones en ocho análisis de Inicio, POS, Historial y Productos. El contraste del texto secundario del loader fue 9.84:1 y el del acento frente a la pista del spinner, 3.84:1. Las evidencias contienen las capturas, la revisión WCAG con axe-core, el zoom real al 200 %, las mediciones y el recuento de consultas.
- Para repetir [la prueba de Chromium](../../tests/browser/experiencia-vendedor.mjs), iniciar Django local con `tests.browser.punto_venta_django.preparar_datos()`. Configurar la cuenta sintética `pos-vendedor-a` para abrir POS y mostrar bienvenida, y dejar `pos-vendedor-b` con sus preferencias predeterminadas. Usar `STOCKEX_BROWSER_URL` para indicar el servidor y `STOCKEX_CAPTURAS` para guardar PNG. Ejecutar `node tests/browser/experiencia-vendedor.mjs` con las variables habituales de Playwright.

## Limitaciones y próximas etapas

El loader cubre la fase disponible del documento autenticado en Chromium. En cargas rápidas puede llegar a omitirse visualmente. El catálogo utiliza el precio recibido al cargar la página y la ficha consulta el valor al abrirla. El POS mantiene la verificación de precios del servidor al registrar.

STK-09B2 podrá reorganizar las pantallas administrativas. STK-09C podrá revisar los módulos heredados y sus perfiles de carga en el entorno de pruebas desplegado.
