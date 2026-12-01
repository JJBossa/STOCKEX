# Activar correos de STOCKEX en STK-11B

Esta guía es para el propietario de La Previa y la persona que administra STOCKEX. La activación se realiza de forma coordinada en STK-11B. Se necesita acceso al servicio web en Render, a la base persistente en Supabase y a la cuenta de Google que enviará los correos.

## 1. Preparar STOCKEX y verificar HTTPS

1. Verifica que el servicio web usa PostgreSQL persistente en Supabase mediante `DATABASE_URL`. Comprueba conectividad, TLS y respaldos. Si el servicio requiere IPv4, usa el pooler en modo sesión. Verifica que estén aplicadas las migraciones hasta `0035_correo_documentos`.
2. Abre el dominio oficial de STOCKEX con `https://`. Comprueba que el certificado es válido y que el inicio de sesión funciona. Usa el mismo origen en Apps Script, sin redirección, puerto, ruta ni barra final. Autoriza el host en `ALLOWED_HOSTS`.
3. Confirma que el proxy confiable descarta o sobrescribe el `X-Forwarded-Proto` recibido del cliente antes de activar `CIERRE_CORREO_PROXY_HTTPS=true`. La reserva exige HTTPS. Conserva `DEBUG=False` y la configuración de seguridad aprobada para ese dominio.

## 2. Crear el proyecto y copiar el código

1. Con la cuenta remitente aprobada, crea un proyecto independiente en Apps Script. Solo las personas autorizadas deben poder editar el proyecto y leer sus propiedades. Un único proyecto y propietario deben procesar la cola compartida.
2. Pega el contenido de `Codigo.gs` en el editor. En **Configuración del proyecto**, activa la visualización de `appsscript.json` y copia el manifiesto del repositorio. Guarda ambos archivos. El manifiesto usa `America/Santiago` y permisos para peticiones HTTPS, envío por MailApp y gestión del disparador. [Código y manifiesto](../../integraciones/google-apps-script/)
3. Genera 32 bytes aleatorios en una terminal privada con `openssl rand -hex 32`. Se obtienen 64 caracteres hexadecimales minúsculos. Guarda el valor en el gestor de secretos autorizado y copia el mismo valor en `CIERRE_CORREO_SECRETO` de Render y `STOCKEX_SECRETO` de Apps Script. Mantén el valor fuera del repositorio, las hojas de cálculo, las URLs y los registros técnicos.

## 3. Configurar Render y Apps Script

En Render, abre **Environment** del servicio web.

| Variable | Valor o uso |
| --- | --- |
| `CIERRE_CORREO_HABILITADO` | `false` durante la preparación. `true` en la prueba coordinada de cierres. |
| `DOCUMENTOS_CORREO_HABILITADO` | `false` durante la preparación. `true` cuando se apruebe enviar cotizaciones y comprobantes. |
| `CIERRE_CORREO_DESTINATARIOS` | Direcciones de administradores autorizados, separadas por comas. Configura de una a diez. Cada destinatario usa un cupo. El vendedor carece de acceso a esa lista. |
| `CIERRE_CORREO_COMERCIO` | `La Previa`. |
| `CIERRE_CORREO_PROVEEDOR` | `apps_script`. |
| `CIERRE_CORREO_SECRETO` | Secreto compartido generado para esta instalación. |
| `CIERRE_CORREO_PROXY_HTTPS` | `true` solo después de comprobar el proxy confiable. |
| `CIERRE_CORREO_MAX_INTENTOS` | Predeterminado `5`. |
| `CIERRE_CORREO_RESERVA_SEGUNDOS` | Predeterminado `600`. |
| `CIERRE_CORREO_REINTENTO_MINUTOS` | Demora base predeterminada `30`. |
| `DATABASE_URL`, `ALLOWED_HOSTS`, `DEBUG` | Base persistente, host aprobado y modo de producción. Usa `CSRF_TRUSTED_ORIGINS` si el despliegue requiere declarar el origen adicional al host. |

En Apps Script, abre **Configuración del proyecto → Propiedades de secuencia de comandos**.

| Propiedad | Valor |
| --- | --- |
| `STOCKEX_ORIGEN` | Origen HTTPS de STOCKEX. Ejemplo ficticio `https://stockex.example.invalid`. |
| `STOCKEX_SECRETO` | El mismo secreto compartido configurado en Render. |
| `STOCKEX_LOTE` | Opcional. Usa `3` inicialmente. El intervalo admitido es de 1 a 5 trabajos por ejecución. |
| `STOCKEX_DOCUMENTOS` | `false` durante la preparación y la prueba de cierres. `true` cuando se apruebe procesar PDFs. |
| `STOCKEX_OPERACION` | Diario que administra el código. Si ya existe, conserva su valor hasta que el procesador concilie la operación. |

Para **solo cierres**, habilita `CIERRE_CORREO_HABILITADO` y deja ambas banderas de documentos en `false`. Para **solo documentos**, deshabilita cierres y habilita `DOCUMENTOS_CORREO_HABILITADO` y `STOCKEX_DOCUMENTOS`. Para **ambos**, habilita las tres banderas. Cada cierre confirmado después de activar su bandera registra un trabajo por destino autorizado. La activación carece de efecto retroactivo.

## 4. Hacer el primer envío controlado

1. Durante la ventana de STK-11B, acuerda quién hará la prueba y verifica si ya hay trabajos pendientes. Mantén ausente el disparador mientras revisas la cola. Usa una caja de prueba autorizada con el propietario como único destinatario inicial y deja apagados los documentos.
2. Con los cambios aplicados y una bandera activa, comprueba el endpoint desde una petición HTTPS sin firma. Una respuesta `401 firma_invalida` a un POST vacío con JSON confirma que llegaste a la integración por HTTPS. `403 https_requerido` indica que Django no reconoce HTTPS, y `404 integracion_deshabilitada` indica que las banderas asociadas están apagadas. Usa el origen real en lugar del ejemplo.

   ```sh
   curl -i -X POST 'https://stockex.example.invalid/integraciones/correos-cierre/v1/reservar/' \
     -H 'Content-Type: application/json' --data '{}'
   ```

3. Confirma una sola vez el cierre de prueba. En STOCKEX, con la cuenta de Administrador, ve a **Caja → Historial de cierres → Detalle**. Comprueba el destino y el estado **Pendiente**.
4. En el editor de Apps Script, ejecuta `procesarCierres` una vez y autoriza los permisos desde la cuenta remitente aprobada. Comprueba **Enviado** en el detalle y confirma con el propietario la recepción, el asunto, el importe, la diferencia y la referencia. Si hay trabajos previos, el procesador puede atenderlos primero según la prioridad de la cola.
5. Agrega los demás destinos autorizados si corresponde. Revisa los trabajos pendientes antes de retirar un destino, porque la reserva y la autorización comprueban la lista vigente.
6. Cuando se aprueben documentos, activa ambas banderas de PDF y prueba una cotización o un comprobante sintético con el propietario como destinatario. Comprueba el historial del documento y que se reciba el PDF esperado.

## 5. Instalar el disparador y vigilar la operación

En el editor, selecciona y ejecuta `instalarDisparadorCierres` con la cuenta remitente. En **Disparadores**, comprueba que hay un disparador de tiempo para `procesarCierres` cada 30 minutos. Si existían disparadores de otro propietario, ese propietario debe retirarlos. Las ejecuciones registradas en Apps Script ayudan a identificar pausas, fallos de conexión y cuota. El detalle del cierre o el historial del documento muestra el estado del trabajo.

| Si ves | Qué revisar |
| --- | --- |
| Pendiente o En procesamiento | La próxima pasada, el saldo del proveedor y los avisos en **Ejecuciones**. Un arranque frío de Render puede añadir espera. |
| Fallido | El motivo y la hora del próximo intento, si existe. Ante un fallo definitivo verificable previo al envío, un Administrador puede programar un intento desde el detalle. |
| Requiere revisión | Verifica la referencia con el destinatario. Con evidencia positiva, registra la confirmación desde Caja o el documento. Mientras falte esa evidencia, deja el trabajo en revisión. |
| Enviado | MailApp retornó o un Administrador registró evidencia positiva. La entrega efectiva se confirma con el destinatario. |

## 6. Suspender y reanudar

Ejecuta `desactivarDisparadorCierres` con el propietario y comprueba en **Ejecuciones** que finalizó la última pasada. Mantén las banderas activas si quieres seguir registrando solicitudes durante la pausa. Para detener también el registro de correos nuevos, pon las banderas correspondientes en `false`. Las ventas y los cierres siguen disponibles. Conserva la base, la outbox, el proyecto de Apps Script y la propiedad `STOCKEX_OPERACION`.

Para reanudar, restablece las banderas aprobadas y ejecuta el procesador con el diario intacto. El procesador intenta confirmar la operación anterior antes de reservar otro trabajo. Si rotas el secreto, actualiza Render y Apps Script mientras el disparador esté detenido. Verifica que ambos extremos usen el mismo valor antes de reanudar.

[Estados, capacidad y retención](../funcionalidades/STK_10E3_CORREOS_CIERRE_CAJA.md)
