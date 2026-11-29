# STK-09B1A · Usabilidad y seguridad del login

El formulario conserva la identidad azul petróleo y los temas de STK-09A. El botón de ojo usa los iconos `eye` y `eye-slash` de Bootstrap Icons. Cambia la visibilidad en el mismo campo y conserva su valor y selección. La contraseña empieza oculta, se oculta al enviar o salir de la página y conserva `autocomplete="current-password"`.

## Validación y accesibilidad

- Los campos requeridos muestran «Ingresa tu nombre de usuario.» e «Ingresa tu contraseña.» bajo el campo correspondiente. Django asocia cada error a su control con `aria-describedby` y `aria-invalid`. Tras el error se conserva el usuario y el campo de contraseña se renderiza vacío.
- «El usuario o la contraseña son incorrectos.» aparece como alerta general para usuario inexistente, contraseña errónea y cuenta desactivada. Los tres casos usan el flujo de `AuthenticationForm` y el backend de Django, con el mismo estado HTTP y sin consultas adicionales de existencia de cuenta.
- El ojo admite Tab, Espacio y Enter, muestra foco visible y actualiza su etiqueta y estado accesibles. Con JavaScript, el foco vuelve al primer campo inválido o a la alerta general tras una respuesta con errores. La advertencia de Bloq Mayús usa una región de estado y el formulario evita envíos duplicados mientras espera la navegación.
- Se mantienen CSRF, sesiones, protección de la contraseña en informes de error, `next` autorizado, pantalla inicial individual, bienvenida circular y cierre de sesión vía POST.

## Verificación

| Suite | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria compartida | 358 | 6 |
| SQLite en archivo | 358 | 6 |
| PostgreSQL 15 | 363 | 1 |

Nueve casos de Django cubren campos requeridos, equivalencia de errores, conservación del usuario, omisión de la contraseña en el HTML, sesión, redirecciones, pantalla inicial, loader y CSRF. Las comprobaciones de Django, migraciones, archivos estáticos, dependencias, Flake8 y Black también pasan.

La prueba de Chromium cubre los temas claro y oscuro a 390 y 1366 px, pegado, visibilidad y valor de la contraseña, teclado, Enter, envíos duplicados, Bloq Mayús y el flujo básico sin JavaScript. El aviso de Bloq Mayús se verifica con eventos sintéticos de Chromium. Para repetir la prueba, preparar datos sintéticos con `tests.browser.punto_venta_django.preparar_datos()` en una base temporal, iniciar Django local y ejecutar `node tests/browser/usabilidad-login.mjs`. Se puede configurar `STOCKEX_BROWSER_URL` para el servidor, `STOCKEX_CAPTURAS` para guardar los PNG y `POS_CDN_LOCAL` para servir copias locales de los recursos del CDN, con las comprobaciones de integridad del navegador activas.

## Limitaciones y STK-10

Sin JavaScript funcionan el envío y las validaciones del servidor. El ojo, la advertencia de Bloq Mayús y la prevención de envíos duplicados dependen de JavaScript. El aviso de Bloq Mayús requiere eventos de teclado que informen el estado del modificador mientras el campo de contraseña tiene foco.

El login web carece de un límite de intentos en el código revisado. Los límites configurados en Django REST Framework se aplican a la API. Evaluar e implementar protección contra intentos reiterados del login web queda pendiente para STK-10.
