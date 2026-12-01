# STK-08 · Correos automáticos de cierres de caja

## Arquitectura

STOCKEX registra un envío por destinatario autorizado al confirmar el cierre. Guarda la sesión y los destinatarios en la misma transacción que la instantánea financiera. Si falla la escritura de la outbox, devuelve `503 correo_no_registrado`, mantiene la caja abierta y permite repetir la solicitud original con la misma clave. El reintento de un cierre confirmado devuelve su resultado sin generar más correos. Con la función desactivada no se escribe en la outbox.

Un disparador instalable de Google Apps Script consulta trabajos por HTTPS y usa `MailApp` con la cuenta propietaria. Django renderiza el correo al reservarlo, después de que la transacción financiera haya terminado. Los tres endpoints de integración operan sobre la outbox y el registro temporal de nonces. Ninguno toma `BloqueoCaja`. La confirmación de Caja hace cero solicitudes al proveedor. Si Apps Script o Gmail están indisponibles, las operaciones financieras continúan.

Los reportes heredados tienen una tarea Celery que simula el reporte, recibe una dirección como argumento, registra el destino y usa el backend de consola configurado en Django. La configuración SMTP está comentada. Redis es opcional para caché y actúa como broker de Celery en la configuración heredada. Los horarios de reportes no aportan una outbox de cierres ni un procesador persistente compatible con el despliegue gratuito.

### Proveedor y límites

- **Apps Script y Gmail.** Una cuenta Gmail de consumo tiene 100 destinatarios diarios en Apps Script, 20.000 peticiones diarias de Url Fetch, 90 minutos diarios de disparadores y 6 minutos por ejecución. Google Workspace publica 1.500 destinatarios diarios, 100.000 peticiones y 6 horas diarias de disparadores, con restricciones adicionales en cuentas de prueba. Las cuotas son por usuario, se reinician 24 horas después de la primera solicitud y pueden cambiar. Gmail también publica límites propios para cuentas de consumo, incluidos más de 500 envíos en un día. Para este flujo rige primero el límite de Apps Script o cualquier cuota previa de la cuenta. Se contabiliza un destinatario por trabajo y se consulta el saldo antes de cada envío. [Cuotas de Apps Script](https://developers.google.com/apps-script/guides/services/quotas), [Límites de Gmail](https://support.google.com/mail/answer/22839), [MailApp](https://developers.google.com/apps-script/reference/mail/mail-app)
- **Render Free.** El servicio web se suspende tras 15 minutos sin tráfico entrante. La siguiente solicitud lo despierta y el arranque tarda aproximadamente un minuto. Hay 750 horas de instancia gratuitas por espacio de trabajo al mes, disco efímero y otros límites de uso. Render recomienda reservar el plan gratuito para pruebas y proyectos personales. La outbox de producción debe residir en PostgreSQL persistente. Render Cron tiene un cargo mínimo de USD 1 al mes por trabajo y los workers no tienen instancia gratuita. [Instancias gratuitas de Render](https://render.com/docs/free), [Render Cron](https://render.com/docs/cronjobs)
- **Supabase Free.** Incluye hasta dos proyectos activos, 500 MB de base de datos por proyecto y pausa tras una semana de inactividad. Un proyecto realmente pausado requiere restauración desde Supabase. Verificar en STK-11 la conectividad de Render, TLS y el pooler en modo sesión para IPv4 si hace falta, y definir respaldos externos. [Planes de Supabase](https://supabase.com/pricing), [Conexiones PostgreSQL](https://supabase.com/docs/guides/database/connecting-to-postgres), [Respaldos](https://supabase.com/docs/guides/platform/backups)
- **Alternativa compatible.** Si no se dispone de disparadores de Google, un workflow programado de GitHub Actions puede actuar como cliente de las mismas rutas desde un repositorio operativo con minutos incluidos. El cliente tendría que conservar su propio registro durable antes y después de invocar un proveedor con cuota gratuita y respetar los mismos estados. Sus ejecuciones pueden retrasarse y su mínimo es cinco minutos. Los horarios en repositorios públicos se desactivan tras 60 días sin actividad. Apps Script reduce las dependencias de esta instalación y conserva su diario en Script Properties. [Eventos programados de GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), [Facturación de GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions)

El disparador operativo se ejecuta cada 15 minutos (intervalo versionado en STK-10E4) y procesa hasta tres destinatarios por pasada de forma predeterminada. Con cola corta y servicios disponibles, la espera suele caber en un intervalo más el arranque de Render, aproximadamente 0–17 minutos. Es una estimación operativa. Un arranque frío, una cola acumulada, la cuota, una suspensión prolongada o la programación del disparador pueden extenderla. La instalación predeterminada puede procesar hasta 288 trabajos en 96 pasadas diarias en condiciones ideales. Una cuenta de consumo limita los destinatarios efectivos a 100 al día y la cuota de ejecución puede reducirlos más.

Si una reserva o la conciliación del diario recibe una respuesta de arranque, un gateway transitorio o un timeout, el script admite una repetición por ejecución, con firma nueva. Deja transcurrir hasta 65 segundos desde el primer intento y cada HTTP tiene un timeout de 85 segundos. El script deja de iniciar envíos al aproximarse a cuatro minutos. Si el servicio sigue suspendido se reanuda en una pasada futura. La respuesta de autorización de envío se usa una sola vez, sin repetir esa solicitud automáticamente. [Disparadores instalables](https://developers.google.com/apps-script/guides/triggers/installable), [Intervalos admitidos](https://developers.google.com/apps-script/reference/script/clock-trigger-builder), [Url Fetch](https://developers.google.com/apps-script/reference/url-fetch/url-fetch-app)

## Mensaje y conservación histórica

El asunto usa `[STOCKEX] Cierre de caja #ID - DD/MM/YYYY`. El HTML tiene estilos en línea y tablas aptas para clientes de correo. El correo también incluye texto plano y la referencia única de envío. Se toman apertura, cierre, conteo y observaciones de la sesión confirmada y los nombres de sus responsables y del comercio que quedaron fijados en la outbox. Los valores financieros proceden de la instantánea original. La plantilla usa CLP entero, fechas completas y desplazamiento horario de `America/Santiago`. Una jornada puede cruzar medianoche.

El total vendido excluye abonos y anulaciones. La recepción separa ventas directas y abonos por método. Los fiados figuran en las ventas y los abonos en el dinero recibido. La conciliación presenta lo esperado, lo contado y la diferencia registrada. Los agregados ausentes de fiados, abonos y recepción en las instantáneas previas a STK-07A se muestran como **Sin información histórica**. Los importes que sí existen se conservan. Se incluyen los agregados de caja y las observaciones operativas. Mantén las observaciones libres de datos personales de clientes. El correo carece de adjuntos, datos individuales de deuda, imágenes externas, JavaScript y fuentes remotas.

STK-10E3 mejora la lectura móvil y amplía la cobertura de datos históricos parciales. La evaluación de la frecuencia del disparador considera la cola compartida con STK-10E2. [Resumen actualizado y capacidad](STK_10E3_CORREOS_CIERRE_CAJA.md)

## Estados y recuperación

La outbox conserva UUID, sesión, destinatario, comercio y responsables, estado, creación, contador, último intento, próximo intento, confirmación y código de error sanitizado. La restricción única por sesión y destinatario normalizado, el cierre idempotente y las actualizaciones condicionales de reserva funcionan en PostgreSQL y SQLite. Las interfaces carecen de una operación de borrado. La lista de destinos se verifica nuevamente al reservar y al autorizar, para impedir envíos a direcciones revocadas antes de autorizar.

| Estado | Uso |
| --- | --- |
| Pendiente | El cierre está confirmado y el trabajo espera su primera reserva o una recuperación autorizada. |
| En procesamiento | Un procesador posee un UUID de reserva temporal. Solo el titular puede obtener la autorización de envío una vez. |
| Enviado | Gmail retornó de la llamada de envío o un Administrador registró evidencia de envío. La fecha es la confirmación en STOCKEX. La recepción en bandeja y la lectura dependen del proveedor y destinatario. |
| Fallido · reintento programado | Hay evidencia de que el procesador aún no invocó Gmail. Se respeta el próximo intento permitido. |
| Fallido | Se agotó el presupuesto, se revocó el destino o se detectó un problema de contenido previo al envío. Un Administrador puede programar un solo intento adicional desde el mismo registro, con autorización vigente y causa resuelta. |
| Requiere revisión | Gmail pudo haber enviado el mensaje. El trabajo sale de la cola automática. El Administrador puede registrar como enviado solo con evidencia positiva de la misma referencia. |

La reserva dura 600 segundos de forma predeterminada. Una reserva expirada sin autorización vuelve a ser elegible según la demora base si aún tiene intentos. La expiración posterior a la autorización produce un resultado incierto. Django admite la confirmación tardía con la misma reserva mientras no haya otro resultado incompatible. Una confirmación externa repetida con firma nueva es idempotente para la misma reserva. SQLite puede devolver `503` en una colisión de escritura breve. La pasada siguiente puede volver a consultar.

Django asigna cinco intentos automáticos por envío en la configuración inicial. Los fallos confirmados previos al envío esperan 30, 60 y 120 minutos, y así sucesivamente hasta el presupuesto del envío, con un máximo de 24 horas de espera por fallo. La cuota agotada tiene una espera mínima de 60 minutos y detiene el lote. Una excepción en `MailApp.sendEmail` deja el resultado incierto, incluso si el texto de Google menciona una cuota o un timeout.

Apps Script mantiene un diario de una sola operación, con UUID de envío, UUID de reserva y fase, bajo un candado del proyecto. Escribe `reservado` antes de pedir autorización y `invocando` antes de llamar a Gmail. Si se pierde una respuesta de autorización y el diario sigue en `reservado`, puede informar `sin_envio` porque la llamada a Gmail aún no ocurrió. Si Gmail retorna, persiste `enviado` antes de confirmar en Django. Un fallo posterior permite repetir solo la confirmación. Si la ejecución termina entre la escritura de `invocando` y la persistencia del resultado, el diario informa incertidumbre. La recuperación usa el diario antes de tomar otro trabajo. MailApp no ofrece una clave de deduplicación ni consulta de mensajes. Por ello no hay garantía de entrega exactamente una vez. La referencia en el correo permite verificar evidencia con el destinatario antes de conciliar. [MailApp](https://developers.google.com/apps-script/reference/mail/mail-app), [Script Properties](https://developers.google.com/apps-script/guides/properties), [LockService](https://developers.google.com/apps-script/reference/lock/lock-service)

## Contratos y permisos

Los endpoints de integración son POST con JSON UTF-8 de hasta 4 KiB, sin parámetros de consulta, bajo `/integraciones/correos-cierre/v1/`.

| Operación | Cuerpo y respuesta |
| --- | --- |
| `reservar/` | `{}`. HTTP 200 con `id`, `reserva`, `destinatario`, `asunto`, `texto`, `html` o 204 sin trabajos. |
| `iniciar/` | `id` y `reserva` UUID v4. HTTP 204 concede la autorización una sola vez mientras la reserva y el destino sean válidos. |
| `confirmar/` | `id`, `reserva` y `resultado`. Código `enviado`, `proveedor`, `cuota`, `previo` o `sin_envio`. HTTP 204 registra una transición válida o repite la misma confirmación. |

La firma HMAC-SHA256 cubre `POST\n<RUTA>\n<TIMESTAMP>\n<NONCE>\n<CUERPO>`, concatenado con saltos de línea LF y codificado en UTF-8. La clave se interpreta como los 64 bytes ASCII de su representación hexadecimal. Envía la firma hexadecimal minúscula en `X-Stockex-Signature`, la hora Unix en segundos en `X-Stockex-Timestamp` y el UUID v4 minúsculo en `X-Stockex-Nonce`. Django exige HTTPS y compara en tiempo constante. La hora debe diferir menos de cinco minutos y cada nonce se consume en la base de datos. La reserva purga los nonces vencidos. El secreto permanece en variables de entorno y Script Properties. Los errores devuelven códigos fijos, sin cuerpo financiero ni errores crudos del proveedor en los logs. HTTP 401 indica firma inválida, 409 una solicitud repetida, una reserva incompatible o un contenido inválido, y 404 la integración deshabilitada.

`GET /caja/historial/<sesion>/` muestra el estado solo con `inventario.consultar_cierres_caja` e `inventario.consultar_correo_cierre`. `POST /caja/historial/<sesion>/correo/<uuid>/recuperar/` exige además `inventario.recuperar_correo_cierre`, sesión, CSRF y un formulario URL-encoded. Admite `accion=reintentar` o `accion=conciliar&evidencia=confirmada`, devuelve 303 al detalle o 409 si cambió el estado. Los dos permisos nuevos se asignan al grupo Administrador. El Vendedor conserva sus permisos. El detalle usa `no-store` y muestra información al cargar la vista o tras una acción manual.

## Configuración y reversión

Las variables `CIERRE_CORREO_HABILITADO`, `CIERRE_CORREO_DESTINATARIOS`, `CIERRE_CORREO_COMERCIO`, `CIERRE_CORREO_PROVEEDOR`, `CIERRE_CORREO_SECRETO`, `CIERRE_CORREO_MAX_INTENTOS`, `CIERRE_CORREO_RESERVA_SEGUNDOS`, `CIERRE_CORREO_REINTENTO_MINUTOS` y `CIERRE_CORREO_PROXY_HTTPS` se describen en [.env.example](../../.env.example). El arranque valida la configuración activa. Se admite `apps_script`, hasta diez direcciones autorizadas separadas por comas, un secreto aleatorio de 32 bytes representado por 64 caracteres hexadecimales minúsculos, de 1 a 10 intentos automáticos, reserva de 120 a 3.600 segundos y demora base de 15 a 1.440 minutos. Habilita la lectura de `X-Forwarded-Proto` solamente si el proxy confiable sobrescribe ese encabezado. Confirma la configuración del proxy y del dominio HTTPS en STK-11/STK-12. [Documentación de Django sobre el proxy](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header)

La migración `0024_correos_cierre_caja` parte de `0023`. Crea las tablas de envío y nonces y asigna los permisos. Conserva las tablas, registros, claves e instantáneas financieras previas y no programa envíos retroactivos. Revertir con `python manage.py migrate inventario 0023` es seguro con la outbox vacía y sin nonces vigentes. Si existen envíos o nonces activos, se impide la reversión. Para revertir una instalación en uso, desactiva el disparador y la integración, conserva `0024` y el diario, y registra o recupera los resultados pendientes antes de retomar el procesador.

La activación coordinada de STK-11B incluye la cuenta remitente, el secreto, los destinatarios aprobados, el dominio HTTPS y el disparador. [Guía para el propietario](../despliegue/GUIA_ACTIVACION_CORREOS.md) · [Código y pruebas de Apps Script](../../integraciones/google-apps-script/README.md)

## Verificación y rendimiento

- SQLite en memoria compartida y en archivo. 327 aprobadas y 6 omitidas específicas de PostgreSQL en cada modo.
- PostgreSQL 15.18. 332 aprobadas y 1 omitida específica de SQLite.
- La prueba de concurrencia usa conexiones independientes y mantiene un proveedor simulado esperando tras la autorización. Abre otra sesión y completa una venta antes de liberar al proveedor.
- Ocho pruebas de Apps Script con servicios simulados. Incluyen fallo previo al envío, cuota, arranque frío, pérdida de confirmación y recuperación del diario sin invocar MailApp dos veces.
- Chromium 156.0.8078.79 con Django real y SQLite temporal. El recorrido verifica estados, autorización, CSRF, conciliación y reintento desde la vista de cierre con JavaScript desactivado. La plantilla se abrió a 390 y 620 px con datos sintéticos.
- `pip check`, `manage.py check`, `makemigrations --check --dry-run` y `scripts/check_lint.py`.

Medición local con el cliente de Django y bases temporales. Se comparó con `bdaf350c589471b519022fafe293cb902597b5f1` en el mismo entorno. Se realizaron cinco calentamientos y 30 muestras por escenario y motor. Cada cierre tenía 100 ventas, incluidas una fiada y cuatro anuladas, y 25 abonos sintéticos. Se usaron un destinatario y ventanas de ejecución sin las suites en paralelo. Los tiempos se expresan en milisegundos, p50 / p95 por operación. SQL incluye middleware y transacciones. HTTP cuenta peticiones de aplicación y excluye estáticos y latencia de red.

| Operación | SQLite archivo | PostgreSQL 15 | SQL | HTTP |
| --- | ---: | ---: | ---: | ---: |
| Cierre deshabilitado | 8,81 / 12,19 → 8,01 / 9,33 | 9,04 / 10,79 → 9,34 / 9,97 | 10 | 1 |
| Detalle sin envío | 2,96 / 3,22 → 3,49 / 3,79 | 3,75 / 4,25 → 4,94 / 5,12 | 3 → 4 | 1 |
| Cierre con outbox | 8,51 / 9,07 | 10,17 / 12,45 | 11 | 1 |
| Detalle con estado | 3,71 / 4,06 | 5,60 / 10,89 | 4 | 1 |
| Plantilla HTML y texto | 0,40 / 0,47 | 0,42 / 0,65 | 0 | 0 |
| Reserva con plantilla | 6,21 / 6,76 | 7,05 / 9,24 | 14 | 1 |
| Autorización de envío | 3,05 / 3,62 | 2,37 / 3,72 | 5 | 1 |
| Confirmación de envío | 3,71 / 4,22 | 3,40 / 4,06 | 6 | 1 |

El cierre con correo añade una sentencia de inserción por lote de destinatarios. Con un destinatario, la mediana frente al cierre deshabilitado aumentó 0,50 ms en SQLite y 0,83 ms en PostgreSQL. La visita al detalle con permiso añade una consulta. El render de ambas versiones no consulta la base y cada envío normal requiere tres solicitudes de Apps Script. Una pasada puede incluir además una consulta que devuelve la cola vacía.

| Regresión medida | SQLite STK-07B → STK-08 | PostgreSQL STK-07B → STK-08 | SQL | HTTP |
| --- | ---: | ---: | ---: | ---: |
| Venta directa rápida | 4,54 / 6,37 → 4,41 / 4,80 | 5,84 / 6,46 → 6,21 / 7,18 | 12 | 1 |
| Venta directa detallada | 5,16 / 6,76 → 5,24 / 6,76 | 7,14 / 8,06 → 7,98 / 9,06 | 14 | 1 |
| Fiado rápido | 9,45 / 10,37 → 9,55 / 11,02 | 11,01 / 15,81 → 10,80 / 12,33 | 13 | 1 |
| Fiado detallado | 10,47 / 11,34 → 10,44 / 11,41 | 12,15 / 13,90 → 13,34 / 21,25 | 15 | 1 |
| Abono | 6,89 / 8,69 → 6,61 / 7,20 | 7,68 / 10,36 → 8,63 / 8,97 | 11 | 1 |

Las escrituras de venta, fiado y abono conservaron el número de consultas SQL y solicitudes HTTP. La mayor variación de mediana fue de 1,19 ms en el fiado detallado de PostgreSQL, cuyo p95 también mostró la mayor dispersión de esta muestra. El perfil es local y no mide latencia de Render, Supabase ni Gmail.
