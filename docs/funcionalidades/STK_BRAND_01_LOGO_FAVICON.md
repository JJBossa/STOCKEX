# STK-BRAND-01 · Identidad visual de STOCKEX

La nueva identidad se aplica en el acceso, la navegación, la bienvenida, la pestaña del navegador, los correos HTML y la firma del ticket térmico.

| Referencia | Commit |
| --- | --- |
| Base verificada en `origin/main` | `f667d05aba0a750254c35abbd335c018eb76a241` |
| Implementación de la identidad visual | `2e7c3223c6920974a5b657c9bf65a9f35c3263fe` |
| Entrega visual revisada antes de la corrección | `ef655fc7462a7aec7e119e03d9252df66eb4cb01` |

La corrección del origen de correo y de las rutas públicas se entrega en la misma rama que la implementación y las capturas. [Historial de la rama](https://github.com/JJBossa/STOCKEX/commits/fix/stk-brand-01-logo-favicon/)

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
| Manifiesto y favicon alternativo | `control_stock/urls.py` sirve `/manifest.webmanifest` como `application/manifest+json` y dirige `/favicon.ico` a la URL que resuelve el almacenamiento estático de Django. El manifiesto usa el mismo almacenamiento para sus iconos. |
| Correos HTML | `templates/marca/correo.html` comparte la firma de STOCKEX entre el cierre de caja, las cotizaciones y los comprobantes. El rótulo de La Previa sigue en el contenido del mensaje. |
| Salidas impresas | `inventario/views_impresion.py` incorpora el monocromático negro en la firma del ticket térmico, con un máximo de 25 × 6 mm. El encabezado del ticket, los comprobantes A4 y las cotizaciones identifican a La Previa. |

La ruta de recursos incluye la versión `stk-brand-01` y la hoja de estilos principal usa esa misma versión en su URL. `collectstatic` entrega los gráficos a WhiteNoise.

## Origen público de los correos

Django lee `STOCKEX_PUBLIC_ORIGIN` al iniciar. Un dominio personalizado se puede configurar con esa variable. Cuando está vacía, Django usa `RENDER_EXTERNAL_URL`, la variable proporcionada por Render. Con el origen de producción indicado por el propietario, la URL del logo resuelve bajo `https://stockex-3wjf.onrender.com`.

El origen debe contener HTTPS y un nombre de dominio. Se admite la barra final y se descartan valores con ruta, consulta, fragmento, credenciales o un puerto inválido. Un valor explícito inválido produce la firma textual **STOCKEX**, igual que la ausencia de origen. Con un origen válido, la etiqueta estática de Django resuelve el PNG, incluidos los nombres con huella de `collectstatic`. Un `STATIC_URL` absoluto se acepta para el logo cuando su origen también cumple la validación HTTPS.

La generación del HTML usa la configuración del proceso y el almacenamiento estático. No usa cabeceras de la petición ni realiza consultas de red para preparar el logo. El texto alternativo identifica a STOCKEX en clientes que bloquean imágenes. Los mensajes en texto plano conservan su firma y los datos del comercio.

## Acceso público de los iconos

`inventario/sesion_web.py` reconoce las rutas con nombre `marca_favicon` y `marca_manifest` antes de verificar la credencial de pestaña. El trabajador de servicio deja pasar directamente `/favicon.ico` y `/manifest.webmanifest`, además de la exclusión existente para `/static/`. Las páginas y operaciones privadas siguen sujetas al control de sesión y a sus permisos.

[Pruebas y capturas antes y después](../calidad/STK_BRAND_01_PROGRESO.md)
