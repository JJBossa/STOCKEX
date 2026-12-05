# STK-10H — Progreso y evidencia

## Preparación y reproducción

La rama `fix/stk-10h-simplificacion-experiencia-operativa` parte de `2a834b5068966ef552b0f44ac50f40b9686cfe05`, verificado contra `origin/main`. La skill de inicio de STOCKEX no estaba disponible en el entorno. Se usaron las convenciones, las pruebas y los componentes de STOCKEX.

En el código base, abrir un aviso de soporte conservaba ambos avisos sin leer. Mi caja mostraba los formularios de movimientos y cierre durante toda la sesión. Tras una escritura, la interfaz ya intentaba consultar la caja. Cuando había permiso para consultar el historial, la confirmación de cierre llevaba directamente al comprobante. Se reprodujo también el cierre de vendedor con una respuesta 503 en la lectura posterior. Esa versión confirmaba el cierre, conservaba el encabezado Caja abierta y pedía pulsar Actualizar.

## Cambios

- Marcado al cargar una notificación autorizada. El GET de destino comprueba que haya contenido autorizado y el navegador usa el POST individual existente. Se conserva el marcado manual y la consulta del mensaje si no hay destino válido.
- Mi caja muestra los dos importes prioritarios, ventas por método de pago y acciones. El resto de las cifras y tablas queda en los detalles desplegables.
- Apertura, ingresos y retiros tienen un diálogo de revisión y envío. El cierre separa el conteo y la confirmación definitiva, con nueva revisión cuando cambia la huella.
- Una respuesta de cierre válida muestra una confirmación y actualiza el estado local. La consulta autorizada posterior puede recuperar una sesión nueva, y un fallo de esa consulta ofrece reintentar la lectura.
- Se reutilizan la validación numérica del POS, los diálogos compartidos y la invalidación entre pestañas. Los contratos financieros mantienen sus validaciones y la misma recuperación de operaciones pendientes.

## Pruebas

| Verificación | Resultado |
| --- | --- |
| SQLite | 613 aprobadas y 21 omitidas. Los casos omitidos requieren PostgreSQL. |
| PostgreSQL 15.20 | 633 aprobadas y 1 omitida. El caso omitido comprueba un bloqueo específico de SQLite. |
| Apps Script simulado | 13 aprobadas, incluido el disparador de 15 minutos. |
| Regresión de caja y POS en Chromium | 18 recorridos de caja, ventas, fiados, recuperaciones idempotentes, comprobantes y correo de cierre, más la matriz STK-10G del POS. |
| Django | Comprobación sin problemas. Verificación de migraciones sin cambios. |
| Flake8 y Black | Pasaron según la línea base del repositorio. Las entradas retiradas corresponden al archivo de notificaciones. |
| JavaScript y Git | Sintaxis y validación de espacios en el diff aprobadas. |

Playwright ejecutó la matriz con Chromium 156, Firefox 159 y WebKit 27.2. Se probaron 320, 390, 768, 950 × 510, 1366 y 1920 px, los dos temas, texto al 125 %, foco dentro del diálogo y navegación por teclado. Se usaron perfiles de Android e iPhone emulados. Los recorridos del POS y de la caja también comprobaron la sesión compartida y que los borradores se conservan al abrir consultas. Los tres motores reprodujeron un cierre con una diferencia de $9.007.199.254.740.993 y conservaron el importe exacto. WebKit emitió avisos de escritura en la caché del entorno durante la validación.

Los recorridos de navegador usan Django y bases SQLite desechables. El recorrido financiero extendido simula respuestas perdidas, reusa la misma clave y el mismo cuerpo, comprueba las diferencias y los cambios concurrentes y verifica el correo automático con un cliente simulado. Las capturas y los datos de pruebas son sintéticos.

`node tests/browser/experiencia-operativa.mjs` ejecuta los recorridos de notificaciones, Mi caja, dimensiones de pantalla, temas, aumento de texto y permisos. El script usa Playwright en Chromium, Firefox y WebKit. `STOCKEX_MOTORES` limita los motores, `STOCKEX_CASOS` limita los recorridos y `STOCKEX_CAPTURAS` indica dónde escribir las imágenes de Chromium. `STOCKEX_SOLO_AUDITORIA=1` recorre las vistas de la auditoría visual. `STOCKEX_ANTES=1` y `STOCKEX_RAIZ` reproducen el aviso sin leer y capturan la versión base en otro checkout.

## Evidencia visual

| Recorrido | Imagen |
| --- | --- |
| Mi caja, versión base | [01 · Antes](stk_10h_capturas/01-mi-caja-antes.png) |
| Mi caja activa | [02 · Caja abierta](stk_10h_capturas/02-mi-caja-abierta.png) |
| Apertura | [03 · Abrir caja](stk_10h_capturas/03-abrir-caja.png) |
| Ingreso y retiro | [04 · Ingresar](stk_10h_capturas/04-ingresar-dinero.png) · [05 · Retirar](stk_10h_capturas/05-retirar-dinero.png) |
| Cierre cuadrado | [06 · Conteo](stk_10h_capturas/06-conteo-cuadrado.png) · [07 · Confirmación](stk_10h_capturas/07-confirmar-cierre.png) |
| Cierre con faltante | [08 · Diferencia](stk_10h_capturas/08-cierre-con-faltante.png) · [09 · Éxito con faltante](stk_10h_capturas/09-cierre-exitoso.png) |
| Campana, antes y después de abrir un aviso | [10 · Dos sin leer](stk_10h_capturas/10-campana-dos-sin-leer.png) · [11 · Una sin leer](stk_10h_capturas/11-campana-una-sin-leer.png) |
| Mi caja cerrada | [12 · Caja cerrada](stk_10h_capturas/12-mi-caja-cerrada.png) |
| Tema oscuro y vistas móviles | [13 · Apertura a 320 px y texto ampliado](stk_10h_capturas/13-apertura-movil-oscuro-texto-ampliado.png) · [14 · Mi caja en Android emulado](stk_10h_capturas/14-mi-caja-movil-oscuro.png) |

La [auditoría de usabilidad](STK_10H_AUDITORIA_USABILIDAD.md) registra hallazgos, prioridades y propuestas para los otros paneles. La validación móvil usa emulación. Queda pendiente el comportamiento del teclado y de los controles táctiles en teléfonos físicos.
