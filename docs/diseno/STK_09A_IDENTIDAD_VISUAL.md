# STK-09A · Identidad visual y sistema de diseño

STOCKEX usa azul petróleo, superficies planas y una navegación centrada en las operaciones diarias. La base de comparación es `0ea67435ccdae65b73a2a23edbd73d7ca65ed634`. La integración inicial abarca Inicio, catálogo y productos, login, POS, Historial, Caja, Fiados, Clientes e importación Excel.

## Auditoría inicial

- `base.html` presentaba navegación horizontal con agrupación desigual según el rol, un indicador técnico de idioma y un botón de venta desproporcionado. La barra se repartía en varias filas a anchos intermedios.
- `main.css`, `dark-mode.css`, `accesibilidad.css` y `mejoras-ui.css` definían colores y estados concurrentes sobre Bootstrap. Aparecían reglas generales con `!important`, focos azules, sombras, degradados y desplazamientos al pasar el puntero. POS, Historial y Caja traían paletas oscuras propias. Fiados reutilizaba Caja y componentes Bootstrap.
- El login y el catálogo usaban estilos inline y colores de estado como decoración. Las categorías con color configurado ahora muestran un punto de color junto a texto sobre un badge neutro.
- La hoja oscura se activaba al final de la página. Los controles de accesibilidad usaban posicionamiento fijo y temporizadores para apartarse de menús y modales. Las hojas compartidas ahora usan tokens para el tema y el foco. Se conservaron los atajos y los controles útiles.

## Paleta oficial

| Uso | Color |
| --- | --- |
| Azul petróleo profundo y texto principal claro | `#142D38` |
| Azul petróleo de marca y hover de la acción principal | `#237C91` |
| Azul petróleo oscuro y acción primaria | `#1C6273` |
| Azul petróleo claro y acento oscuro | `#58B4CA` |
| Fondo claro y texto principal oscuro | `#F1F5F7` |
| Superficie clara | `#FFFFFF` |
| Fondo oscuro | `#101C24` |
| Superficie oscura | `#1B2D38` |
| Texto secundario claro y oscuro | `#536B77` · `#B5C6CF` |
| Borde claro y oscuro | `#DCE5E9` · `#344B57` |
| Borde de control claro y oscuro | `#708894` · `#7894A2` |

Los bordes de controles y las superficies de selección usan valores propios para cumplir el contraste de los estados interactivos. Los botones principales usan texto blanco sobre `#1C6273`. En modo oscuro, `#58B4CA` funciona como color de enlace, foco y borde de la acción principal.

| Estado | Texto y superficie claros | Texto y superficie oscuros | Aplicación |
| --- | --- | --- | --- |
| Éxito | `#235F46` · `#E5F3EC` | `#A3DFBD` · `#24463B` | Confirmación o estado abierto |
| Error | `#942F3C` · `#F9EAEC` | `#FFB4BE` · `#4D303B` | Validación, deuda vencida y anulación |
| Advertencia | `#71501E` · `#FCF0DA` | `#F4CE83` · `#483C2A` | Operación pendiente o revisión |
| Información | `#235B72` · `#E6F1F7` | `#A8D9EB` · `#254552` | Contexto y avisos informativos |
| Neutro | `#425962` · `#EBF0F2` | `#C4D3DB` · `#304653` | Estado inactivo o cerrado |
| Deshabilitado | `#536B77` · `#EAF0F3` | `#AABDC7` · `#283E49` | Control temporalmente indisponible |

## Tokens y componentes

- [design-tokens.css](../../static/css/design-tokens.css) define los tokens `--stockex-*`, las variantes `data-bs-theme` y alto contraste. Los alias transitorios mantienen compatibilidad con variables heredadas. La misma hoja adapta las variables globales de Bootstrap.
- [main.css](../../static/css/main.css) aplica los tokens a botones, campos, búsqueda, tablas, tarjetas, alertas, badges, dropdowns, modales, diálogos nativos, paginación, breadcrumbs, estados vacíos, carga y tooltips. Reúne los estilos útiles de `mejoras-ui.css`. [accesibilidad.css](../../static/css/accesibilidad.css) define el foco visible, el enlace de salto y la reducción de movimiento. Se retiró la hoja oscura duplicada.
- La tipografía usa Segoe UI y alternativas del sistema. El texto normal es de 1 rem, las etiquetas y el texto secundario de .875 rem, y los títulos de página de 1.5 a 1.875 rem. Los títulos de sección parten de 1.125 rem. Los importes y tablas operativas usan números tabulares.
- El ritmo de espaciado va de .25 a 2 rem, con radios de .375, .625 y .875 rem. Las sombras se reservan principalmente para menús, ayudas y superficies elevadas.
- En vistas nuevas deben usarse tokens semánticos, componentes Bootstrap adaptados y texto para identificar cada estado. Los teclados y lectores de pantalla requieren nombres descriptivos para controles con iconos. Toda tabla ancha debe desplazarse dentro de su región. Un selector asociado con JavaScript debe mantenerse al cambiar la presentación.

## Navegación y preferencias

La barra superior de 60 px muestra la sección, el selector de tema y el menú de cuenta. El lateral mide 232 px expandido y 68 px plegado con la tipografía predeterminada. Prioriza Inicio, POS, Historial, Caja, Fiados, Productos y Clientes, con accesos de gestión según los permisos que ya usa Django. El menú de cuenta conserva Dashboard, favoritos, ayuda, idioma, accesibilidad, copias de seguridad cuando corresponde y salida con POST y CSRF. Productos apunta al catálogo existente de Inicio.

Por debajo de 992 px, el lateral funciona como offcanvas de Bootstrap. El foco entra al panel, permanece dentro mientras está abierto y regresa al control al cerrarlo con Escape. Los enlaces actualizan `aria-current` y el botón informa `aria-expanded`. La navegación queda visible en el flujo si JavaScript o Bootstrap no están disponibles.

`darkMode`, `stockexSidebarCollapsed`, `fontSize` y `altoContraste` guardan preferencias en `localStorage`. El documento las aplica antes de las hojas de estilo. Con almacenamiento bloqueado, los controles funcionan durante la página actual y recuperan sus valores predeterminados al recargar. Las operaciones pendientes siguen usando su mecanismo existente.

## Validación de contraste

Relaciones medidas con luminancia relativa WCAG 2.2. El umbral aplicado fue 4.5:1 para texto normal y 3:1 para foco y límites interactivos.

| Combinación | Claro | Oscuro |
| --- | ---: | ---: |
| Texto principal sobre superficie | 14.36:1 | 12.94:1 |
| Texto secundario sobre fondo | 5.12:1 | 9.84:1 |
| Enlace sobre superficie | 6.90:1 | 5.95:1 |
| Enlace en hover / selección | 5.93:1 / 5.76:1 | 4.93:1 / 5.01:1 |
| Texto de acción principal / hover | 6.90:1 / 4.81:1 | 6.90:1 / 4.81:1 |
| Foco sobre superficie | 6.90:1 | 5.95:1 |
| Borde de control sobre superficie | 3.72:1 | 4.43:1 |
| Texto activo del lateral | 8.40:1 | 8.40:1 |
| Acento de estado activo del lateral | 3.86:1 | 3.86:1 |
| Éxito / error | 6.57:1 / 6.59:1 | 6.87:1 / 6.95:1 |
| Advertencia / información | 6.49:1 / 6.51:1 | 7.16:1 / 6.72:1 |
| Neutro / deshabilitado | 6.44:1 / 4.89:1 | 6.44:1 / 5.77:1 |

## Compatibilidad y pruebas

Python 3.11.18, Django 5.2.19, Bootstrap 5.3.9, Chromium 156 y PostgreSQL 15.20. Las plantillas conservan los selectores operativos, endpoints, permisos, validaciones y flujos financieros existentes.

| Suite completa | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria compartida | 327 | 6 |
| SQLite en archivo | 327 | 6 |
| PostgreSQL 15 | 332 | 1 |

Se ejecutaron `pip check`, `manage.py check`, `makemigrations --check --dry-run` y `scripts/check_lint.py`. La simulación de Google Apps Script pasó 8 pruebas. La validación de correo de cierre usó el doble local de la integración.

Las pruebas de Chromium con Django real cubrieron login, permisos de administrador y vendedor, permisos directos, preferencias, navegación móvil y por teclado, venta rápida y detallada, Fiados, abonos, apertura y cierre de Caja, historial, anulaciones, recuperación de operaciones, buscador, importación Excel y estado de correo. Se verificaron 80 combinaciones de pantalla, tema y resolución a 390, 768, 950, 1366 y 1920 px. Axe-core registró cero infracciones en 16 análisis WCAG de las pantallas iniciales en ambos temas. El zoom de Chromium al 200 % redujo el espacio efectivo de 1366 a 683 px sin desbordamiento de documento en las vistas revisadas.

La prueba específica está en [identidad-visual.mjs](../../tests/browser/identidad-visual.mjs). Usa un Django local inicializado con `tests.browser.punto_venta_django.preparar_datos()`. Al usuario sintético `pos-consulta` se le asignan directamente `consultar_cierres_caja`, `consultar_cuentas_por_cobrar` y `auth.view_user`. `STOCKEX_BROWSER_URL` indica la URL local y `STOCKEX_EXCEL_SINTETICO` permite probar un .xlsx con la hoja Productos. Se ejecuta con `node tests/browser/identidad-visual.mjs` y las mismas variables de Playwright de las otras pruebas de navegador.

## Rendimiento

Se midió el tema claro con el administrador sintético y 531 productos, Django local y los mismos recursos de Bootstrap e iconos para ambas revisiones. Los tiempos son medianas de cinco navegaciones con contextos nuevos de Chromium. Los tamaños son bytes de cuerpo sin compresión y los tiempos corresponden a `loadEventEnd`.

| Vista | HTML (B) | CSS total (B) | JS total (B) | HTTP | Carga (ms) | SQL en frío / caliente |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Inicio | 164630 → 156540 | 351184 → 366083 | 122809 → 119732 | 14 → 14 | 382 → 343 | 12 / 11 |
| POS | 28286 → 29627 | 359592 → 373548 | 143543 → 140466 | 15 → 15 | 345 → 307 | 6 / 6 |
| Caja | 23833 → 25250 | 352216 → 366247 | 137625 → 134548 | 15 → 15 | 348 → 321 | 12 / 12 |

El CSS propio de Inicio, POS y Caja creció en aproximadamente 14–15 kB por los tokens y el lateral. La consolidación conservó los recuentos HTTP. Se eliminaron 3077 B de JavaScript en cada vista. Los recuentos SQL coincidieron antes y después para los tres perfiles de prueba, incluidos Historial de ventas, Historial de Caja y Fiados. La búsqueda de productos emitió cero HTTP adicionales durante la escritura.

## Evidencias, limitaciones y STK-09B

El archivo de revisión acompaña la entrega con PNG de login, Inicio, POS, Caja, Fiados y navegación móvil antes y después en ambos temas. Incluye la navegación plegada, los resultados de axe-core, el zoom, el rendimiento y el recuento SQL. Las capturas y los datos sintéticos se conservan fuera de Git.

La revisión se hizo en Chromium local, con datos sintéticos y una copia de los recursos CDN existentes. La cobertura automatizada WCAG se limita a las pantallas revisadas. STK-09B puede ajustar densidad, jerarquía y organización de cada pantalla operativa. STK-09C podrá abordar los estilos específicos y la deuda técnica de módulos heredados fuera de esta etapa.
