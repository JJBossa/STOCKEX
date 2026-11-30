# STK-10C · Auditoría de seguridad de STOCKEX

Base f8d83d3d2d31de3509d559caaa694228a3b07dc3, que incluye STK-10B mediante el PR #25. Rama fix/stk-10c-auditoria-seguridad.

## Alcance y método

Se partió de STK-01A/B, STK-09B1A/B/C/D, STK-09B3 y STK-10A/B. Se revisaron las rutas raíz, HTML, Django Admin, AJAX, REST e integraciones. Para las rutas sensibles y una muestra de las secundarias se contrastaron decoradores, permisos efectivos, ámbito de consultas, fuente de escrituras y tratamiento de datos. Se buscaron usos de HTML dinámico, excepciones a CSRF, SQL dinámico, operaciones por GET, rutas de archivos, errores técnicos y configuración de seguridad. Las pruebas emplearon datos sintéticos y bases desechables. Los envíos de correo se validaron en simulación.

## Matriz de permisos

«Sin permiso» incluye permisos retirados en una sesión existente. Un usuario desactivado pierde el acceso autenticado en la siguiente solicitud. El acceso depende del permiso efectivo y, cuando corresponde, del objeto.

| Rutas y módulo | Anónimo o cuenta desactivada | Vendedor autorizado | Vendedor sin permiso | Administrador y alcance |
| --- | --- | --- | --- | --- |
| Login, logout, verificación de sesión, obtención JWT y login de Django Admin | Puede entrar al formulario. Verificación privada denegada. | Autenticación y cuota común. | Acceso a módulos autorizados. | Django Admin exige personal activo y permisos de modelo. Las sesiones se invalidan por salida o cambio de contraseña. |
| Catálogo, búsqueda global, autocompletado y REST de productos y categorías | Redirección o rechazo. | Lectura con permiso de catálogo o categoría. | Rechazo específico o resultados filtrados. | Control de rol y modelo para escritura. |
| POS, ventas, historial, tickets, anulación y REST de ventas | Redirección o rechazo. | Permisos de venta, consulta y anulación sobre su ámbito. | Operación denegada. | Historial según permiso y alcance. El REST de ventas es de lectura. |
| Caja, movimientos, cierre, historial, supervisión y correo administrativo | Redirección o rechazo. | Actúa sobre su caja. | Operación denegada. | Supervisión y correo con permisos propios. Se conserva actor y sesión de las recuperaciones. |
| Fiados, abonos, alta rápida y clientes | Redirección o rechazo. | Clientes y deudas compartidos según permisos. | Operación denegada. | Alta, edición y consolidación con permisos. Las ventas vinculadas se filtran por vendedor. |
| Importar Excel y comprobantes | Redirección o rechazo. | Sin acceso en el rol habitual. | Denegado. | Alta y cambio de producto, alta de categoría y ámbito administrativo. Vista previa y comprobante por responsable. |
| Estadísticas, cuentas, usuarios y preferencias | Redirección o rechazo. | Cuenta y preferencias propias. | Gestión de otras cuentas denegada. | Permisos de consulta y administración. Restricciones sobre cuentas privilegiadas. |
| Mantenimiento y compatibilidad financiera heredada | Redirección o rechazo. | Sin permiso operativo habitual. | Denegado. | Permisos explícitos, flag y confirmación. Las escrituras financieras heredadas siguen suspendidas. |
| Facturas, cotizaciones, proveedores, reportes, ajustes, compras, almacenes, impresiones, exportaciones, copias y auditoría | Rutas protegidas por sesión. | Acceso según módulo y acción. | Rechazo donde existe permiso explícito. | Se mantienen los controles de rol o modelo de las rutas secundarias. La cobertura de estas rutas fue parcial. |
| Notificaciones y favoritos | Redirección o rechazo. | Ámbito propio y filtros de visibilidad. | Las restricciones de datos siguen aplicándose. | Ámbito por cuenta y permisos aplicables. |
| OpenAPI, Django Admin, i18n y archivos de desarrollo | Acceso según finalidad. Idioma y esquema tienen alcance propio. | REST exige autenticación y permiso del recurso. | Operación denegada en recursos protegidos. | Django Admin exige personal activo. Los archivos de desarrollo dependen de DEBUG. |
| Integración de correo de cierre | La firma autentica independientemente del navegador. | Sesión web insuficiente para la integración. | Sesión web insuficiente. | La recuperación administrativa tiene permisos propios. HMAC-SHA256, HTTPS, fecha, nonce y reserva. |

## Hallazgos

| ID | Módulo | Riesgo | Prioridad | Evidencia | Corrección | Prueba | Estado |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 10C-01 | DOM de catálogo | Datos del catálogo podían convertirse en nodos HTML. | P1 | Inserciones dinámicas en búsqueda y formularios. | DOM textual o escape de texto y separación de manejadores. | Chromium presenta un nombre sintético con marcado como texto literal. | Corregido |
| 10C-02 | Ajustes, transferencias y reportes | Métodos de lectura podían alcanzar cambios de estado o ejecutar reportes. | P1 | Los manejadores no exigían POST. | POST con CSRF y formularios en los accesos correspondientes. | Django verifica rechazo de GET y de POST sin CSRF. | Corregido |
| 10C-03 | Autenticación | La protección contra intentos repetidos dependía del recorrido y del proceso. | P2 | Revisión de login web, Admin y JWT. | Cuota persistente. Una autenticación válida devuelve su cupo. | Agotamiento, otra dirección, expiración y concurrencia PostgreSQL. | Corregido |
| 10C-04 | Sesión | Una pestaña restaurada podía seguir mostrando datos ya entregados a una sesión anterior. | P2 | Revisión de caché y eventos de restauración. | Respuestas privadas sin almacenamiento y revalidación de la sesión al volver a mostrar la página. | Django verifica la referencia con cierre y segunda cuenta. Chromium cubre dos pestañas. | Corregido en los recorridos cubiertos |
| 10C-05 | Búsquedas y exportaciones | Búsquedas heredadas omitían el permiso del catálogo y algunos errores devolvían detalle técnico. | P2 | Comparación con el catálogo y revisión de errores. | Permisos por módulo y mensaje genérico en cliente. | Permiso concedido y retirado y error sintético de base. | Corregido |
| 10C-06 | Notificaciones | Una lectura podía modificar el estado. | P2 | Revisión de métodos de actualización. | POST con CSRF y filtros de visibilidad también en escritura. | Django comprueba métodos, ausencia de escritura y propiedad. | Corregido |
| 10C-07 | Configuración | Orígenes locales activos en producción y cookie de idioma sin Secure. | P3 | Lectura de ajustes. | Orígenes explícitos en producción y cookie segura. | Comprobación local con DEBUG=False. | Corregido |

## Sesiones, autenticación y migración

La referencia de sesión es un HMAC que sirve para comparar la sesión de una página renderizada. Carece de valor como credencial. Al volver a mostrar o restaurar una página puede realizarse una consulta de vigencia, sin sondeo ni consultas por pulsación. Las escrituras conservan CSRF, permisos y comprobaciones de cuenta. Las claves de recuperación siguen asociadas a su actor. Se conserva la compatibilidad de sesiones ya emitidas por el backend anterior.

El backend común reserva en base de datos un cupo para el par de dirección observada e identidad normalizada. El límite es diez en cinco minutos, incluidas las autenticaciones en curso. Una autenticación válida devuelve un cupo. Se usa REMOTE_ADDR y una clave HMAC, sin persistir la dirección o el identificador en claro. La ventana y la limpieza oportunista limitan la vigencia de los registros. La migración aditiva 0032 crea la tabla sin modificar cuentas ni registros comerciales. La base compartida mantiene la cuota entre procesos de Gunicorn.

## Archivos, API, correo y dependencias

- Excel mantiene límites, validación ZIP/XML, formatos XLSX/XLSM, firmas y comprobante atómico. El lector no ejecuta macros. Su excepción externa a CSRF permite instalar el límite antes de la comprobación interior.
- El consumidor de correo de cierre usa HTTPS, HMAC con comparación constante, vigencia y nonce persistente. Su excepción CSRF corresponde a la autenticación independiente. Se conservaron reservas, confirmaciones y recuperación.
- Los locks conservan sus versiones y hashes. CI usa permisos de lectura y acciones fijadas por commit. PyPI devolvió cero avisos y cero omisiones para 64 distribuciones instaladas y 61 entradas aplicables del lock de aplicación. El servicio npm devolvió cero avisos para las versiones directas consultadas. Cuatro recursos CDN en plantillas coincidieron con su SHA-384. Quedan fuera paquetes nativos, bibliotecas embebidas y servicios desplegados.
- El árbol versiona el ejemplo de variables de entorno. La búsqueda dirigida de patrones de claves privadas y tokens de GitHub se limitó a nombres de archivo. El historial y las configuraciones de producción requieren verificación independiente.

## Riesgos residuales y seguimiento

- El límite por par atenúa intentos repetidos desde una fuente. Las fuentes distribuidas y las direcciones compartidas requieren controles complementarios en el borde. STK-11B debe verificar qué origen recibe la aplicación y cómo el proxy establece HTTPS.
- Una página abierta que ya recibió información puede conservarla hasta que el navegador entregue un evento de reactivación o se haga otra solicitud. La verificación de pestañas complementa CSRF y permisos. Las operaciones pendientes conservan sus claves originales.
- La primera pasada cubrió las rutas sensibles y una muestra de las secundarias. La ampliación posterior se detalla en el cierre de cobertura.
- Para STK-10D quedan la aceptación con vendedores, el lector físico y pruebas de jornada. Para STK-11B quedan TLS, orígenes CSRF, hosts permitidos, HSTS, rotación de claves, cadena de confianza del proxy, cifrado de PostgreSQL, copias, restauración y registros de producción. La revisión de despliegue utilizó configuración local sintética.

## Validación y rendimiento

| Suite | Base aprobadas / fallidas / omitidas | Rama aprobadas / fallidas / omitidas |
| --- | ---: | ---: |
| SQLite en memoria compartida | 429 / 0 / 13 | 434 / 0 / 14 |
| SQLite en archivo | 429 / 0 / 13 | 434 / 0 / 14 |
| PostgreSQL 15.20 | 441 / 0 / 1 | 447 / 0 / 1 |
| PostgreSQL, selección de seguridad, recuperación y concurrencia | — | 106 / 0 / 1 |
| Google Apps Script simulado | — | 8 / 0 / 0 |

La nueva omisión en SQLite corresponde a la prueba de cupos concurrentes en PostgreSQL. La omisión en PostgreSQL corresponde a contención específica de SQLite. Pasaron pip check, las comprobaciones de Django y de migraciones, check --deploy con configuración sintética, collectstatic, compilación de plantillas, lint, sintaxis JavaScript y git diff --check.

El banco de STK-09C usó 30 mediciones por recorrido en PostgreSQL local. Se mantuvieron los recuentos SQL de apertura POS, catálogo, caja, venta rápida, venta detallada, cierre y recuperación en 6, 5, 9, 12, 14, 13 y 7, respectivamente. En el login local de prueba, la mediana fue 150,22 ms en la base y 147,66 ms en la rama. El recorrido pasó de 10 a 13 consultas por la cuota de autenticación.

En Chromium, la apertura inicial del POS pasó de 15 a 16 solicitudes por el script de sesión. El buscador conservó 9.479 bytes y cero solicitudes HTTP durante la búsqueda instantánea y el cambio de cantidades. El HTML creció 234 bytes. Las medianas observadas fueron 162,1 y 190,6 ms en carga y 16,7 y 16,8 ms en refresco visual. Se midieron en procesos locales con distinta carga. Son observaciones del entorno de prueba y no estimaciones del despliegue.

Pasaron nueve guiones de Chromium 156 con Django real. Cubrieron login, POS, caja y fiados, anulación, historial, importación y avisos, mantenimiento, experiencia del vendedor y estadísticas. En la primera pasada, el cambio real de cuenta entre dos pestañas se ensayó en POS. La ampliación posterior se registra en el cierre de cobertura. Los dos hallazgos P1 identificados quedaron corregidos en el alcance revisado.

## Cierre de cobertura desde df34f29

| Área | Escenario y evidencia | Resultado |
| --- | --- | --- |
| Sesión entre pestañas | Dos administradores con permisos equivalentes en dos pestañas del mismo contexto Chromium. Se capturaron cuerpos y referencias de la cuenta A desde las pantallas correspondientes. Se enviaron desde su pestaña anterior con la sesión de B, con la revalidación pendiente y tras HTTP 503. | Se denegaron los 14 envíos de apertura, ingreso, retiro, cierre, venta fiada, abono, alta rápida, anulación, alta y edición de cliente, consolidación, mantenimiento, alta de usuario y Excel. La instantánea de los modelos operativos y administrativos siguió idéntica. |
| Identidad en servidor | Se enviaron operaciones JSON ligadas a A y formularios con referencias firmadas de A, esta vez con CSRF vigente de B. | El servidor denegó las operaciones JSON, el alta de cliente, la consolidación, el mantenimiento y la confirmación del Excel. La denegación no dependió de la pantalla. |
| Expiración, revocación y recuperación | Se venció la sesión en la base, se retiró el permiso de editar clientes y se regresó a la cuenta original después del cambio A → B → A. | El servidor denegó los intentos sin sesión o permiso. A recuperó el mismo ingreso por su clave y pudo leer su comprobante de Excel. B recibió 404 al consultarlo. Se comprobó que no se duplicara la escritura. |
| Revalidación visual | Desconexión inducida, fallo HTTP 503, restauración simulada con eventos de navegador, respuesta 204 retrasada y retorno de la conexión. | Antes del ajuste, el cuerpo podía quedar oculto sin orientación. Ahora hay estado visible y botón de reintento. El evento de reconexión permite retomar la comprobación. Al ocultar o suspender la pestaña se cancela la comprobación anterior y su respuesta tardía carece de efecto. |
| Matriz secundaria | 29 lecturas prueban visitante, vendedor, administrador y sesión de una cuenta desactivada. 14 escrituras verifican CSRF. Los casos con objetos comprueban facturas, compras, cotizaciones HTML/REST, permisos revocados y escritura de favoritos. | Se corrigieron lecturas de facturas y compras con mero inicio de sesión. Proveedores exige rol administrativo y permisos por lectura y modificación. Escáner de facturas, impresión de precios, exportación de catálogo y favoritos exigen permiso de catálogo. Se conservaron los accesos compartidos de almacén y las escrituras financieras suspendidas. |
| Cuota de autenticación | Se alternaron solicitudes reales de login web, Django Admin y obtención JWT hasta consumir una única cuota. Se probaron credenciales correctas durante el bloqueo y tras expirar. Se inyectó un error de base de datos en la reserva. | Los tres caminos respetaron el backend compartido y el backend legado no recibió los intentos denegados. Ante el fallo temporal no se obtuvo sesión ni credencial. Los accesos se recuperaron al restablecer la base. La prueba concurrente de PostgreSQL conserva su cobertura. |

Los cambios de método y cuenta se comprobaron con solicitudes controladas de Chromium y con Django. Las pantallas de A se abrieron una por una y se reprodujeron sus envíos capturados desde la pestaña anterior. La prueba de restauración dispara eventos de forma determinista y no presupone que cada navegador use la misma caché. La muestra de revocación en una pestaña abierta cubre edición de cliente. Las restantes rutas secundarias mantienen sus reglas de rol o permiso ya documentadas. Esta matriz no equivale a probar cada combinación de acción y objeto.

La cuota sigue dependiendo de la dirección observada y la identidad normalizada. Las redes compartidas pueden agotar temporalmente el cupo de un par. Las fuentes distribuidas y la configuración real del proxy y los límites en el borde quedan para STK-11B. La validación cruzada por dispositivos y la jornada de aceptación quedan para STK-10D. El cierre no requiere migraciones adicionales ni cambios en servicios financieros o entornos desplegados.

### Validación del cierre

| Suite del cierre | Aprobadas | Fallidas | Omitidas |
| --- | ---: | ---: | ---: |
| SQLite, memoria compartida, completa | 484 | 0 | 14 |
| SQLite, archivo, completa | 484 | 0 | 14 |
| PostgreSQL 15.20, completa | 497 | 0 | 1 |
| SQLite, selección de seguridad, permisos, sesiones y concurrencia | 153 | 0 | 4 |
| PostgreSQL 15.20, misma selección | 156 | 0 | 1 |

Chromium con Django real aprobó los guiones de [sesiones entre pestañas](../../tests/browser/sesiones-stk10c.mjs), POS y Caja. Pasaron pip check, los controles de Django y de migraciones, check --deploy con ajustes sintéticos, collectstatic, lint, sintaxis JavaScript y git diff --check. Las omisiones corresponden a pruebas específicas del motor contrario. El guion de sesiones crea y elimina su propia base temporal y genera una clave Django sintética para la prueba.
