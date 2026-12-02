# STK-BRAND-01 · Verificación y evidencia

| Referencia | Valor |
| --- | --- |
| Base confirmada en `origin/main` | `f667d05aba0a750254c35abbd335c018eb76a241` |
| Implementación visual | `2e7c3223c6920974a5b657c9bf65a9f35c3263fe` |
| Base de la corrección previa al PR | `ef655fc7462a7aec7e119e03d9252df66eb4cb01` |
| Entrega con evidencias | [fix/stk-brand-01-logo-favicon](https://github.com/JJBossa/STOCKEX/commits/fix/stk-brand-01-logo-favicon/) |

La skill de inicio de STOCKEX no estaba disponible. Se siguieron las instrucciones del repositorio y se usaron Django local, SQLite temporal y perfiles sintéticos. La documentación de integración incluye las superficies, dimensiones, variantes y limitaciones de los doce archivos generados. [Integración y recursos](../funcionalidades/STK_BRAND_01_LOGO_FAVICON.md)

## Corrección previa al PR

La firma de correo obtiene su origen HTTPS de `STOCKEX_PUBLIC_ORIGIN` o, cuando esa variable está vacía, de `RENDER_EXTERNAL_URL`. Con el origen de producción indicado, el HTML incluye la URL de `stockex-3wjf.onrender.com`. Con una configuración ausente o inválida, incluye una firma de texto. La prueba cubre el cierre de caja, la cotización y el comprobante de venta, incluidos el nombre La Previa y el mensaje en texto plano.

El control de sesión permite las dos rutas públicas identificadas por nombre y el trabajador de servicio las deja pasar por su ruta exacta. El favicon usa la URL del almacenamiento estático al redirigir. Se conservaron los doce gráficos y todas las capturas de la revisión visual.

| Comprobación de la corrección | Evidencia |
| --- | --- |
| Origen y correo | `tests/test_marca_stk_brand_01.py` prueba el dominio actual, la prioridad del dominio personalizado, el origen vacío o inválido, las cabeceras de cliente, la URL absoluta HTTPS de estáticos y la firma textual. Usa las funciones que generan los correos de cierre, cotización y venta. |
| WhiteNoise con `DEBUG=False` | La prueba ejecuta `collectstatic` con el almacenamiento activo y con el backend de manifiesto comprimido que conserva solo nombres con huella. En ambos casos comprueba la ruta canónica `/favicon.ico`, su redirección, el manifiesto y los iconos estáticos para los tres estados de sesión y con cabeceras de recarga. Sin credencial de pestaña, Inicio redirige al acceso y la verificación de sesión devuelve 403. |
| Chromium 156.0.8078.79 con Django | `tests/browser/sesiones-stk10c.mjs` comprueba los iconos y el manifiesto sin sesión, con pestaña autorizada y con solo la cookie, incluso tras una recarga por DevTools con caché omitida. El ensayo del favicon añade una consulta para evitar el tratamiento de la ruta canónica como una petición interna del navegador instrumentado. La prueba HTTP de Django cubre la ruta canónica exacta. También pasaron las regresiones de aislamiento, bloqueo de escrituras, recuperación y navegación de `tests/browser/sesiones-stk10c.mjs` y `tests/browser/navegacion-stk10e4b.mjs`. |
| Suite dirigida de Django | 222 aprobadas y 4 omitidas en SQLite. Incluye las pruebas de branding, correo, navegación, impresión y seguridad de sesión. |
| Suite completa de SQLite | 593 aprobadas y 17 omitidas. Las omisiones requieren características de PostgreSQL. |
| Suite completa de PostgreSQL 17.12 | 609 aprobadas y 1 omitida por ser específica de SQLite. Pytest emitió un aviso al retirar la base temporal, porque había dos conexiones abiertas. La suite terminó con código 0. |
| Comprobaciones estáticas | Django `check`, Flake8, Black, sintaxis JavaScript y `git diff --check`. |

Las suites usan datos sintéticos y servicios locales. La configuración del dominio de producción se probó como entrada del proceso Django. La disponibilidad del PNG en un despliegue de producción y su visualización en un proveedor real de correo quedan fuera de esta verificación.

## Resultados de la revisión visual original

| Verificación | Resultado |
| --- | --- |
| Chromium 156.0.8078.79 con Django | Vendedor y administrador, tema claro y oscuro, 390 y 1366 px. Se comprobaron acceso, barra pública, lateral abierto y plegado, carga de imágenes, proporción y ausencia de desborde. En móvil se verificó el lateral abierto y cerrado. |
| Pestaña de Chromium con ventana visible | El mismo perfil y la misma URL pasaron del icono genérico al nuevo isotipo. Tras recargar con la caché omitida, Chromium mostró el favicon y guardó las versiones de 16 y 32 px del ICO para esa URL. |
| Manifiesto, caché y estáticos | Chromium leyó el manifiesto sin errores. Con `DEBUG=False`, después de `collectstatic`, Django sirvió el manifiesto con `application/manifest+json` y WhiteNoise respondió 200 para los PNG y el ICO. Se verificaron 16, 32 y 48 px en el ICO, 180 px en Apple y 192 y 512 px en el manifiesto. |
| Regresión de navegación | `tests/browser/navegacion-stk10e4b.mjs` pasó en vendedor y administrador, con cinco anchos, ambos temas, teclado y foco. |
| Correos HTML | Cierre y documento generados por Django, capturados en Chromium con el PNG servido localmente. Ambos muestran el logo oscuro y La Previa. Los textos alternativos y los mensajes en texto plano siguieron disponibles. |
| Administrador de Django | La vista `/admin/` autenticada renderizó los enlaces de iconos. |
| Documentos | ReportLab generó el ticket térmico con el logo negro y su máscara alfa. El comprobante A4 y el encabezado del ticket conservaron la identificación de La Previa. Las pruebas de correo y cotizaciones cubrieron los PDF adjuntos y las salidas de cotización. |
| Suite completa de Django con SQLite | 566 aprobadas y 17 omitidas. Se usó un verificador rápido de contraseñas en ajustes temporales de prueba. |
| Suite dirigida de Django | 84 aprobadas y 2 omitidas. Las omisiones requieren PostgreSQL. |
| Comprobaciones estáticas | Django `check`, Flake8, Black y `git diff --check` pasaron. La actualización del inventario de lint se limita a `views_impresion.py`. |

La revisión de correos fue local y la prueba de impresión consistió en generar y rasterizar el PDF. Quedan fuera de esta evidencia la recepción en un proveedor de correo, la impresión física y la instalación de un acceso directo en un dispositivo Apple.

## Capturas comparativas

| Vista | Antes | Después |
| --- | --- | --- |
| Pestaña de Chromium | [Icono genérico](stk_brand_01_capturas/antes-pestana.webp) | [Isotipo STOCKEX](stk_brand_01_capturas/despues-pestana.webp) |
| Acceso · 1366 px · claro | [Antes](stk_brand_01_capturas/antes-login-1366-claro.webp) | [Después](stk_brand_01_capturas/despues-login-1366-claro.webp) |
| Acceso · 390 px · oscuro | [Antes](stk_brand_01_capturas/antes-login-390-oscuro.webp) | [Después](stk_brand_01_capturas/despues-login-390-oscuro.webp) |
| Vendedor · 1366 px · claro · expandido | [Antes](stk_brand_01_capturas/antes-vendedor-1366-claro-expandido.webp) | [Después](stk_brand_01_capturas/despues-vendedor-1366-claro-expandido.webp) |
| Vendedor · 1366 px · claro · plegado | [Antes](stk_brand_01_capturas/antes-vendedor-1366-claro-colapsado.webp) | [Después](stk_brand_01_capturas/despues-vendedor-1366-claro-colapsado.webp) |
| Vendedor · 390 px · oscuro · abierto | [Antes](stk_brand_01_capturas/antes-vendedor-390-oscuro-expandido.webp) | [Después](stk_brand_01_capturas/despues-vendedor-390-oscuro-expandido.webp) |
| Vendedor · 390 px · oscuro · cerrado | [Antes](stk_brand_01_capturas/antes-vendedor-390-oscuro-colapsado.webp) | [Después](stk_brand_01_capturas/despues-vendedor-390-oscuro-colapsado.webp) |
| Administrador · 1366 px · oscuro · expandido | [Antes](stk_brand_01_capturas/antes-administrador-1366-oscuro-expandido.webp) | [Después](stk_brand_01_capturas/despues-administrador-1366-oscuro-expandido.webp) |
| Administrador · 1366 px · oscuro · plegado | [Antes](stk_brand_01_capturas/antes-administrador-1366-oscuro-colapsado.webp) | [Después](stk_brand_01_capturas/despues-administrador-1366-oscuro-colapsado.webp) |
| Administrador · 390 px · claro · abierto | [Antes](stk_brand_01_capturas/antes-administrador-390-claro-expandido.webp) | [Después](stk_brand_01_capturas/despues-administrador-390-claro-expandido.webp) |
| Administrador · 390 px · claro · cerrado | [Antes](stk_brand_01_capturas/antes-administrador-390-claro-colapsado.webp) | [Después](stk_brand_01_capturas/despues-administrador-390-claro-colapsado.webp) |
| Correo de cierre | [Antes](stk_brand_01_capturas/antes-correo-cierre.webp) | [Después](stk_brand_01_capturas/despues-correo-cierre.webp) |
| Correo de documento | [Antes](stk_brand_01_capturas/antes-correo-documento.webp) | [Después](stk_brand_01_capturas/despues-correo-documento.webp) |
| Ticket térmico | [Antes](stk_brand_01_capturas/antes-termico.webp) | [Después](stk_brand_01_capturas/despues-termico.webp) |

[Vista individual de los doce gráficos](stk_brand_01_capturas/recursos.webp)

## Propuesta de PR

**STK-BRAND-01 · Integrar el nuevo logo y favicon de STOCKEX**

Incorpora los doce gráficos extraídos de las láminas de Gemini y aplica la nueva identidad en navegación, acceso, bienvenida, navegador, correos HTML y firma del ticket térmico. Agrega un manifiesto con los iconos de aplicación. La Previa conserva su identificación como comercio. La entrega incluye capturas comparativas, revisión de WhiteNoise y pruebas en Chromium y Django.
