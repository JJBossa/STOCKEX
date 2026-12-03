# STK-10F · Progreso y verificación

- Base `6068f24193334897355575457fa6be45ae9094c9`, confirmada al actualizar `origin/main`. El checkout de partida estaba en `f667d05`. La diferencia correspondía a STK-BRAND-01, incluidos iconos, logotipos y sus comprobaciones.
- Rama `feat/stk-10f-inteligencia-comercial`.
- Migración `0037_evidencia_historica_item_venta`.
- Evidencia obtenida en bases temporales SQLite y PostgreSQL con operaciones sintéticas. Los servicios de producción quedaron fuera de las pruebas.

## Cambios principales

- `registro_ventas.py` y `models.py` capturan costo y categoría históricos en el registro seguro.
- `views_administracion.py`, `inteligencia_comercial.py`, `inteligencia_periodos.py` e `inteligencia_productos.py` coordinan lectura consistente, reglas financieras, comparaciones civiles y rankings.
- `informe_comercial.py` comparte las tablas y el formato entre la página, Excel y PDF.
- Las plantillas administrativas, la barra de navegación y el historial enlazan el módulo con su nuevo rótulo.
- El detalle web y REST de catálogo y la lectura de productos en Django Admin restringen los costos de compra y márgenes al perfil administrativo.

## Verificaciones

| Suite o verificación | Resultado |
| --- | --- |
| Suite completa SQLite | 598 aprobadas y 17 omitidas. |
| Suite completa PostgreSQL 17.12 | 614 aprobadas y 1 omitida. |
| Apps Script simulado | 13 aprobadas. |
| Django, migraciones y sintaxis JavaScript | Verificación correcta en el entorno local. |
| Flake8, Black y `git diff --check` | Verificación correcta con la política de lint del repositorio. |

La suite incluye registro seguro, POS, historial, anulaciones, caja, fiados, permisos, clientes, cotizaciones, importación, exportación, limpieza financiera, notificaciones, correos, mesa de ayuda, seguridad de sesión, navegación y branding.

La prueba de migración de ventas usa el modelo de su versión. La de limpieza restaura el esquema tras comprobar una migración irreversible, ya que PostgreSQL alcanza a revertir migraciones posteriores antes del error esperado. Esas correcciones aíslan las pruebas y dejan intactas la limpieza autorizada y las migraciones previas de la aplicación.

Los cambios de presentación se comprobaron también con la suite focalizada. El conjunto manual comprueba $8.140 de ventas, $5.700 de cobros directos, $350 de abonos, $6.050 de cobros comerciales y utilidad parcial estimada de $2.200. También concilia una venta con categorías distintas, una devolución histórica, las anulaciones en fechas diferentes, la deuda vencida y las instantáneas de caja. Se verificaron los filtros de categoría y modalidad, reintentos idempotentes con cambios de catálogo, costo nulo, permisos, entradas de Excel con sintaxis de fórmula, PDF A4 y migración sin reconstrucción histórica.

Las omisiones de SQLite corresponden a pruebas específicas de PostgreSQL. La omisión de PostgreSQL corresponde a un bloqueo temporal específico de SQLite. La primera ejecución de PostgreSQL repitió la advertencia histórica de dos conexiones abiertas al retirar la base temporal. Esa ejecución detectó el problema de restauración del esquema de la prueba de limpieza. La repetición completa terminó sin la advertencia. Las pruebas nuevas del panel usan una conexión por prueba y la utilidad de concurrencia cierra sus conexiones al terminar cada hilo.

## Capturas y verificación visual

Chromium 156 con Django real y datos sintéticos, a 320, 390, 768, 1024 y 1366 px. Se comprobaron los temas, el foco visible, el teclado, tablas, gráficos, cambio de pestaña, recuperación tras filtros inválidos, descargas y el acceso del vendedor. Axe-core 4.14.1 evaluó el contenido principal en ambos temas con 24 reglas aprobadas por tema y sin incidencias observadas en el alcance analizado.

| Escenario | Evidencia |
| --- | --- |
| Estadísticas de la base | [Escritorio](stk_10f_capturas/antes-escritorio.webp) · [Móvil](stk_10f_capturas/antes-movil.webp) |
| Panel con cobertura parcial y completa | [Parcial](stk_10f_capturas/despues-parcial.webp) · [Completa](stk_10f_capturas/despues-cobertura-completa.webp) |
| Filtros y comparación | [Escritorio](stk_10f_capturas/despues-comparacion.webp) · [Móvil](stk_10f_capturas/despues-movil.webp) · [Oscuro](stk_10f_capturas/despues-oscuro.webp) |
| Estado vacío y perfil vendedor | [Sin ventas](stk_10f_capturas/despues-vacio.webp) · [Inicio vendedor](stk_10f_capturas/vendedor-inicio.webp) · [Acceso denegado](stk_10f_capturas/vendedor-sin-acceso.webp) |

`tests/browser/inteligencia_comercial_django.py` prepara la base visual temporal. `tests/browser/inteligencia-comercial.mjs` ejecuta las comprobaciones y acepta el origen de la aplicación y el de la referencia base.

## Propuesta de PR

**STK-10F · Convertir Estadísticas en Inteligencia comercial**

- Ampliar el módulo existente con rendimiento, rentabilidad con cobertura explícita, productos, cobros, anulaciones y cierres.
- Guardar evidencia de costo y categoría en nuevas ventas detalladas y proteger la consulta por dominio de permisos.
- Publicar comparaciones temporales e informes Excel y PDF a partir de los mismos indicadores.
- Aplicar `0037` como migración incremental nullable y usar la guía de verificación tras un despliegue autorizado.

[Contratos, permisos y verificación futura](../funcionalidades/STK_10F_INTELIGENCIA_COMERCIAL.md) · [Mediciones y limitaciones de rendimiento](STK_10F_RENDIMIENTO.md)
