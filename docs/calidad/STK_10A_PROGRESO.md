# STK-10A — Progreso

## A. Inventario y diagnóstico

- Base verificada en `origin/main`, merge del PR #23, `7995768ef17b73e2e2900d433c6027ffae29a3fa`. Última migración `0030_eliminacion_controlada`.
- Chromium a 390 px con Django y SQLite desechable. Se inició sesión como administrador, se confirmó un Excel sintético tras la vista previa y se comprobó que el SKU se guardó con stock cero.
- La respuesta original del POST fue HTTP 200 con un encabezado «Importación completada» dentro de una tarjeta genérica. Inmediatamente después de los conteos se ofrecía otro formulario de importación; la acción al catálogo estaba en el encabezado. La ausencia total del texto reportada por el propietario no se reprodujo en este recorrido.
- El resultado original se servía en el POST. Una recarga de esa respuesta dependía del mecanismo de reenvío del navegador. No había un estado de procesamiento ni una salida específica para una respuesta perdida.
- Pendientes B, C y D. Comprobante y avisos comunes, auditoría operativa y validación documentada.

## B. Avisos e importación

- Incorporado un componente de alertas Bootstrap con iconos y roles adecuados, usado por Django y por los avisos de importación en curso, error e incertidumbre.
- La confirmación se abre como comprobante de solo lectura, con conteos reales, advertencias y enlace directo a `/productos/`. El formulario ya no comparte la pantalla del resultado. La sesión conserva el comprobante más reciente.
- Verificada la importación visible, conteos, protección de reenvío y regreso en Chromium. La regresión también cubre formato inválido, advertencias, respuesta perdida, formulario, acceso denegado y navegación sin JavaScript.
- Pasaron 46 pruebas focalizadas de Django. En ejecución C y D, con revisión de módulos y suites completas.

## C. Revisión por módulo

- Se recorrieron en Chromium 35 pantallas administrativas y secundarias con datos sintéticos. Los flujos de venta, caja, fiados, historial y mantenimiento tienen recorridos específicos.
- Ajustados los formularios de productos, usuarios, categorías y clientes. Los campos con errores conservan los datos válidos y las contraseñas se solicitan de nuevo.
- Los formularios HTML seleccionados muestran el envío en curso. Caja distingue el envío del resultado confirmado y conserva el comprobante financiero separado del estado del correo.
- Se reemplazaron los avisos duplicados de producto y copias de seguridad, se añadió una página de acceso denegado y se mantuvieron las confirmaciones e idempotencia financieras.
- En curso D, con capturas, verificación final y matriz de hallazgos.

## D. Validación y entrega

- Suites completas. SQLite en memoria y archivo, 418 aprobadas y 10 omitidas en cada caso. PostgreSQL 15.20, 427 aprobadas y 1 omitida. Apps Script, 8 aprobadas. Pasaron las comprobaciones Django, estáticos, dependencias y lint.
- La regresión Chromium verificó el archivo sintético de punta a punta, con conteos del servidor, estado en base, recarga y respuesta perdida tras persistir. También cubrió las validaciones de productos, categorías y usuarios, el cierre de caja y el acceso denegado.
- El POS y los dos inicios conservaron la cantidad de solicitudes y el tamaño del HTML. El JavaScript global agregó 368 bytes con gzip. El comprobante se abrió a 320, 390, 768 y 1366 px sin desborde y con contraste de texto suficiente.
- La matriz, las métricas, las derivaciones y ocho capturas quedan en [el informe de usabilidad](STK_10A_USABILIDAD_NOTIFICACIONES.md).
