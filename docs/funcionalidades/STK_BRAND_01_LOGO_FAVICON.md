# STK-BRAND-01 · Identidad visual de STOCKEX

La nueva identidad se aplica en el acceso, la navegación, la bienvenida, la pestaña del navegador, los correos HTML y la firma del ticket térmico.

| Referencia | Commit |
| --- | --- |
| Base verificada en `origin/main` | `f667d05aba0a750254c35abbd335c018eb76a241` |
| Implementación final | `2e7c3223c6920974a5b657c9bf65a9f35c3263fe` |

La documentación y las capturas se entregan en el commit siguiente de la [rama de entrega](https://github.com/JJBossa/STOCKEX/commits/fix/stk-brand-01-logo-favicon/).

## Recursos preparados

![Vista previa de los doce recursos de STOCKEX](../calidad/stk_brand_01_capturas/recursos.webp)

| Recurso | Tamaño en píxeles | Uso |
| --- | ---: | --- |
| [stockex-logo-dark.png](../../static/branding/stk-brand-01/stockex-logo-dark.png) | 569 × 142 | Fondo oscuro del lateral, acceso oscuro, bienvenida y correos |
| [stockex-logo-light.png](../../static/branding/stk-brand-01/stockex-logo-light.png) | 574 × 143 | Acceso y barra pública en tema claro |
| [stockex-isotipo.png](../../static/branding/stk-brand-01/stockex-isotipo.png) | 147 × 156 | Lateral plegado |
| [stockex-app-icon.png](../../static/branding/stk-brand-01/stockex-app-icon.png) | 211 × 211 | Recorte maestro de iconos de aplicación |
| [stockex-favicon.ico](../../static/branding/stk-brand-01/stockex-favicon.ico) | 16, 32 y 48 | `shortcut icon` y ruta `/favicon.ico` |
| [stockex-favicon-16x16.png](../../static/branding/stk-brand-01/stockex-favicon-16x16.png) | 16 × 16 | Declaración `rel="icon"` |
| [stockex-favicon-32x32.png](../../static/branding/stk-brand-01/stockex-favicon-32x32.png) | 32 × 32 | Declaración `rel="icon"` |
| [stockex-apple-touch-icon.png](../../static/branding/stk-brand-01/stockex-apple-touch-icon.png) | 180 × 180 | Acceso directo de Apple, con fondo azul opaco |
| [stockex-icon-192.png](../../static/branding/stk-brand-01/stockex-icon-192.png) | 192 × 192 | Icono del manifiesto web |
| [stockex-icon-512.png](../../static/branding/stk-brand-01/stockex-icon-512.png) | 512 × 512 | Icono del manifiesto web |
| [stockex-logo-black.png](../../static/branding/stk-brand-01/stockex-logo-black.png) | 565 × 130 | Firma de STOCKEX en el ticket térmico |
| [stockex-logo-white.png](../../static/branding/stk-brand-01/stockex-logo-white.png) | 566 × 130 | Variante de reserva para aplicaciones monocromáticas sobre fondo oscuro |

Los dos JPG de Gemini aportan los píxeles de los recursos. La lámina de 1376 × 768 contiene los logotipos horizontales, los monocromáticos, el icono de aplicación y el favicon. El isotipo procede del ejemplar aislado sobre fondo oscuro de la lámina de 1200 × 896. Se usaron OpenCV, NumPy y Pillow para recuperar el alfa de los bordes, separar el damero del favicon y recortar los márgenes. La extracción conserva la geometría y los degradados de las láminas.

Las versiones finales son raster. La compresión JPEG de origen limita el detalle fino de los bordes. El icono de 512 px se amplió con Lanczos desde el recorte de 211 px. El favicon usa el dibujo de la muestra específica de la segunda lámina, reducido a los tamaños de navegador.

## Integración

| Superficie | Archivos y comportamiento |
| --- | --- |
| Navegación lateral | `templates/navegacion/lateral.html` y `static/css/main.css` muestran el logo oscuro sobre el fondo oscuro del lateral expandido. El isotipo ocupa 32 px de ancho en escritorio plegado. En móvil, el lateral abierto muestra el logo horizontal. |
| Acceso y barra pública | `templates/navegacion/superior.html` elige la variante con el tema activo. `templates/inventario/login.html` hereda la barra. La barra autenticada presenta el título de la sección. |
| Bienvenida y vista previa | `templates/navegacion/bienvenida.html` y `static/css/bienvenida.css` sustituyen la firma tipográfica por el logo de fondo oscuro. |
| Pestaña y accesos directos | `templates/marca/iconos.html` se comparte entre `templates/base.html` y el admin de Django. Declara ICO, dos PNG, icono de Apple, manifiesto y color de tema. |
| Manifiesto y favicon alternativo | `control_stock/urls.py` sirve `/manifest.webmanifest` como `application/manifest+json` y dirige `/favicon.ico` al recurso estático. El manifiesto resuelve iconos mediante la etiqueta `static` de Django. |
| Correos HTML | `templates/marca/correo.html` aporta el logo oscuro a los mensajes de cierre y documento. El gráfico público usa HTTPS en el dominio de STOCKEX y texto alternativo cuando el lector bloquea imágenes. El rótulo del comercio sigue en el contenido del mensaje. |
| Salidas impresas | `inventario/views_impresion.py` incorpora el monocromático negro en la firma del ticket térmico, con un máximo de 25 × 6 mm. El encabezado del ticket, los comprobantes A4 y las cotizaciones identifican a La Previa. |

La ruta de recursos incluye la versión `stk-brand-01` y la hoja de estilos principal usa esa misma versión en su URL. `collectstatic` entrega los gráficos a WhiteNoise. El trabajador de sesión excluye `/static/` de su manejador de peticiones.

[Pruebas y capturas antes y después](../calidad/STK_BRAND_01_PROGRESO.md)
