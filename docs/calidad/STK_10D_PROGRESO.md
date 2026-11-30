# STK-10D · Avance

Base de trabajo `deee3a72342947f7af02090d98d3517e871c7591`. STK-10C se fusionó en el PR 26 e incluye `0b33964`. La migración inicial es `0032_limite_autenticacion`. Se revisaron las instrucciones disponibles y los documentos de las fases previas. El entorno no tiene una skill específica de inicio de STOCKEX.

| Bloque | Estado | Evidencia y siguiente paso |
| --- | --- | --- |
| A · Navegación | Implementación | Grupos con controles de permisos, módulo de compras en consulta y límites explícitos en Facturas, Devoluciones, Reportes y copias. |
| B · Cotizaciones | Implementación | Validación en servidor, permisos, reintentos y PDF. |
| C · Aceptación | Pendiente | Ejecutar recorridos completos con datos sintéticos y Chromium. |
| D · Entrega | Pendiente | Completar regresiones, mediciones, documentación y publicación de rama. |

Línea base ejecutada desde el commit inicial con datos sintéticos. SQLite en memoria 484 aprobadas, 14 omitidas. SQLite en archivo 484 aprobadas, 14 omitidas. PostgreSQL 15 497 aprobadas, 1 omitida.
