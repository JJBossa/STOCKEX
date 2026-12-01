# STK-10E4 · Progreso y entrega

La rama `feat/stk-10e4-mesa-ayuda` parte de `335359d210e293625da3c6430af89ca4a8e49968`, punta de `origin/main` al iniciar. Ese commit incorpora STK-10E3 mediante el PR 31. La skill de inicio específica de STOCKEX faltaba en el entorno. Se usaron las instrucciones y los datos sintéticos del repositorio, junto con las herramientas de Cloud para la ejecución aislada.

| Etapa | Resultado |
| --- | --- |
| Vendedor | Ayuda original ampliada, formulario contextual, fotos opcionales, seguimiento y solicitudes de reapertura. |
| Administración | Mesa de ayuda paginada, contadores, filtros, historial, respuesta, estado y prioridad. |
| Seguridad | Permisos por objeto, protección de pestaña y sesión, CSRF, escape de texto y validación del contenido de imágenes. |
| Persistencia | Migración aditiva `0036_mesa_ayuda`, Storage privado, confirmación idempotente y procedimiento de recuperación. |
| Operación | Por decisión del propietario, el activador operativo de Apps Script pasó a 15 minutos. Se alinearon el instalador y las guías versionadas. La verificación de Apps Script se ejecutó con servicios simulados. |

## Verificación

| Suite | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria | 560 | 17 |
| SQLite en archivo | 560 | 17 |
| PostgreSQL 15.20 | 576 | 1 |
| Apps Script simulado | 13 | 0 |

La ejecución final de las tres suites usó un hasher rápido de Django para las cuentas sintéticas mediante ajustes temporales. Una ejecución completa con los ajustes habituales, anterior a las dos pruebas de disponibilidad de Storage y arranque, registró 558 aprobadas y 17 omitidas en cada SQLite, y 574 aprobadas y una omitida en PostgreSQL. PostgreSQL emitió una advertencia al retirar la base de pruebas porque dos conexiones seguían abiertas. La suite terminó con código 0 y el contenedor desechable se retiró al finalizar las verificaciones.

Los ensayos de soporte cubren formatos de entrada válidos e inválidos, EXIF y metadatos, límites de tamaño y píxeles, fallo a mitad de una subida, pérdida de la respuesta de Storage, rollback de PostgreSQL después de guardar un objeto, reintento y compensación. También verifican permisos, aislamiento por vendedor, revocación, sesión caducada, CSRF, escape de texto, reapertura, historial y notificaciones. El caso concurrente comprueba un único reporte y aviso con dos conexiones PostgreSQL.

Chromium usó Django real, SQLite temporal, cuentas sintéticas y la versión de Bootstrap del repositorio. Las regresiones incluyeron POS, Caja, Fiados y abonos, Cotizaciones, notificaciones y sesiones. También pasó el reintento de notificaciones individuales y masivas del complemento STK-10D1B. En la prueba de soporte se verifican la miniatura bajo el control de pestaña, la persistencia tras reinicio, la conservación de la clave y el cuerpo del intento POS, y la integridad de ventas, caja, fiados, cotizaciones e inventario. Se verificaron 320, 390, 768 y 1366 px en ambos temas. axe-core pasó en el formulario, el panel y el detalle, con alto contraste a 320 px.

Con un trabajador Gunicorn `gthread`, PostgreSQL 15 y Storage simulado, una venta se confirmó mientras una carga de soporte seguía detenida. La foto se confirmó al liberar la respuesta simulada. La prueba de cupo verifica que, con las tres plazas de Storage ocupadas, el POS y los reportes de texto siguen disponibles.

Pasaron `pip check`, Django `check`, `check --deploy` con configuración aislada, `makemigrations --check --dry-run`, migración en SQLite y PostgreSQL, `collectstatic`, Flake8, Black, sintaxis de JavaScript y `git diff --check`.

## Rendimiento local

Comparación del commit base y la rama con idénticos datos sintéticos en SQLite. Cada fila registra un GET autenticado por vendedor y el tamaño del cuerpo comprimido localmente con gzip. La medición excluye la latencia de red y el arranque del servicio.

| Ruta | SQL base → rama | Cuerpo gzip base → rama | Archivos estáticos locales base → rama |
| --- | ---: | ---: | ---: |
| Punto de venta | 6 → 6 | 7.185 → 7.419 B | 10 → 11 |
| Caja | 12 → 12 | 5.916 → 6.162 B | 10 → 11 |
| Fiados | 8 → 8 | 4.216 → 4.475 B | 9 → 10 |
| Productos | 5 → 5 | 4.159 → 4.412 B | 10 → 11 |
| Cotizaciones | 9 → 9 | 3.895 → 4.157 B | 8 → 9 |
| Centro de notificaciones | 9 → 9 | 3.630 → 3.678 B | 9 → 9 |
| API de notificaciones | 7 → 7 | 52 → 52 B | 0 → 0 |

Los cinco módulos incorporan `soporte.js`, de 10.030 B sin comprimir y 2.937 B gzip. El formulario se solicita al abrir el diálogo. El GET administrativo completo usó 8 consultas con la mesa vacía y 9 con 23 incidencias. El panel carga sus contadores, el total paginado y los datos de la página con su creador. El detalle solicita las fotografías con carga diferida y autorización por objeto. El listado no consulta la tabla de adjuntos.

## Capturas y aceptación

[Reporte desde POS a 390 px](stk_10e4_capturas/reporte-pos-390.png) · [Panel administrativo a 768 px](stk_10e4_capturas/mesa-admin-768.png) · [Detalle administrativo en tema oscuro a 1366 px](stk_10e4_capturas/detalle-admin-1366-oscuro.png)

La revisión humana puede seguir los flujos de vendedor y administrador con datos de prueba y confirmar la toma de una fotografía en un teléfono. La validación de la cuenta, el contenedor y la configuración real de Render y Supabase queda para STK-11B con el propietario. El proveedor local y el doble simulado de la API cubren esta entrega. El reintento usa el mismo formulario conservado y archivos seleccionados. Cuando se supera el límite de cuerpo HTTP, el formulario con JavaScript conserva el texto; una petición multipart directa recibe un 413 antes de que Django lea sus campos.

## Propuesta de PR

**Título** · STK-10E4 · Mesa de ayuda interna con adjuntos privados

**Descripción** · Incorpora reportes de vendedores con fotografías opcionales, seguimiento y reapertura. Añade un panel administrativo, notificaciones autorizadas, carga privada en Supabase y recuperación idempotente de envíos. Incluye la migración, las guías de operación y las pruebas de integridad financiera. Alinea el activador versionado de Apps Script con la frecuencia operativa de 15 minutos.
