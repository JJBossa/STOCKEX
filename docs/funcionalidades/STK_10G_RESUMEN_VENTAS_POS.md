# STK-10G — Ventas de mi caja en el POS

El vendedor puede comprobar desde el POS cuánto vendió en su turno, cómo se pagaron esas ventas y cuáles fueron las últimas operaciones. El formulario queda disponible para la siguiente venta mientras se actualiza el panel.

## Alcance de los importes

Cada lectura toma la `SesionCaja` abierta cuyo propietario es el usuario autenticado y filtra `Venta` por esa sesión y por el mismo vendedor. El administrador que vende desde su propio POS tiene el mismo alcance. La medianoche no reinicia el acumulado. Una apertura nueva empieza su propio resumen.

El total usa `Venta.total` y la misma condición de vigencia que el historial (`cancelada=False`). Una venta de $5.000 pagada con $10.000 suma $5.000. Efectivo, tarjeta, transferencia y fiado concilian con el total junto a «Otros históricos», que se muestra si existen ventas vigentes mixtas o de métodos antiguos. Las barras usan la proporción del total cuando ambos importes son positivos. Los importes se muestran con todos sus dígitos.

El panel incluye fiados. Los abonos, el efectivo inicial, los ingresos y retiros, las cotizaciones y las ventas anuladas quedan fuera del acumulado. Gestión de Caja sigue mostrando el efectivo esperado. Las últimas cinco ventas se ordenan por fecha e identificador descendentes e incluyen las anuladas con una etiqueta. Las horas se muestran en `America/Santiago`. Los números largos conservan la referencia completa para lectores de pantalla y en el texto emergente del puntero.

## Contrato de lectura

`GET /pos/resumen-caja/` exige la sesión Django con arranque vigente, una cuenta activa, `inventario.registrar_venta` e `inventario.view_venta`. El cliente envía `X-Stockex-Account` y la referencia de la sesión compartida en `X-Stockex-Session`. El servidor toma la identidad de la sesión e ignora parámetros de caja o usuario. La respuesta es privada con `Cache-Control: no-store`. El POS sigue disponible para un perfil con permiso de registrar y sin permiso de consultar ventas.

| Campo | Formato |
| --- | --- |
| `usuario_id` | Cadena con el identificador de la cuenta que obtuvo la respuesta. |
| `abierta` | Booleano. |
| `sesion_caja_id`, `version_resumen` | Entero y UUID opaco. Ambos son `null` cuando no hay caja. |
| `consultado_en` | Marca de tiempo ISO 8601. |
| `resumen` | Objeto con `total`, `cantidad`, `pagos` y `recientes`. Vale `null` cuando no hay caja abierta. |
| `resumen.total` y `resumen.pagos` | Cadenas decimales de enteros CLP. `pagos` contiene `efectivo`, `tarjeta`, `transferencia`, `credito` y `otros` si aplica. |
| `resumen.cantidad` | Número de ventas vigentes. |
| `resumen.recientes` | Hasta cinco elementos con `id`, `numero_venta`, `fecha`, `metodo`, `total` y `cancelada`. `metodo` contiene la etiqueta para mostrar. |

Una consulta sin sesión redirige al ingreso. Una referencia distinta, una cuenta no coincidente o la falta de permiso reciben `403`. Una lectura temporalmente indisponible responde `503`. La consulta de estado `/pos/estado-caja/` conserva su contrato y sigue disponible aunque falle el panel.

## Actualización y coherencia

La carga del POS incluye la primera instantánea en el HTML cuando se obtiene correctamente. La actualización usa cuatro consultas de datos con caja abierta. Identifica caja y versión, agrega con `resumir_ventas()`, obtiene cinco ventas y vuelve a leer caja y versión. Si cambian entre lecturas, repite el conjunto una vez y devuelve `503` si el cambio persiste. La caja cerrada requiere una sola consulta. Este control funciona con lecturas confirmadas de PostgreSQL y SQLite, sin bloquear filas de escritura. Aprovecha que registro, anulación y limpieza autorizada actualizan `version_resumen` en la misma transacción. Detecta un cierre o una apertura comparando la caja activa. Las sumas se ejecutan en la base de datos y viajan como cadenas para conservar su exactitud al formatearlas con `BigInt`.

Después de una confirmación válida, el POS termina el flujo de registro y consulta el panel por separado. Una venta nueva se destaca durante seis segundos cuando su identificador aparece entre las recientes, con el texto «Registrada». Una recuperación conserva el mensaje de venta recuperada y la misma clave financiera. Si se pierde el POST, la aparición de una venta en el resumen no resuelve el intento pendiente. El vendedor debe recuperarlo con su clave original.

El panel consulta al confirmar, recuperar, consultar manualmente el estado de Caja y volver a una pestaña tras validar la sesión. `BroadcastChannel` comunica únicamente una señal de cambios en ventas o caja, y las pestañas consultan el servidor con sus propios permisos. Las señales próximas se agrupan. Las nuevas solicitudes cancelan las antiguas y el cliente también verifica la identidad de la solicitud activa antes de presentar datos. Al conocer un cambio de caja, limpia la instantánea anterior y conserva la revisión existente del borrador. Si falla un refresco, mantiene el último estado válido, lo marca como desactualizado y ofrece «Actualizar resumen». Una referencia de sesión inválida oculta los datos y activa la comprobación de sesión compartida.

Los navegadores sin `BroadcastChannel` conservan el refresco por visibilidad y la consulta manual. Las ventas de otro dispositivo aparecen en la siguiente consulta autorizada. El panel no depende de consultas periódicas ni servicios adicionales.

## Interfaz

En escritorio, el formulario ocupa cerca del 60 % y el panel cerca del 40 % del ancho disponible. La distribución considera el tamaño real del contenido. En venta detallada, cuando el formulario necesita más ancho, el panel pasa a una franja superior plegable. En teléfonos, el total y el conteo se mantienen visibles y se pueden desplegar el desglose y las últimas ventas. «Ver historial de ventas» usa la consulta contextual para mantener el borrador. Se conservan el foco de entrada, Ctrl+Enter, los tokens de STOCKEX y los temas claro y oscuro.

## Aceptación en producción

Una vez desplegada una versión aprobada, abrir el POS con una cuenta operativa autorizada. Comparar total, cantidad y desglose con ventas conocidas de la caja activa, utilizar «Ver historial de ventas» con un borrador y regresar al formulario. En una operación legítima, verificar que el foco vuelva a la entrada y el resumen muestre la venta confirmada. En otro panel del mismo navegador, comprobar el refresco al regresar al POS y después de un cambio operativo de caja. En teléfono, revisar plegado, despliegue y acceso al registro. Si se necesita simular una caída o registrar datos ficticios, usar un entorno de pruebas desechable.

Las mediciones, resultados, limitaciones de navegador y capturas están en [STK_10G_PROGRESO.md](../calidad/STK_10G_PROGRESO.md).
