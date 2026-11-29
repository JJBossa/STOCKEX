# STK-09B1C · Cajas independientes por vendedor

## Propiedad e historial

Cada usuario puede abrir una caja propia. `SesionCaja.propietario` es una referencia protegida a la cuenta operadora. La apertura, los movimientos, las ventas, los abonos y el cierre conservan sus responsables. Una restricción parcial impide dos sesiones abiertas para un propietario y una segunda restricción exige propietario para toda sesión abierta.

`0027_cajas_independientes` comprueba el cierre de la caja compartida, agrega el campo de propiedad, conserva en NULL la propiedad de las sesiones históricas, sustituye la unicidad global y concede `inventario.supervisar_cajas` al grupo Administrador. NULL identifica una caja compartida histórica. Las ventas conservaron la sesión y el vendedor originales. Movimientos, abonos, anulaciones, instantáneas y correos conservan sus vínculos y valores.

## Operación y permisos

**Mi caja** usa la sesión de la cuenta autenticada en Inicio, POS, Caja y Abonos. Abrir sesión de usuario y abrir caja son acciones independientes. Caja aplica permisos de Django y verifica la propiedad en servidor. Los IDs ajenos quedan fuera del alcance de la operación incluso con el permiso ordinario de cierre o movimiento. Las operaciones históricas confirmadas de una caja compartida se recuperan solo por su actor y clave originales.

**Supervisión de cajas** muestra cajas abiertas, propietario, fecha y resumen. Consultar el historial cerrado requiere además `inventario.consultar_cierres_caja`. El administrador abre y opera su propia caja. El cierre de una caja ajena se reserva para una futura operación excepcional con autorización y auditoría específicas.

Ventas rápidas, detalladas y fiadas usan la caja del responsable. Los clientes y su deuda siguen compartidos. Un abono cobrado por otro vendedor afecta solo su caja y el saldo de la cuenta. El límite cero sigue significando crédito ilimitado. La anulación autorizada afecta solo la caja original y respeta el cierre y las reglas de abonos. La conciliación consulta los registros de cada sesión y persiste su huella, diferencia e instantánea. Un cierre confirmado encola su correo cuando la integración está habilitada. El mensaje nuevo identifica al propietario con el nombre congelado durante el cierre, ya que la apertura individual siempre la realiza el propietario.

## Solicitudes y concurrencia

El POS recibe el identificador de sesión activa junto con el estado, en el HTML inicial y en la actualización explícita. Ventas y abonos incluyen `sesion_caja_id`. Movimientos y cierres llevan el identificador en la ruta. El servidor valida la sesión después de intentar recuperar el resultado original y dentro de la transacción financiera. Una solicitud nueva sin sesión explícita se rechaza, incluso si existe otra caja abierta. Las solicitudes anteriores a 0027 solo pueden recuperar resultados confirmados con el cuerpo y la clave originales.

Tras detectar un cambio de caja, el POS conserva el borrador y exige revisar para la nueva sesión y confirmar de nuevo. Abonos actualiza el saldo y muestra la sesión antes de la siguiente confirmación. Un intento de resultado incierto conserva su cuerpo, clave y sesión original. Las escrituras nuevas esperan el mismo bloqueo financiero global que usa el POS, Caja y Fiados. PostgreSQL bloquea la fila técnica y SQLite adquiere el bloqueo de escritura; en SQLite compartido la contención temporal puede producir 503 y se recupera con el mismo intento. Esta estrategia serializa escrituras breves para proteger límites de crédito, saldos, cierres y anulaciones entre cajas. No hay polling.

## Procedimiento previo al despliegue

1. En la versión anterior, coordinar el fin de las operaciones y recuperar los intentos pendientes en los dispositivos habituales. Conciliar y cerrar la caja compartida con el formulario existente.
2. Con acceso autorizado al entorno, ejecutar `python manage.py comprobar_transicion_cajas` con la misma base que usará `migrate`. Un código de salida distinto de cero indica que se debe corregir el estado antes de desplegar.
3. Mantener pausada la escritura y retirar los procesos de la versión anterior durante el cambio de esquema. La migración también verifica el estado bajo el bloqueo financiero y aborta ante una caja compartida abierta. No hay cierre ni reparto automático.
4. Una vez activa la versión nueva, recargar las pestañas de POS y Abonos. Cada operador abre su propia caja. Los intentos ya confirmados pueden recuperarse con su clave y cuerpo originales.

La reversión de 0027 solo se permite mientras no existan sesiones individuales. Revertir con sesiones individuales perdería su propiedad aunque estén cerradas. En ese caso se debe mantener el esquema y usar una corrección hacia adelante. La reversión permitida retira el permiso nuevo de supervisión.

## Pruebas y alcance siguiente

Las pruebas de Django verifican dos cajas, acceso directo a objetos, crédito y abonos compartidos, anulación y cierre de la caja original, recuperación y migración desde 0026. Chromium usa dos contextos autenticados independientes y cubre supervisión, cierres y borradores obsoletos en temas claro y oscuro a 390 y 1366 px.

La suite completa obtuvo 367 aprobadas y 6 omitidas en cada modalidad de SQLite y 372 aprobadas y 1 omitida en PostgreSQL 15. SQLite omite seis casos específicos de `SELECT FOR UPDATE`. PostgreSQL omite la prueba del error temporal de SQLite. Pasaron los recorridos de Caja y POS en Chromium, la instalación vacía con `migrate` repetido, las comprobaciones de Django, dependencias y estáticos, Flake8, Black y los ocho casos simulados de Google Apps Script.

La siguiente medición local usa Django Test Client, SQLite en archivo, operaciones sintéticas y la mediana de 20 solicitudes por recorrido después de 5 de calentamiento. Los tiempos incluyen la respuesta Django y excluyen la red y el navegador.

| Operación | Consultas SQL en ambas versiones | Base (ms) | STK-09B1C (ms) |
| --- | ---: | ---: | ---: |
| Apertura de caja | 8 | 2,83 | 3,32 |
| Apertura del POS | 3 | 2,30 | 2,75 |
| Estado de caja del POS | 3 | 0,91 | 1,09 |
| Venta rápida en efectivo | 10 | 2,90 | 3,30 |
| Abono | 11 | 5,39 | 6,10 |
| Pantalla de conciliación | 9 | 7,35 | 8,04 |
| Cierre de caja | 10 | 6,04 | 6,66 |

STK-09B2 podrá agrupar ventas por responsable y período y usar la sesión para el contexto operativo. Debe separar abonos de ventas al calcular totales y conservar el vendedor original de cada venta de la caja compartida. La comparación entre vendedores, el panel definitivo y el alcance de STK-10 quedan fuera de este cambio. STK-09C puede evaluar la granularidad del bloqueo con mediciones de contención.
