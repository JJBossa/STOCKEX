# STK-10E2 · Envío de documentos por correo

Base `0a2e1d6a58e6f446194b974f8c5da2c31b84fa54` de `origin/main`, con STK-10D1B incorporada.

## Recorrido de envío

Al guardar una cotización, su detalle ofrece **Enviar por correo**. Una venta confirmada ofrece **Enviar comprobante por correo** en el POS, en el detalle de Mis ventas y en el historial administrativo. La operación comercial termina antes de que aparezca la acción.

El formulario muestra el documento, el total y el archivo que se adjuntará. El correo de la ficha se propone cuando es válido y el usuario puede consultar esa ficha. La dirección se puede reemplazar para ese envío. Cambiarla en el formulario conserva el correo de la ficha. Django comprueba una única dirección, el acceso al documento, la sesión y CSRF. El navegador también valida el campo.

Después de solicitar un envío se abre su historial. Cada página presenta hasta 20 registros, con destinatario, solicitante, fecha y estado. **Cancelar** vuelve al detalle. Al recuperar una solicitud, el mismo identificador devuelve el registro original. Para enviar deliberadamente otra copia a la misma dirección, el envío previo debe estar resuelto y se debe marcar la confirmación correspondiente.

Las ventas anuladas admiten la consulta del historial de correo. Las solicitudes en cola para ellas se rechazan al reservar o al autorizar el envío. Si la anulación ocurre después de la autorización, una llamada que ya inició en MailApp puede terminar. La integración no puede retirar un mensaje del proveedor.

## Documentos

- **Cotización A4.** Usa el mismo generador disponible en el detalle. Toma número, emisión, vencimiento, comercio, cliente, cantidades, precios unitarios, subtotales, descuento y total de la cotización persistida. La nota se incluye como texto en el PDF. Los precios históricos provienen de las líneas guardadas.
- **Comprobante interno A4.** Comparte generador con el ticket A4 del detalle. Presenta La Previa, referencia, fecha y hora, medio de pago y total. Incorpora modalidad y responsable cuando están registrados, y muestra líneas, precios, descuento y efectivo recibido cuando corresponden. Las ventas rápidas sin productos conservan su total. Una venta a crédito se identifica como tal y el PDF describe la venta original. El documento es interno y carece de validez tributaria.

Los importes se presentan en CLP entero y las horas en `America/Santiago`. El mensaje de correo lleva identidad de STOCKEX y La Previa, asunto generado a partir del documento, referencia de envío y versiones de texto y HTML. El formulario acepta destinatario y confirmación, y el servidor genera el asunto, el cuerpo y el adjunto. El HTML usa estilos en línea y recursos propios del mensaje.

## Arquitectura y seguridad

Se amplía la outbox de STK-08, cuyo modelo histórico se llama `EnvioCierreCaja`. La reserva, el inicio, la confirmación, la firma HMAC y los nonces usan las mismas rutas. Con el cuerpo original `{}`, la reserva selecciona cierres. Un procesador habilitado anuncia `{"documentos": true}` y recibe un campo `archivo` solo cuando reserva un documento. Los cierres conservan la prioridad de la cola y los documentos se procesan por antigüedad.

El PDF se genera después de confirmar la operación comercial y se guarda en la base junto con la solicitud. El procesador lo recupera como Base64 y lo adjunta mediante `MailApp`. El límite es de 512 KiB y 300 líneas por documento. La respuesta de reserva de documentos tiene margen para los 699.052 caracteres del PDF codificado y hasta 64.000 caracteres de mensaje. Las solicitudes HMAC conservan el límite de 4 KiB. La base persistente permite reanudar tras un reinicio. El historial consulta los metadatos sin cargar los PDFs.

El envío identifica el registro con tipo, ID y número de documento. Esa referencia permite comprobar el documento original sin bloquear su gestión financiera. El procesador vuelve a comprobar existencia, vigencia, acceso y permisos del solicitante antes de autorizar MailApp. Para una venta, esa comprobación y el cambio de estado se hacen en una transacción breve. La llamada externa ocurre después de liberar los bloqueos.

| Permiso | Alcance |
| --- | --- |
| `inventario.solicitar_correo_documento` | Solicitar envíos de documentos visibles junto con el permiso de consulta de correo. |
| `inventario.consultar_correo_documento` | Abrir el formulario y consultar estados e historial. Requiere acceso al documento por las reglas de ventas o cotizaciones. |
| `inventario.recuperar_correo_documento` | Revisar resultados inciertos y programar un reintento seguro. Requiere permiso de consulta y acceso al documento. |

Vendedor recibe solicitar y consultar sobre sus documentos. Administrador recibe los tres permisos y conserva su ámbito de documentos autorizado. Prellenar la dirección requiere además `inventario.view_cliente`. La sesión web validada por STK-10D1B y CSRF protegen las acciones del navegador. El sello del formulario vincula su UUID con la cuenta y el documento durante 24 horas. Los PDF adjuntos viajan solo en la reserva autenticada por HTTPS y HMAC. En el historial se limita la lectura a documentos visibles y los registros técnicos usan códigos de error sin copiar destinatarios, adjuntos ni respuestas del proveedor.

## Estados y recuperación

| Estado | Significado operativo |
| --- | --- |
| Pendiente | La solicitud y el PDF se guardaron y esperan una reserva. |
| En procesamiento | El procesador tiene una reserva vigente. El historial puede mostrar que se está verificando el resultado. |
| Enviado | MailApp retornó o el administrador registró evidencia positiva de la referencia. La entrega, la recepción y la lectura se comprueban fuera de STOCKEX. |
| Fallido | El fallo anterior a la llamada permite un reintento diferido si queda presupuesto. Si se agotó, un administrador puede programar un intento adicional para un fallo seguro. |
| Requiere revisión | MailApp pudo haber enviado el mensaje. La operación queda fuera del reintento automático y solo se concilia con evidencia positiva. |

Un intento incierto mantiene la misma referencia. El diario compartido de Apps Script registra la fase antes de autorizar, antes de invocar MailApp y después de su retorno. Una confirmación perdida se repite sin invocar MailApp de nuevo. Si se pierde el resultado tras invocar MailApp, esa referencia requiere revisión. El mismo destinatario no puede recibir un nuevo envío del documento mientras haya otro pendiente o incierto.

## Cuotas y configuración futura

La aplicación admite hasta 40 solicitudes nuevas al día en toda la cola de documentos, 12 por solicitante y 4 por destinatario normalizado. Los límites usan el día de Chile y contadores persistentes. Una repetición idempotente o un rechazo no consume cupo. Apps Script comprueba un único saldo de MailApp para cierres, cotizaciones y ventas. La cola comparte el lote y las ventanas de reintento de STK-08. Con el lote predeterminado de tres trabajos y el disparador operativo cada 15 minutos, un envío con cola corta puede esperar hasta la siguiente pasada más el arranque del servicio. La cuota, la acumulación y los fallos pueden alargar el plazo. [STK-08](STK_08_CORREOS_AUTOMATICOS.md)

1. Aplicar la migración `0035_correo_documentos` sobre PostgreSQL persistente con `DOCUMENTOS_CORREO_HABILITADO=false`. La migración conserva los cierres y concede los permisos. La reversión queda protegida cuando hay registros de documentos.
2. Confirmar el origen HTTPS, proxy, secreto compartido de STK-08 y cuenta remitente. Configurar el mismo proyecto y disparador de Apps Script con el código actualizado. Mantener `STOCKEX_DOCUMENTOS=false` mientras se valida.
3. En la activación operativa autorizada, coordinar `DOCUMENTOS_CORREO_HABILITADO=true` en Django y `STOCKEX_DOCUMENTOS=true` en Script Properties. `CIERRE_CORREO_HABILITADO` sigue siendo independiente. Para pausar, detener el disparador y verificar que terminó la última ejecución antes de cambiar las banderas. Conservar el diario y la outbox.
4. Revisar el crecimiento del almacenamiento, el respaldo y la retención de adjuntos antes de activar. Los PDFs quedan en la base con el historial. A 512 KiB por cada alta y el límite global, el máximo teórico de documentos nuevos es 20 MiB diarios de adjuntos. [Configuración de Apps Script](../../integraciones/google-apps-script/README.md)

El envío opcional realiza una petición de aplicación al guardar la solicitud y una redirección al historial. El POS y el registro financiero carecen de llamadas al proveedor. El informe de avance registra las mediciones y las pruebas finales. [Resultados](../calidad/STK_10E2_PROGRESO.md)

STK-10E3 revisa la capacidad compartida, evalúa intervalos alternativos y propone conservar los metadatos al archivar PDFs resueltos. La activación coordinada de STK-11B está descrita en la guía para el propietario. [Capacidad y retención](STK_10E3_CORREOS_CIERRE_CAJA.md) · [Guía de activación](../despliegue/GUIA_ACTIVACION_CORREOS.md)
