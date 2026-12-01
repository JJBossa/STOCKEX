# STK-10E3 · Correos automáticos de cierre de caja

## Qué recibe el administrador

Al confirmar un cierre de caja con el correo habilitado, STOCKEX registra una solicitud automática, una por destinatario autorizado. El asunto se mantiene como `[STOCKEX] Cierre de caja #ID - DD/MM/YYYY` y se envían versiones HTML y texto plano. El encabezado destaca el total vendido y el estado **Caja cuadrada**, **Sobrante** o **Faltante**. El estado se escribe completo y la diferencia conserva su signo.

El correo contiene la sesión, el comercio, el vendedor responsable cuando consta, responsables de apertura y cierre, las fechas completas y el importe en CLP entero. Presenta tres bloques.

- Conciliación con efectivo inicial, ventas y abonos en efectivo, ingresos, retiros, esperado, contado, diferencia y observaciones.
- Ventas vigentes, directas, fiadas y anuladas, con cantidades e importes y desglose por medio de pago.
- Abonos y dinero efectivamente recibido por medio de pago, con ventas directas, abonos, cantidad de abonos y total recibido.

El HTML usa estilos en línea y tablas con filas para que se lea en pantallas estrechas. El mensaje carece de adjuntos, scripts, recursos externos y seguimiento. Se incluyen agregados y observaciones operativas. Escribe las observaciones sin datos personales de clientes.

## Qué datos se utilizan

Los importes se leen de la instantánea guardada al confirmar el cierre. Las fechas de apertura y cierre se presentan en `America/Santiago`, incluso en jornadas que cruzan medianoche. Los responsables y el comercio se tomaron de la outbox y el efectivo contado y las observaciones del cierre confirmado.

Las ventas fiadas se incluyen en el total vendido. Los abonos son dinero recibido y quedan fuera del total de ventas. Las anulaciones se muestran aparte. Los totales históricos incompletos se presentan como **Sin información histórica**. Un cero registrado se muestra como `$0`. Cuando solo existe el importe de ventas directas de un medio, puede mostrarse ese importe y dejar el total recibido como desconocido. Un importe histórico mixto se muestra en ventas y conserva su clasificación original. El render no consulta ventas, deudas, abonos ni movimientos posteriores.

## Comportamiento operativo

Se conservan la transacción conjunta de cierre y outbox, la clave idempotente, HMAC, nonces, reservas, confirmaciones, cuotas, permisos y el diario de Apps Script. Los destinos provienen de la configuración autorizada de Django y se validan antes de reservar y antes de autorizar. El transporte y MailApp operan después de la confirmación financiera. Los cierres rechazados y los previos a la activación carecen de envío automático. Si fracasa la escritura local de la outbox, se revierte esa transacción y la caja queda abierta para repetir la misma solicitud.

El Administrador consulta **Pendiente**, **En procesamiento**, **Enviado**, **Fallido** y **Requiere revisión** en el detalle del cierre. Si el problema ocurrió antes de llamar a MailApp, se permite un reintento seguro. Si MailApp pudo haber enviado el correo, hace falta evidencia positiva para conciliar el intento desde STOCKEX. La confirmación registra el resultado conocido por el proveedor. La recepción efectiva se confirma con el destinatario. [Contrato, estados y permisos de STK-08](STK_08_CORREOS_AUTOMATICOS.md)

## Capacidad compartida con documentos

Un cliente de Apps Script con soporte para PDFs reserva primero cierres y después documentos disponibles. El orden dentro de cada tipo se basa en antigüedad. Un destino por correo ocupa un trabajo y un cupo. Se consulta el saldo de MailApp antes del envío. En condiciones ideales, el lote de tres y el disparador actual permiten 144 trabajos al día. Una cuenta Gmail de consumo dispone de 100 destinatarios diarios en Apps Script en condiciones normales. Ese cupo se comparte con otros envíos de la cuenta. Una cola de cierres sostenida puede retrasar documentos. Una reserva fallida, la cuota, un arranque frío o la duración de ejecución pueden reducir el rendimiento.

| Frecuencia | Pasadas/día | Trabajos/día con lote 3, máximo teórico | Efecto esperado |
| --- | ---: | ---: | --- |
| Cada 60 minutos | 24 | 72 | Menos sondeos, hasta una hora de espera por la próxima pasada en una cola corta. Puede haber arranque frío. |
| Cada 30 minutos · referencia inicial | 48 | 144 | En cola corta la próxima pasada suele llegar dentro de 30 minutos, más el posible arranque frío. Adecuado para el resumen administrativo. |
| Cada 15 minutos · operativo | 96 | 288 | Reduce la espera de documentos y duplica los sondeos. Coincide con el umbral de suspensión de Render Free y puede haber arranques fríos. |
| Cada 5 minutos | 288 | 864 | Reduce la espera nominal. Puede mantener Render activo por el tráfico regular y consumir más horas de instancia, sondeos y tiempo de disparadores. |

Cada trabajo normal requiere reserva, autorización y confirmación. Una pasada sin trabajos hace un sondeo, y los reintentos o un diario pendiente pueden añadir peticiones. La frecuencia no aumenta la cuota de destinatarios. El propietario configuró el activador operativo cada 15 minutos. STK-10E4 alineó el instalador versionado con ese intervalo. En STK-11B se podrán revisar antigüedad de la cola, arranques, ejecuciones y cuota. La entrega inmediata queda fuera del alcance de un disparador programado. [Cuotas de Apps Script](https://developers.google.com/apps-script/guides/services/quotas) · [Intervalos admitidos](https://developers.google.com/apps-script/reference/script/clock-trigger-builder) · [Render Free](https://render.com/docs/free)

## Retención propuesta de PDFs de STK-10E2

Cada solicitud de documento guarda su PDF en PostgreSQL. El límite de 512 KiB y 40 altas diarias da un máximo teórico de 20 MiB diarios solo en adjuntos o 600 MiB en 30 días. La cifra real depende de volumen, tamaño, compresión y ocupación de la base. Medir el tamaño de la outbox incluyendo índices y TOAST, y revisar el uso de almacenamiento de Supabase antes de activar documentos. [Límites de documentos](STK_10E2_ENVIO_DOCUMENTOS_CORREO.md) · [Capacidad de Supabase](https://supabase.com/pricing)

Como política para revisión del propietario, evaluar 90 días de conservación en línea después de un resultado definitivo, sujeto a la proyección de espacio. Mantener los adjuntos pendientes, procesándose o en revisión hasta resolver el intento. Conservar metadatos, estado, fechas y referencia del historial según el plazo operativo acordado. Si se aprueba archivar adjuntos antiguos, usar almacenamiento cifrado de acceso restringido, verificar integridad, asociar cada PDF a su UUID de envío y comprobar restauración antes de retirar copias en línea. Si el crecimiento proyectado supera la capacidad del plan, acordar espacio o archivo antes de activar documentos. La aprobación del plazo y el mecanismo de archivo corresponden a una etapa posterior. STK-10E3 carece de tareas de borrado.

[Guía de activación para el propietario](../despliegue/GUIA_ACTIVACION_CORREOS.md) · [Verificación y ejemplos](../calidad/STK_10E3_PROGRESO.md)
