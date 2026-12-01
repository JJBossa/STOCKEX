# STK-10E2 · Progreso y entrega

Rama `feat/stk-10e2-envio-documentos-correo` desde `0a2e1d6a58e6f446194b974f8c5da2c31b84fa54`. El checkout incorpora STK-10D1B. Se reutilizaron Python 3.11.18, el entorno del proyecto y Tesseract de la preparación existente. Las migraciones y pruebas usaron bases desechables.

| Etapa | Estado |
| --- | --- |
| Base | Incorporación de STK-10D1B y rama verificadas. |
| Correo | Outbox, reservas, firmas, confirmación y diario compartidos con STK-08. |
| Documentos | Cotización y comprobante interno A4 a partir de registros persistidos. |
| Interfaz | Acciones posteriores al guardado, formulario compartido e historial paginado. |
| Aceptación humana | Pendiente. Validar el flujo con vendedores y administradores en los equipos del local. |
| Activación operativa | Pendiente. Verificar dominio HTTPS, proxy, cuenta remitente, secretos, cuotas y retención antes de habilitar los envíos. |

## Verificación

| Entorno | Resultado |
| --- | --- |
| SQLite en memoria | 542 aprobadas y 16 omitidas. |
| SQLite en archivo | 542 aprobadas y 16 omitidas. |
| PostgreSQL 15 | 557 aprobadas y una omitida. Incluye solicitudes concurrentes con la misma clave. |
| Chromium con Django real | Tres escenarios de correo aprobados. Cubren formulario móvil y teclado, cotización, POS rápido y detallado, acceso administrativo, permisos, doble envío y recuperación ante pérdida de respuesta y reinicio. |
| Chromium · regresiones | 17 escenarios de POS, 18 de Caja y ocho bloques de aceptación de cotizaciones y navegación aprobados. |
| Apps Script simulado | 12 aprobadas. Incluye cierres con el contrato original, adjuntos, cuota compartida y confirmación tras perder la respuesta. |
| Comprobaciones estáticas | Django `check` y `check --deploy` con configuración local, `makemigrations --check --dry-run`, `collectstatic`, Flake8, Black, sintaxis JavaScript, dependencias y `git diff --check` aprobados. La migración `0035` se aplicó sobre bases limpias de SQLite y PostgreSQL 15.20, y una segunda ejecución quedó sin migraciones pendientes. |

Las pruebas de Django compararon los PDFs con los datos persistidos, verificaron la anulación y la revocación de permisos antes de despachar, y comprobaron que el correo conserva ventas, cotizaciones, inventario, caja y deuda. Los casos dependientes de PostgreSQL se omiten en SQLite. Los casos de contingencia exclusivos de SQLite se omiten en PostgreSQL.

Se conservaron los resultados completos de la ejecución anterior. Para concluir las regresiones interrumpidas se sincronizaron dos acciones de Playwright. POS espera a que se limpie el formulario después de descartar un intento. Caja activa la pestaña antes de revisar su cierre. Se conservaron las aserciones originales.

## Rendimiento

Cada cifra es la mediana de diez mediciones con dos solicitudes de calentamiento, cliente de pruebas Django y SQLite en archivo. Se usaron bases vacías separadas para la base y la rama. El envío se probó con una cotización sintética de 20 líneas y PDF de 2.994 bytes de mediana.

| Operación | Base · mediana | Rama · mediana | Consultas SQL base → rama |
| --- | ---: | ---: | ---: |
| Abrir POS | 4,61 ms | 4,65 ms | 6 → 6 |
| Registrar venta rápida | 5,72 ms | 5,96 ms | 14 → 14 |
| Abrir formulario de correo | — | 6,58 ms | — → 8 |
| Encolar correo con generación y persistencia del PDF | — | 21,24 ms | — → 30 |

La apertura del POS y el registro financiero mantuvieron sus consultas SQL. El adjunto y la cola se procesan al solicitar el correo en una operación posterior. Los tiempos locales excluyen red y MailApp. La confirmación depende del disparador, el saldo del proveedor y la cola.

## Evidencias de Chromium

| Pantalla | Evidencia |
| --- | --- |
| Formulario de cotización a 390 px | PDF identificado, total y correo editable. [Captura](stk_10e2_capturas/cotizacion-movil.png) |
| Historial en tema oscuro | Solicitud registrada y confirmación del proveedor simulado. [Captura](stk_10e2_capturas/historial-oscuro.png) |

Los escenarios usan direcciones `example.invalid` y bases desechables. [Prueba de Chromium](../../tests/browser/correo-documentos-stk10e2.mjs) · [Pruebas de Django](../../tests/test_correo_documentos.py) · [Simulador de Apps Script](../../integraciones/google-apps-script/prueba.mjs)

## Propuesta de PR

**Título** · STK-10E2 · Envío de cotizaciones y comprobantes por correo

**Descripción** · Permite solicitar y consultar envíos de cotizaciones y comprobantes internos desde STOCKEX, con PDF A4 y recuperación controlada. Extiende la cola, la firma HMAC y el procesador de STK-08. Incluye migración, permisos, estados, evidencias con datos sintéticos y configuración para una futura activación.
