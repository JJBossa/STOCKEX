# Procesador de correo de cierre de STOCKEX

La integración consta de `Codigo.gs` y `appsscript.json`. El disparador ejecuta `procesarCierres` cada 30 minutos. `MailApp` usa la identidad del propietario del disparador y el manifiesto concede permiso de envío sin acceso de lectura a Gmail.

## Prueba aislada

Ejecuta desde la raíz:

```sh
node --test integraciones/google-apps-script/prueba.mjs
```

El simulador reemplaza `UrlFetchApp`, `MailApp`, `LockService` y Script Properties en memoria. Las pruebas de Django simulan el cliente con HTTPS y usan direcciones `example.invalid`. La activación operativa está programada para STK-11B.

## Configuración futura

La guía para el propietario incluye la primera prueba controlada, las banderas independientes y la suspensión con el diario intacto. [Guía de activación de STK-11B](../../docs/despliegue/GUIA_ACTIVACION_CORREOS.md)

1. Prepara la migración de Django con `CIERRE_CORREO_HABILITADO=false`. Verifica un dominio HTTPS y el proxy, con `DEBUG=False` en producción.
2. Crea un único proyecto independiente de Apps Script con la cuenta remitente aprobada. Limita quién puede editarlo. Copia el código y el manifiesto en el editor de Apps Script. Se instala como disparador del proyecto.
3. Genera un secreto aleatorio con `openssl rand -hex 32`. Configúralo como `CIERRE_CORREO_SECRETO` del proceso Django y `STOCKEX_SECRETO` en **Configuración del proyecto → Propiedades de secuencia de comandos**. Evita Sheets, argumentos de URL y logs.
4. Agrega `STOCKEX_ORIGEN` con el origen HTTPS exacto de Django, sin barra final, puerto, ruta ni consulta. `STOCKEX_LOTE` es opcional, de 1 a 5, y su valor predeterminado es 3. Elige los destinatarios desde Django.
5. Completa el envío controlado de STK-11B y ejecuta `instalarDisparadorCierres` desde el editor. El disparador sustituye al anterior del mismo propietario en ese proyecto. Comprueba la cola desde Caja y las ejecuciones del proyecto. Los cierres anteriores a la activación se quedan sin envío programado.

## Incidencias y desactivación

- Si se pierde la respuesta de Django, conserva `STOCKEX_OPERACION`. El siguiente disparo intenta conciliar ese registro antes de reservar otro. Si hay un problema de autenticación, corrige las propiedades y reinicia el disparador conservando el diario.
- Ante **Requiere revisión**, busca evidencia positiva con el destinatario y la referencia mostrada en Caja. Si se verifica, registra la confirmación en Caja. La falta de evidencia mantiene el trabajo en revisión. El intento de envío desde Gmail puede haber concluido antes de que el script registrara el resultado.
- Para pausar, ejecuta `desactivarDisparadorCierres` y comprueba que la última ejecución ya terminó. Desactiva `CIERRE_CORREO_HABILITADO` para dejar de encolar nuevos cierres. Conserva el proyecto, la propiedad del diario y la outbox. Si cambias de propietario o rotas el secreto, pausa las ejecuciones antes de actualizar ambos extremos y conserva el diario hasta que el registro quede conciliado.
- Los logs del script muestran avisos fijos. Inspecciona errores de configuración y cuotas en el entorno operativo sin copiar secretos, destinatarios ni cuerpos financieros.

Consulta [STK-08](../../docs/funcionalidades/STK_08_CORREOS_AUTOMATICOS.md) para cuotas, estados y contratos HTTPS.

## Documentos adjuntos de STK-10E2

El mismo disparador puede reservar PDFs de cotizaciones y comprobantes internos después de la activación coordinada en Django con `DOCUMENTOS_CORREO_HABILITADO=true` y en Script Properties con `STOCKEX_DOCUMENTOS=true`. El valor predeterminado de ambas banderas es `false`. La propiedad de documentos permite al script anunciar su capacidad; `STOCKEX_OPERACION` sigue registrando una sola operación para todos los tipos. [Configuración y límites de STK-10E2](../../docs/funcionalidades/STK_10E2_ENVIO_DOCUMENTOS_CORREO.md)
