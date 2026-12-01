# STK-10E3 · Progreso y entrega

Rama `feat/stk-10e3-correos-cierre-caja`, desde `ec671377ee772eb07bbabd3048d1e8fd2f3cf75b`. Se verificó que `origin/main` incorpora `2b7706f1ec965a0e0db971919fb671ab5b4d3132` de STK-10E2 y que sus árboles coincidían. Se reutilizó la preparación de Python 3.11.18 y Tesseract con bases desechables.

| Etapa | Resultado |
| --- | --- |
| Revisión | Se conservaron el cierre financiero, la escritura atómica en la outbox, la API HMAC, el diario de Apps Script y el procesamiento compartido con documentos. |
| Mensaje | Se reorganizaron conciliación, ventas y abonos, con total vendido y estado visibles al inicio. La versión histórica parcial conserva los importes disponibles y muestra los campos ausentes explícitamente. |
| Operación | Se documentaron las dos banderas, la capacidad y la propuesta de retención. |
| Esquema | Sin migraciones nuevas. Se conserva la migración `0035` de STK-10E2. |
| Aceptación y activación | Pendiente la revisión humana en el entorno de La Previa. La configuración del propietario y el primer correo controlado corresponden a STK-11B. |

## Verificación

| Suite final | Aprobadas | Omitidas |
| --- | ---: | ---: |
| SQLite en memoria | 544 | 16 |
| SQLite en archivo | 544 | 16 |
| PostgreSQL 15.20 | 559 | 1 |
| Chromium con Django real · Caja | 18 | 0 |
| Chromium con Django real · documentos de STK-10E2 | 3 | 0 |
| Apps Script simulado | 12 | 0 |

- Pruebas focalizadas de cierres y documentos sobre SQLite en memoria. 40 aprobadas y una omitida por requerir PostgreSQL.
- En Apps Script se comprobó cuota, fallo antes y después de invocar Gmail, confirmación perdida, diario y PDFs de STK-10E2.
- Reinicio de Django real con SQLite en archivo entre autorización y confirmación. El nonce siguió consumido, la autorización siguió siendo única y ambas confirmaciones del mismo envío devolvieron éxito sin volver a reservarlo.
- El escenario de correo en Caja verifica el encabezado actualizado, el estado escrito y las tres filas de total recibido. También conserva la comprobación de estados, permisos y recuperación sin JavaScript.
- Comprobaciones estáticas. Pasaron dependencias, Django `check`, `check --deploy` con configuración de prueba, `makemigrations --check --dry-run`, `migrate` sobre SQLite temporal, `collectstatic`, Flake8, Black, sintaxis de Apps Script y `git diff --check`.

## Ejemplos de conciliación

Los ejemplos se renderizaron con la plantilla de Django, con datos sintéticos y destinatarios de prueba. Se verificaron las tres clasificaciones a 320, 390 y 1280 px. Chromium también mostró el caso histórico parcial a 320 px con una observación de 500 caracteres, sin desbordamiento horizontal y sin incidencias en las comprobaciones WCAG A/AA de axe-core.

| Estado | Ejemplo HTML |
| --- | --- |
| Caja cuadrada · $0 de diferencia | [Ver correo](stk_10e3_ejemplos/cierre-cuadrado.html) |
| Sobrante · $750 de diferencia | [Ver correo](stk_10e3_ejemplos/cierre-sobrante.html) |
| Faltante · −$1.300 de diferencia | [Ver correo](stk_10e3_ejemplos/cierre-faltante.html) |

[Captura de escritorio](stk_10e3_ejemplos/capturas/cierre-escritorio.png) · [Captura móvil](stk_10e3_ejemplos/capturas/cierre-movil.png)

## Rendimiento local

Se renderizaron las versiones HTML y texto para los mismos tres cierres en el commit base y en la rama. Cada medición usa 15 calentamientos y 90 muestras locales, con SQLite y los envíos ya cargados. El tamaño corresponde a ambas versiones serializadas en JSON.

| Métrica | Base | Rama |
| --- | ---: | ---: |
| Mediana | 0,451 ms | 0,398 ms |
| Percentil 95 | 0,699 ms | 0,507 ms |
| Consultas SQL del render | 0 | 0 |
| Tamaño máximo de la muestra | 9.130 B | 10.736 B |

La muestra permanece dentro del límite de 64.000 caracteres del contrato de cierre. El cambio se ejecuta al reservar un correo. El registro financiero conserva su ruta y sigue haciendo cero llamadas externas. La medición excluye red, arranque de Render y ejecución de MailApp.

## Propuesta de PR

**Título** · STK-10E3 · Mejorar el correo automático de cierre de caja

**Descripción** · Reorganiza el resumen HTML y de texto plano para destacar el total, la conciliación y el dinero recibido. Presenta valores históricos parciales y conserva la instantánea, los cálculos, la outbox y el contrato compartido con documentos. Añade ejemplos sintéticos, regresiones y la guía de activación para STK-11B.
