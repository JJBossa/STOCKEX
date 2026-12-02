# STK-10E4C · Progreso y entrega

| Revisión | Referencia |
| --- | --- |
| Base verificada de `origin/main` | `da0a1202e41b764e1f7b52976dd68136d7e29da2` |
| Implementación de la barra superior | `f4a76463e58b6293a003f81448891552d6119d76` |
| Entrega inicial de la barra superior | `644ff4d3cd43d264947f7cf65db78537d60f8372` |
| Implementación de confirmaciones y sesión | `df9fc8925efb44a91d1e21f83def193994b0d33a` |
| Punta de entrega con documentación y capturas | [`fix/stk-10e4c-ajustes-barra-superior`](https://github.com/JJBossa/STOCKEX/commits/fix/stk-10e4c-ajustes-barra-superior/) |

La skill de inicio de STOCKEX no estaba disponible. Se siguieron las instrucciones del repositorio y todas las pruebas y capturas se hicieron con Django local, SQLite temporal y cuentas sintéticas.

## Verificación de la barra superior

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
- `docs/calidad/stk_10e4c_capturas/` · 18 capturas comparativas de la entrega visual.
- `control_stock/settings.py`, `inventario/sesion_web.py`, `static/js/sesion-web.js`, `static/js/trabajador-sesion-web.js` y `templates/base.html` · Referencia visual, estado de sesión, bloqueo por documento y reintento.
- Plantillas operativas de `templates/inventario/`, `templates/retroalimentacion/confirmacion.html`, `static/js/mejoras-ux.js`, `static/js/validacion-formularios.js`, `static/js/caja.js`, `static/js/punto-venta.js` y `static/js/soporte.js` · Confirmaciones, borradores, validación y estados de envío.
- `inventario/views.py` y `inventario/views_clientes.py` · Valores guardados que se comparan con la edición actual, incluso tras un rechazo de Django. Se retiraron del inventario de lint los hallazgos resueltos en el bloque modificado de `views.py`.
- `tests/test_seguridad_stk10c.py` y suites Chromium en `tests/browser/` · Referencia visual, aislamiento, foco, cancelaciones y regresiones de operaciones.

## Matriz de acciones auditadas

| Área y perfil | Riesgo | Confirmación o validación |
| --- | --- | --- |
| Venta rápida y detallada · vendedor y administrador | Alto por su efecto financiero | Registro directo con validación de montos y stock, prevención de doble envío e idempotencia. |
| Anulación de venta · administrador autorizado | Alto | Diálogo de peligro con número, importe y consecuencia. Si se pierde la respuesta, se consulta el estado antes de intentar otra anulación. |
| Caja · vendedor y administrador | Alto | Apertura, ingreso y retiro con importe; los movimientos identifican la sesión. El cierre conserva la revisión de contado, esperado y diferencia. |
| Fiados, abonos y conciliación · perfiles autorizados | Alto | Revisión existente de cliente, monto y saldo. La recuperación conserva la clave original. Cerrar un intento de venta en conflicto pide una revisión explícita. El alta manual de cuentas por cobrar sigue suspendida. |
| Productos, precios, imagen y Excel · administrador | Medio a alto | Guardado ordinario directo. Se revisan precios o stock si cambian. Eliminar imagen usa un diálogo de peligro. La importación conserva la vista previa y su confirmación. |
| Clientes · vendedor y administrador según permisos | Medio a alto | Alta y edición de contacto directas. El cambio de límite de crédito o estado se confirma. Eliminar y consolidar conservan sus pantallas de revisión. |
| Usuarios · administrador | Alto | Confirmación para desactivar desde la edición y cambiar la contraseña. La desactivación dedicada mantiene su revisión y el alta conserva la validación del servidor. |
| Cotizaciones y correo · vendedor y administrador según permisos | Bajo para guardar la cotización, alto para enviar el PDF | Guardado directo con validación de fechas, cantidades y descuentos. El correo revisa destinatario y documento antes de entrar en cola. |
| Ajustes, transferencias y movimientos de stock · administrador | Medio a alto | La solicitud de ajuste o transferencia se puede guardar directamente. Aprobar, rechazar y completar identifican el ajuste o los almacenes y explican la consecuencia. Los movimientos existentes siguen sujetos a validación y permisos. |
| Devoluciones, órdenes de compra y recepción · administrador | Alto | Las consultas siguen disponibles. Las rutas de escritura permanecen suspendidas. |
| Facturas, categorías, proveedores e impresión · administrador | Bajo para consulta e impresión, alto para eliminar | Se reutilizan las revisiones existentes. El proveedor muestra su nombre al eliminar. La impresión de etiquetas señala una selección vacía dentro de la página. |
| Eliminación autorizada de datos de prueba · administrador autorizado | Crítico | Vista previa, motivo, declaración, palabra `ELIMINAR`, comprobante y controles del servidor conservados. |
| Descarte de formularios · ambos perfiles | Medio | Confirmación al seguir enlaces internos desde un formulario protegido con cambios. Cancela sin borrar valores y devuelve el foco. |
| Mesa de ayuda · vendedor y administrador | Bajo para reporte o respuesta, medio al resolver o cerrar | El alta y las respuestas mantienen validaciones y estados de envío. Resolver o cerrar identifica el reporte y el estado propuesto. |
| Favoritos, notificaciones, navegación, consultas y preferencias · ambos perfiles | Bajo, salvo las acciones masivas ya revisadas | Se mantiene el flujo directo de consulta. Se reutiliza la confirmación existente para el marcado masivo. |

## Sesión y regresiones de la ampliación

El aviso aparece si transcurren 800 ms. Durante una revalidación con la misma referencia, Chromium conservó importe, foco y posición. Si la identidad es incierta o falla la comprobación, se ocultan los elementos privados y el reintento queda disponible. El `403` o una referencia incompatible fuerzan el ingreso. El trabajador conserva el bloqueo por documento al reciclarse y Django mantiene la comprobación de autorización. La referencia visual es una ayuda para presentar la pantalla y solo acompaña los cambios de la cookie de sesión.

| Suite completa | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria | 566 | 17 |
| PostgreSQL 17.12 | 582 | 1 |
| Apps Script simulado | 13 | 0 |

Las dos suites Python agregan una prueba respecto de la referencia, que verifica la rotación de la referencia visual y que el servidor siga exigiendo la credencial de pestaña. Se usaron credenciales sintéticas con un hasher rápido en ajustes temporales. PostgreSQL se ejecutó localmente con un clúster desechable. Pytest emitió una advertencia al retirar la base de pruebas porque quedaban dos conexiones abiertas, como en la etapa anterior. La suite terminó con código 0.

| Regresión en Chromium | Cobertura |
| --- | --- |
| `sesiones-stk10c.mjs` | Demora con el POS visible, bloqueo de escritura, cambio de cuenta, conexión interrumpida, reciclaje del trabajador, restauración y respuesta tardía. |
| `complemento-stk10d1b.mjs` | F5, duplicación, cierre, reapertura, ocho horas simuladas, dos trabajadores y reinicio real de Gunicorn. Recuperación con la clave original y comprobación de transferencias, proveedores y notificaciones. |
| `anulacion-venta.mjs` y `correo-documentos-stk10e2.mjs` | Confirmación, cancelación, foco y datos conservados. Una sola escritura ante envíos repetidos y recuperación tras perder la respuesta. |
| `caja.mjs`, `punto-venta.mjs` y `componentes-stk10d1a.mjs` | Apertura, movimientos, cierre, fiados, abonos, carrito, descarte, validación de precio y guardado. Reintento por teclado con una confirmación abierta y retorno del foco a Cancelar. |
| `soporte-stk10e4.mjs` y `navegacion-stk10e4b.mjs` | Reportes, seguimiento, fotos aisladas, permisos, notificaciones y barra superior. Cobertura de teclado, claro y oscuro y reflujo de 320 a 1366 px para la barra. |

Pasaron Django `check`, la comprobación de migraciones, Flake8, Black, sintaxis JavaScript y `git diff --check`.

Las comparaciones se hicieron con Chromium local y datos sintéticos. La protección de borradores se aplica a enlaces internos y atajos de navegación en los formularios indicados. Los controles del navegador, como F5 y cerrar la pestaña, mantienen su política de sesión. Una invalidación iniciada en el servidor se aplica cuando se recibe el resultado de la comprobación. Los valores protegidos permanecen bloqueados durante la espera.

La programación aprobada de correos sigue el intervalo de 15 minutos. El alcance de infraestructura aprobado usa los planes gratuitos de Render y Supabase. La interfaz opera en español, con temas claro y oscuro, tamaño de texto y atajos de una sola letra.

### Capturas de la ampliación

- Apertura de caja con importe. [Captura](stk_10e4c_ampliacion/confirmacion-apertura.png)
- Anulación con foco en Cancelar y acción de peligro. [Captura](stk_10e4c_ampliacion/confirmacion-anulacion.png)
- Revalidación demorada con la pantalla de POS visible. [Captura](stk_10e4c_ampliacion/sesion-revalidacion-demora.png)
- Conexión interrumpida y reintento con el contenido protegido. [Captura](stk_10e4c_ampliacion/sesion-sin-conexion.png)

## Propuesta de PR

**Título** · STK-10E4C · Pulir la barra superior, confirmar operaciones y revalidar la sesión en segundo plano

**Descripción** · Ajusta la barra superior y el menú de cuenta para vendedor y administrador. Reutiliza los diálogos de STOCKEX para operaciones de riesgo, añade validación preventiva y protege los borradores al navegar. La sesión se comprueba en segundo plano cuando el navegador reconoce la misma referencia; las escrituras quedan bloqueadas hasta la respuesta y la vista se protege ante cambios de cuenta o fallos. Incluye evidencia en Chromium, el reinicio real de Gunicorn y las suites completas de SQLite y PostgreSQL.
