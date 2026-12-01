# STK-10E4B · Progreso y entrega

La rama `fix/stk-10e4b-navegacion-superior` parte de `0d6f7cf700f7fd06e6870e1fe5f349eccc0719b9`, que incorpora STK-10E4 mediante el PR 32. La skill de inicio de STOCKEX faltaba en el entorno. Se siguieron las instrucciones del repositorio y se usaron bases, cuentas y archivos sintéticos.

## Cambios

- Plantillas de la barra, paneles, cuenta y lateral en `templates/navegacion/`. Los enlaces comerciales de consulta conservan la pestaña de trabajo.
- Lecturas privadas del contador y el panel en `inventario/views_notificaciones.py`. Las acciones individuales y masivas actualizan la campana mediante `static/js/notificaciones.js` y `static/js/navegacion-superior.js`.
- Español único en `control_stock/settings.py` y `inventario/context_processors.py`. Se retiraron las rutas de selección y el estilo personalizado heredado de alto contraste.
- Pruebas de servidor y Chromium para navegación, accesibilidad, preferencias, permisos y operación comercial.

## Verificación

| Suite | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria | 565 | 17 |
| SQLite en archivo | 565 | 17 |
| PostgreSQL 15.20 | 581 | 1 |
| Apps Script simulado | 13 | 0 |

Los ensayos finales de Python usaron ajustes temporales con un hasher rápido para las cuentas sintéticas. Las pruebas focalizadas de navegación, sesiones, notificaciones y soporte pasaron también con los ajustes habituales. PostgreSQL emitió una advertencia al retirar la base de pruebas porque dos conexiones seguían abiertas. La suite terminó con código 0 y se retiró el contenedor desechable.

Chromium usó Django real y cuentas sintéticas. Se verificaron 320, 390, 768, 1024 y 1366 px, los temas claro y oscuro, perfiles de vendedor y administrador, teclado, Escape, foco, clic externo y reflujo con el texto al 150 %. Axe-core se ejecutó en los tres paneles a 320 y 1366 px en ambos temas. Los colores forzados del sistema se verificaron por separado en Chromium con la ampliación del texto.

Las pruebas de avisos cubren cero, uno y más de 99 avisos sin leer, cinco resultados con su estado, fallos, reintentos, marcado individual y masivo, revocación y aislamiento. La señal entre pestañas se comprobó con otra ventana y mediante un escenario emulado en el que la pestaña oculta aplaza la solicitud. La regresión de soporte usa fotografías sintéticas y una operación de POS pendiente. El formulario contextual y los enlaces a otra pestaña conservan el trabajo original. También pasaron las regresiones de identidad visual, cotizaciones, validaciones, notificaciones y recuperación de sesión.

Pasaron Django `check`, `check --deploy` con configuración de prueba, `makemigrations --check --dry-run`, Flake8, Black, sintaxis JavaScript y `git diff --check`. Esta etapa no agrega migraciones.

## Rendimiento

GET autenticados con el mismo conjunto sintético de SQLite para la base y la rama. Tamaños de HTML medidos con gzip local, sin latencia de red. El render de las ocho páginas mantuvo sus consultas SQL.

| Perfil y pantalla | SQL base → rama | HTML gzip base → rama | Estáticos locales base → rama |
| --- | ---: | ---: | ---: |
| Vendedor · Inicio | 10 → 10 | 4.891 → 5.309 B | 10 → 11 |
| Vendedor · POS | 6 → 6 | 7.425 → 7.897 B | 11 → 12 |
| Vendedor · Caja | 12 → 12 | 6.171 → 6.616 B | 11 → 12 |
| Vendedor · Notificaciones | 9 → 9 | 3.680 → 4.112 B | 9 → 10 |
| Administrador · Inicio | 12 → 12 | 5.887 → 6.267 B | 9 → 10 |
| Administrador · POS | 6 → 6 | 8.245 → 8.606 B | 11 → 12 |
| Administrador · Caja | 12 → 12 | 6.949 → 7.395 B | 11 → 12 |
| Administrador · Notificaciones | 9 → 9 | 4.437 → 4.820 B | 9 → 10 |

`navegacion-superior.js` agrega 7.060 B sin comprimir y 2.102 B gzip. La consulta asincrónica inicial del contador hizo seis consultas SQL en ambos perfiles, incluyendo sesión y permisos, y entregó 12 B de JSON con cero avisos. El centro aprovecha el contador de su HTML y evita esa solicitud inicial. El panel hizo siete consultas, con una consulta limitada a cinco filas. Una página visible solicita el panel al abrirlo, sin sondeo periódico.

| Recurso compartido | Bytes gzip base → rama |
| --- | ---: |
| `main.css` | 6.446 → 6.970 |
| `design-tokens.css` | 1.804 → 1.619 |
| `accesibilidad.css` | 518 → 582 |
| `dark-mode.js` | 1.957 → 1.882 |
| `soporte.js` | 2.937 → 3.039 |

## Capturas

| Perfil y pantalla | Claro | Oscuro |
| --- | --- | --- |
| Vendedor · móvil | [Antes](stk_10e4b_capturas/antes-vendedor-390-claro.png) · [Después](stk_10e4b_capturas/despues-vendedor-390-claro.png) | [Antes](stk_10e4b_capturas/antes-vendedor-390-oscuro.png) · [Después](stk_10e4b_capturas/despues-vendedor-390-oscuro.png) |
| Vendedor · escritorio | [Antes](stk_10e4b_capturas/antes-vendedor-1366-claro.png) · [Después](stk_10e4b_capturas/despues-vendedor-1366-claro.png) | [Antes](stk_10e4b_capturas/antes-vendedor-1366-oscuro.png) · [Después](stk_10e4b_capturas/despues-vendedor-1366-oscuro.png) |
| Administrador · móvil | [Antes](stk_10e4b_capturas/antes-administrador-390-claro.png) · [Después](stk_10e4b_capturas/despues-administrador-390-claro.png) | [Antes](stk_10e4b_capturas/antes-administrador-390-oscuro.png) · [Después](stk_10e4b_capturas/despues-administrador-390-oscuro.png) |
| Administrador · escritorio | [Antes](stk_10e4b_capturas/antes-administrador-1366-claro.png) · [Después](stk_10e4b_capturas/despues-administrador-1366-claro.png) | [Antes](stk_10e4b_capturas/antes-administrador-1366-oscuro.png) · [Después](stk_10e4b_capturas/despues-administrador-1366-oscuro.png) |

[Panel de notificaciones](stk_10e4b_capturas/despues-panel-notificaciones.png) · [Panel de soporte](stk_10e4b_capturas/despues-panel-soporte.png)

La revisión humana puede confirmar la experiencia con dispositivos y lectores de pantalla físicos. Los tamaños de pantalla y colores forzados se emularon en Chromium.

## Propuesta de PR

**Título** · STK-10E4B · Rediseñar la barra superior y simplificar la cuenta

**Descripción** · Separa notificaciones, soporte y cuenta. Agrega una campana privada con contador y reintentos, conserva las operaciones comerciales al consultar soporte y simplifica las preferencias a tema, tamaño de texto y atajos en español. Incluye pruebas responsive, de accesibilidad y de sesiones.
