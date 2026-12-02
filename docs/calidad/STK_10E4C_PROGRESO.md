# STK-10E4C · Progreso y entrega

| Revisión | Referencia |
| --- | --- |
| Base verificada de `origin/main` | `da0a1202e41b764e1f7b52976dd68136d7e29da2` |
| Commit final de implementación | `f4a76463e58b6293a003f81448891552d6119d76` |
| Punta de entrega con documentación y capturas | [`fix/stk-10e4c-ajustes-barra-superior`](https://github.com/JJBossa/STOCKEX/commits/fix/stk-10e4c-ajustes-barra-superior/) |

La skill de inicio de STOCKEX no estaba disponible. Se siguieron las instrucciones del repositorio y todas las pruebas y capturas se hicieron con Django local, SQLite temporal y cuentas sintéticas.

## Verificación

| Prueba | Resultado |
| --- | --- |
| `tests/browser/navegacion-stk10e4b.mjs` | Aprobada con vendedor y administrador a 320, 390, 768, 1024 y 1366 px, en claro y oscuro. |
| `tests/browser/soporte-stk10e4.mjs` | Aprobada. Verifica la ayuda contextual, retorno de foco, permisos y seguimiento de reportes, además de la conservación de una venta pendiente. |
| Django · navegación, soporte, seguridad de sesión y cotizaciones | 56 aprobadas y 3 omitidas. Los tres casos omitidos requieren PostgreSQL. |
| Django `check`, `node --check` y `git diff --check` | Aprobadas. |

La prueba de navegación mide la altura de la barra, la separación de los controles, el espacio reservado al título y los límites de los paneles. Comprueba el nombre de cuenta completo en el botón cuando cabe, la elipsis para un nombre sintético de 146 caracteres y su lectura completa en el menú. También verifica Tab, foco visible, apertura con Enter, cierre por Escape y clic externo, y devolución de foco con Escape. A 320 px comprueba el reflujo con texto al 150 % y colores forzados. En una ventana de 320 × 280 px comprueba el desplazamiento hasta **Cerrar sesión** con Accesibilidad abierta. Una prueba con el aviso real de primer uso comprueba que el menú se muestra por delante del aviso.

Chromium 156.0.8078.79 y Playwright 1.65.2 ejecutaron las pruebas con los recursos exactos de Bootstrap 5.3.9 y Bootstrap Icons 1.11.0 declarados por el repositorio. Axe-core 4.14.1 registró cero hallazgos en los paneles de cuenta, soporte y notificaciones a 320 y 1366 px para ambos perfiles y temas. Los anchos y los colores forzados se emularon en Chromium.

## Capturas comparativas

Las imágenes muestran los primeros 420 px de la ventana original a escala 1:1. Se usaron los mismos perfiles sintéticos en la base y en la corrección. Las capturas de vendedor corresponden a Punto de venta y las de administrador a Inicio. El aviso inicial de favoritos se dio por visto en ambas series para que cada imagen muestre el menú completo.

| Perfil y ancho | Claro | Oscuro |
| --- | --- | --- |
| Vendedor · 390 px | [Antes](stk_10e4c_capturas/antes-vendedor-390-claro.png) · [Después](stk_10e4c_capturas/despues-vendedor-390-claro.png) | [Antes](stk_10e4c_capturas/antes-vendedor-390-oscuro.png) · [Después](stk_10e4c_capturas/despues-vendedor-390-oscuro.png) |
| Vendedor · 1366 px | [Antes](stk_10e4c_capturas/antes-vendedor-1366-claro.png) · [Después](stk_10e4c_capturas/despues-vendedor-1366-claro.png) | [Antes](stk_10e4c_capturas/antes-vendedor-1366-oscuro.png) · [Después](stk_10e4c_capturas/despues-vendedor-1366-oscuro.png) |
| Administrador · 390 px | [Antes](stk_10e4c_capturas/antes-administrador-390-claro.png) · [Después](stk_10e4c_capturas/despues-administrador-390-claro.png) | [Antes](stk_10e4c_capturas/antes-administrador-390-oscuro.png) · [Después](stk_10e4c_capturas/despues-administrador-390-oscuro.png) |
| Administrador · 1366 px | [Antes](stk_10e4c_capturas/antes-administrador-1366-claro.png) · [Después](stk_10e4c_capturas/despues-administrador-1366-claro.png) | [Antes](stk_10e4c_capturas/antes-administrador-1366-oscuro.png) · [Después](stk_10e4c_capturas/despues-administrador-1366-oscuro.png) |

Panel de soporte a 1366 px. [Antes](stk_10e4c_capturas/antes-panel-soporte.png) · [Después](stk_10e4c_capturas/despues-panel-soporte.png)

## Archivos modificados

- `static/css/main.css` · Distribución, dimensiones, espaciado y orden de capas de la barra y el menú.
- `templates/navegacion/cuenta.html` y `templates/navegacion/soporte.html` · Identidad de la cuenta, icono y etiqueta de soporte.
- `tests/browser/navegacion-stk10e4b.mjs` · Regresión de presentación y teclado en los dos perfiles.
- `docs/funcionalidades/STK_10E4C_AJUSTES_BARRA_SUPERIOR.md` y este informe · Comportamiento y verificación.
- `docs/calidad/stk_10e4c_capturas/` · 18 capturas comparativas.

## Propuesta de PR

**Título** · STK-10E4C · Ajustar la barra superior y el menú de cuenta

**Descripción** · Da más espacio al nombre de usuario en la barra superior, muestra el nombre completo y el rol en un menú de cuenta más amplio, e identifica Soporte con un icono de ayuda y una etiqueta visible en pantallas amplias. Incluye capturas antes y después y pruebas de teclado, contraste y diseño adaptable para vendedor y administrador.
