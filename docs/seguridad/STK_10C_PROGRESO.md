# STK-10C · Progreso

## A · Inventario

`origin/main` en `f8d83d3` incorpora STK-10B por el PR #25, incluida la migración 0031. La rama de trabajo parte de ese commit. Se revisaron los antecedentes STK-01A/B, STK-09B1A/B/C/D, STK-09B3, STK-10A y STK-10B y se inició la línea base en bases desechables.

El inventario se centra en identidad del navegador, permisos efectivos, ámbitos por objeto, API, archivos e integraciones. El código distingue las escrituras financieras protegidas, las rutas heredadas suspendidas y las excepciones CSRF que autentican por otro mecanismo. Se identificaron escrituras de notificaciones accesibles por GET y un autocompletado heredado que comprobaba solamente el inicio de sesión y podía devolver texto de excepciones. Las páginas privadas requieren asimismo una respuesta coherente cuando se restaura una pestaña de una sesión anterior.

## B · Autenticación y autorización

Se agregó una referencia no autenticante ligada a la sesión de Django para revalidar pestañas al volver a mostrarse. Las respuestas privadas aplican `no-store`. Se conservaron CSRF, las comprobaciones de cuenta, el aislamiento por objeto y las claves de recuperación.

El backend de autenticación reserva cupos compartidos en base de datos para el par de origen e identidad normalizada. Una autenticación exitosa devuelve su cupo. Las sesiones emitidas por el backend anterior pueden seguir leyéndose. La migración 0032 es aditiva.

## C · Seguridad web e integraciones

Las búsquedas aplican los permisos del módulo y presentan errores genéricos. Los nombres de catálogo se presentan como texto en búsqueda global, autocompletado y pantallas administrativas de altas. Las notificaciones, aprobación de ajustes, transferencia y ejecución manual de reportes requieren POST con CSRF. Se comprobó la integridad de cuatro tags CDN y la simulación de Google Apps Script. PyPI y el servicio de avisos de npm devolvieron cero avisos para los componentes consultados.

## D · Validación

Se comparó con la línea base del PR #25. Pasaron las tres suites completas, la selección focalizada de PostgreSQL, nueve guiones de Chromium con Django real y ocho simulaciones de Google Apps Script. El límite de autenticación mantuvo la operativa legítima al liberar el cupo después de un acceso válido. Las consultas SQL en los recorridos financieros medidos conservaron sus recuentos. El [informe definitivo](STK_10C_AUDITORIA_INTEGRAL.md) incluye las cifras, la matriz, las limitaciones y los pendientes.

## Cierre de cobertura desde df34f29

- Chromium comprobó catorce envíos de la cuenta anterior en dos pestañas del mismo contexto. Los rechazó incluso antes de terminar la revalidación o tras HTTP 503. Verificó CSRF, identidad del intento, expiración, revocación de edición y recuperación del ingreso con la misma clave. Se cotejó la instantánea de la base de datos.
- Se corrigió la pantalla vacía durante un fallo de revalidación. Hay un aviso con reintento y se cancela la consulta anterior al suspender una pestaña. Se comprobó que también queden ocultos los componentes que declaran su propia visibilidad.
- La matriz secundaria verificó 29 lecturas y 14 escrituras con CSRF, además de permisos revocados y consultas por objeto. Se corrigieron lecturas de facturas y compras, permisos de proveedor y rutas de catálogo asociadas.
- La cuota compartida se ejercitó desde login, Admin y JWT. Se verificaron expiración, ausencia de paso al backend legado y recuperación tras un fallo de reserva.
- Las suites completas obtuvieron 484 aprobadas y 14 omitidas en cada SQLite, y 497 aprobadas y una omitida en PostgreSQL. Las selecciones focalizadas obtuvieron 153 y 156 aprobadas, respectivamente. El [informe definitivo](STK_10C_AUDITORIA_INTEGRAL.md) documenta el alcance y las limitaciones restantes.
