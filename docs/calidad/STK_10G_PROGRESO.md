# STK-10G — Progreso y evidencia

Rama `feat/stk-10g-resumen-ventas-pos`. Base verificada `1c25c95765d62549a2d36a957536f2c0944b8edd`, fusión del PR #37. La skill de inicio de STOCKEX no estaba disponible en el catálogo ni en el repositorio. Se siguieron las convenciones y comandos de verificación del proyecto.

## Ajuste final de confirmación y móvil

La revisión parte del commit publicado `d767d82532a52ef15e30785ef062bdef2b2fdbab`. El propietario aprobó el escritorio y pidió una confirmación previa a cada venta nueva y que los iconos y textos de pago quedaran dentro de los botones en móvil.

El POS valida antes de abrir un `dialog` nativo. Vuelve a comprobar los datos al confirmar y genera o recupera la clave mediante el flujo financiero existente. El fiado usa ese mismo diálogo con los datos y verificaciones de crédito que ya tenía. Mientras se procesa el POST, el diálogo anuncia el estado y bloquea la confirmación adicional y el cierre. Cancelar conserva el borrador, el foco y el resumen. «Reintentar registro» conserva la clave y el cuerpo originales. A 950 × 510 el aviso de resultado se coloca debajo del formulario para que el botón quede visible incluso después de registrar.

| Evidencia del ajuste | Captura |
| --- | --- |
| Confirmación centrada en escritorio | [Venta rápida](stk_10g_capturas/13-confirmacion-rapida.webp) · [Venta detallada](stk_10g_capturas/14-confirmacion-detallada.webp) |
| Métodos y datos del diálogo | [Tarjeta](stk_10g_capturas/15-confirmacion-tarjeta.webp) · [Efectivo con vuelto](stk_10g_capturas/16-confirmacion-efectivo-vuelto.webp) · [Fiado](stk_10g_capturas/17-confirmacion-fiado.webp) |
| Tema oscuro y móvil | [Tema oscuro](stk_10g_capturas/18-confirmacion-oscura.webp) · [Confirmación en móvil](stk_10g_capturas/19-confirmacion-movil.webp) · [Cuadrícula de pago en móvil](stk_10g_capturas/22-metodos-movil.webp) |
| 950 × 510 con venta rápida | [Antes de vender](stk_10g_capturas/20-950x510-antes.webp) · [Después, con el resumen actualizado](stk_10g_capturas/21-950x510-despues.webp) |

El ajuste se concentra en `static/js/{punto-venta,pos-fiado}.js`, `static/css/punto-venta.css` y `templates/inventario/punto_venta.html`. Las pruebas de navegador del POS, Caja, sesiones, correos y soporte recorren la confirmación en los casos que registran una venta nueva.

### Regresiones del ajuste final

| Suite | Resultado |
| --- | --- |
| SQLite | 610 aprobadas y 21 omitidas. Las omisiones requieren conexiones o bloqueos de PostgreSQL. |
| PostgreSQL 15.20 | 630 aprobadas y 1 omitida. El caso omitido comprueba un bloqueo específico de SQLite. La eliminación de la base temporal terminó sin el aviso de conexiones abiertas de la primera publicación. |
| Apps Script simulado | 13 aprobadas. |
| Django check, migraciones, Flake8, Black, sintaxis JavaScript y `git diff --check` | Comprobaciones aprobadas. Cero migraciones. |

La matriz Playwright comprobó cero POST y cero ventas al abrir o cancelar. Confirmar con doble clic produjo un solo POST y una sola venta. Probó el rechazo por cambio de precio, el cambio de caja con el diálogo abierto, la conservación de cliente, carrito y foco, el fallo posterior de lectura, el reintento con el mismo cuerpo y clave y la invalidación de sesión entre pestañas. Revisó los límites reales del texto e iconos de pago a 320, 360, 390, 414, 768, 950 × 510, 1024, 1366 y 1920 px. Las pruebas incluyeron texto ampliado, controles por permiso, cambio de orientación y reducción del área visible. La emulación de iPhone usa WebKit en Linux. El teclado nativo en un teléfono físico queda fuera de esa emulación.

- La matriz del POS con Django real aprobó en Chromium, Edge, Firefox y WebKit. Android se emuló con Chromium y Edge. El iPhone 13 se emuló con WebKit. Se verificaron la visibilidad del botón antes y después de una venta a 950 × 510 y la geometría del diálogo al rotar.
- El recorrido anterior del POS aprobó sus 17 escenarios y terminó su medición tras inicializarla en un contexto limpio. Los recorridos con navegador de comprobantes por correo, soporte y estabilidad de sesión con Gunicorn también aprobaron.
- El recorrido de Caja y fiados aprobó sus 18 escenarios, incluido el rechazo del servidor ante un borrador de una caja anterior. Se actualizaron los selectores del carrito, el ingreso con sesión ya compartida y la expectativa de marca del correo en ese guion.
- El ciclo normal de sesión de STK-10E4D aprobó en escritorio y Android con ambos perfiles. La prueba histórica de retiro del trabajador de STK-10E4D volvió a presentar dos fallos intermitentes al comprobar su respuesta de activación. El escenario de retiro dirigido al commit de referencia aprobó en esta ronda. La primera publicación ya documentó la intermitencia y su reproducción en la base de la etapa.

## Auditoría inicial

| Área | Hallazgo en la base |
| --- | --- |
| Modelos, Caja y acceso | `Venta.sesion_caja` tiene un índice de FK. `SesionCaja` tiene propietario y una restricción parcial para una sola sesión abierta por propietario. El historial administrativo tiene alcance más amplio que el de la caja propia. |
| Registro y recuperación | `registrar_venta()` usa transacción, bloqueo financiero e idempotencia. El POST devuelve `201` al crear y `200` al recuperar, con el identificador y la sesión de la venta. El POS ya tenía confirmación visual, revisión del borrador al cambiar de caja y consulta de estado de Caja. |
| Historial, anulación, fiados y limpieza | `resumir_ventas()` agrega vigentes, anuladas y métodos con enteros. Registro, anulación y limpieza invalidan la versión de Caja junto a la operación. Movimientos y abonos también pueden cambiar la versión de Caja. |
| Sesión y navegación | La sesión compartida comprueba cuenta y arranque y protege el documento cuando cambia la identidad. La consulta operativa contextual y la protección de borrador ya se usan desde el POS. |
| Diseño | La venta rápida limitaba `.pos` a 36 rem; el espacio circundante permitía ubicar el resumen al lado del formulario. La venta detallada usa una distribución adaptable al espacio, a la navegación y al tamaño de texto. |

El [contrato y procedimiento de aceptación](../funcionalidades/STK_10G_RESUMEN_VENTAS_POS.md) describen la definición financiera, la coherencia, los permisos, el flujo y los estados del panel.

## Pruebas de la primera publicación

| Verificación | Resultado |
| --- | --- |
| Django con SQLite | 610 aprobadas, 21 omitidas. Las omisiones requieren conexiones o bloqueos de PostgreSQL e incluyen cuatro casos nuevos de STK-10G. |
| Django con PostgreSQL 15.20 | 630 aprobadas, 1 omitida. El caso omitido prueba el bloqueo temporal de SQLite. La suite avisó que dos conexiones seguían abiertas al eliminar la base descartable de pytest. |
| Apps Script simulado | 13 aprobadas. |
| Django check y verificación de migraciones | Sin incidencias y sin cambios de modelos pendientes. |
| Flake8 y Black | Validación del repositorio aprobada mediante `scripts/check_lint.py`. |
| Sintaxis JavaScript y `git diff --check` | Aprobadas. |

Las pruebas de PostgreSQL intercalan confirmaciones de venta, anulaciones y cambios de caja entre la agregación y las ventas recientes. También registran dos ventas distintas en la misma caja, otra venta en caja ajena y una recuperación concurrente con la misma clave. Verifican coherencia de versión, aislamiento y ausencia de duplicados.

El recorrido Playwright usa Django real y SQLite desechable. Cubre administrador y vendedor, temas claro y oscuro, escritorio y tamaños de 320, 390, 768, 950 × 510, 1024, 1366 y 1920 px. Incluye venta rápida y detallada consecutivas, fiado, confirmación por Ctrl+Enter, foco, historial contextual con borrador, notificaciones, cancelación de una lectura antigua, error temporal sin repetir el POST, recuperación de un resultado incierto, anulación, cambios de caja y cierre de sesión entre pestañas. Se probó recarga normal y recarga sin caché en Chromium y Edge, además de Atrás y Adelante.

- El recorrido nuevo aprobó en Chromium 156, Edge 142, Firefox 159 y WebKit. Chromium y Edge incluyeron emulación táctil de Android. Firefox se ejecutó con un perfil temporal y tamaños adaptables. WebKit incluyó emulación de iPhone 13 en Linux. La validación móvil se hizo con dispositivos emulados.
- El recorrido de navegación de STK-10E4D en Chromium aprobó sus cuatro combinaciones de administrador y vendedor en escritorio y Android. El ciclo de sesión, red, recarga, navegación y logout también aprobó para los dos perfiles. La prueba separada de retiro de trabajadores históricos mostró resultados intermitentes en el entorno local. El contraste focalizado en Android reprodujo las aserciones del trabajador anterior en el commit base. El código de retiro y los trabajadores existentes se conservaron.
- El recorrido anterior de POS aprobó sus 17 escenarios funcionales en Chromium. Su fase posterior de medición agotó la espera del formulario de ingreso al reutilizar una sesión ya autenticada. La ejecución contra el commit base reprodujo el mismo resultado. Las mediciones de STK-10G se realizaron de forma independiente.

Para reproducir el recorrido nuevo con Playwright instalado, ejecutar `STOCKEX_MOTORES=chromium,firefox,webkit,edge node tests/browser/resumen-caja-pos.mjs`. El script inicia su propia aplicación Django y prepara una SQLite desechable por motor. `CHROMIUM_PATH` y `EDGE_PATH` permiten seleccionar binarios locales. `STOCKEX_CAPTURAS` guarda las capturas del recorrido Chromium.

## Rendimiento local

Medición con el cliente de pruebas de Django contra SQLite de archivo y PostgreSQL 15.20 en un contenedor desechable. Cada punto tiene 50 operaciones medidas tras cinco de calentamiento. Los milisegundos incluyen autenticación, aplicación y base de datos. Las mediciones base y nueva versión se hicieron en bases desechables independientes, durante una sesión con carga variable por otras pruebas. El POST conserva el mismo código de registro y se mide por separado del refresco posterior. Los tiempos son locales.

| Motor | Registro base p50 / p95 | Registro STK-10G p50 / p95 | Confirmadas |
| --- | ---: | ---: | ---: |
| SQLite | 27,59 / 71,21 ms | 36,37 / 81,73 ms | 50/50 en cada versión |
| PostgreSQL | 86,02 / 169,95 ms | 106,33 / 230,05 ms | 50/50 en cada versión |

| Ventas sintéticas en caja | Tamaño JSON | SQLite p50 / p95 | PostgreSQL p50 / p95 |
| ---: | ---: | ---: | ---: |
| 100 | 1.006 bytes | 50,61 / 84,30 ms | 45,40 / 137,21 ms |
| 1.000 | 1.022 bytes | 50,28 / 109,67 ms | 26,90 / 70,69 ms |
| 10.000 | 1.038 bytes | 100,15 / 206,83 ms | 106,31 / 209,26 ms |

- Carga del POS con caja abierta. De 3 a 6 consultas totales en el escenario autenticado medido. Las consultas propias de Caja y ventas pasan de 1 a 4. El HTML trae el resumen en la primera navegación.
- Refresco. 6 consultas totales en el escenario medido. Las 4 propias de datos son una para caja y versión, una agregación, una lectura de cinco filas y otra para comprobar caja y versión. El cuarto SELECT permite detectar cambios confirmados sin bloquear escrituras. Reintentar la lectura una vez puede llevar el total de consultas propias hasta 8. El estado de caja cerrada usa una sola consulta de datos.
- Concurrencia local con 10.000 ventas iniciales. En cada motor, las 30 altas devolvieron `201`; hubo 54 lecturas `200` y 6 `503` al competir con escrituras. Los dos acumulados finales conciliaron con 10.030 ventas y $12.145.000. Las lecturas exitosas concurrentes tuvieron p50/p95 de 164,00/275,23 ms en SQLite y 93,88/338,09 ms en PostgreSQL.
- Ordenación. SQLite usó el índice de `sesion_caja_id` y una ordenación temporal. PostgreSQL eligió `venta_fecha_id_desc_idx` para las cinco recientes en las muestras de 1.000 y 10.000. Los planes y el tamaño de respuesta permitieron conservar los índices actuales.

## Capturas sintéticas

| Estado | Evidencia |
| --- | --- |
| Base antes del cambio | [00 · POS base](stk_10g_capturas/00-antes.webp) |
| Escritorio | [01 · Venta rápida](stk_10g_capturas/01-venta-rapida-escritorio.webp) · [02 · Venta detallada](stk_10g_capturas/02-venta-detallada-escritorio.webp) |
| Operaciones | [03 · Recién confirmada](stk_10g_capturas/03-venta-confirmada.webp) · [04 · Últimas cinco](stk_10g_capturas/04-ultimas-cinco-ventas.webp) · [05 · Anulada](stk_10g_capturas/05-venta-anulada.webp) |
| Caja y red | [06 · Cerrada](stk_10g_capturas/06-caja-cerrada.webp) · [07 · Sin ventas](stk_10g_capturas/07-caja-sin-ventas.webp) · [08 · Datos desactualizados](stk_10g_capturas/08-resumen-desactualizado.webp) |
| Tema y tamaños | [09 · Oscuro](stk_10g_capturas/09-tema-oscuro.webp) · [10 · Móvil plegado](stk_10g_capturas/10-movil-plegado.webp) · [11 · Móvil desplegado](stk_10g_capturas/11-movil-desplegado.webp) · [12 · 950 × 510](stk_10g_capturas/12-950x510.webp) |

## Archivos por recorrido

- Lectura autorizada en `inventario/resumen_caja_pos.py`, `inventario/views_pos.py`, `inventario/urls.py` e `inventario/sesion_web.py`.
- Panel y ayuda en `templates/inventario/punto_venta.html`, `templates/inventario/fragmentos/{resumen_caja_pos,metodo_resumen_pos}.html` y `static/css/punto-venta.css`.
- Actualización de POS y señales en `static/js/{resumen-caja-pos,punto-venta,cambios-ventas-caja,sesion-web,caja,anulacion-venta}.js`, con las referencias actualizadas en las plantillas de sesión, Caja y detalle de venta.
- Cobertura automatizada en `tests/test_resumen_caja_pos.py` y `tests/browser/resumen-caja-pos.mjs`.
- El cambio no requiere migraciones.

## Propuesta de PR

**STK-10G — Resumen de caja y confirmación de ventas en el POS**

Incorpora el resumen de ventas de la caja activa propia y la confirmación explícita de cada venta nueva. Presenta total, forma de pago y detalles de efectivo o fiado según corresponda. Conserva el borrador al cancelar, la clave original al recuperar y el diseño aprobado de escritorio. Ajusta la cuadrícula de cobro en móvil y verifica que Registrar venta quede visible a 950 × 510. Incluye pruebas de aislamiento, concurrencia, accesibilidad y capturas con datos sintéticos.
