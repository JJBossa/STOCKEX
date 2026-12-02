# STK-BRAND-01 · Verificación y evidencia

| Referencia | Valor |
| --- | --- |
| Base confirmada en `origin/main` | `f667d05aba0a750254c35abbd335c018eb76a241` |
| Commit final de implementación | `2e7c3223c6920974a5b657c9bf65a9f35c3263fe` |
| Entrega con evidencias | [fix/stk-brand-01-logo-favicon](https://github.com/JJBossa/STOCKEX/commits/fix/stk-brand-01-logo-favicon/) |

La skill de inicio de STOCKEX no estaba disponible. Se siguieron las instrucciones del repositorio y se usaron Django local, SQLite temporal y perfiles sintéticos. La documentación de integración incluye las superficies, dimensiones, variantes y limitaciones de los doce archivos generados. [Integración y recursos](../funcionalidades/STK_BRAND_01_LOGO_FAVICON.md)

## Resultados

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
