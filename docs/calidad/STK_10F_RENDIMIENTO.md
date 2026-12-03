# STK-10F · Rendimiento y concurrencia

Mediciones en PostgreSQL 17.12 local, Python 3.11.18 y Django 5.2.19 sobre Debian 13, con una cuota de dos CPU y 8 GiB de memoria para el entorno. La herramienta crea 531 productos, 11 categorías, 26 clientes sintéticos, un vendedor y un administrador. Distribuye ventas rápidas, detalladas, históricas, fiadas y anuladas, con cantidades variables de ítems, costos incompletos, abonos y 320 cierres sintéticos.

## Reproducción

Con PostgreSQL local, crear una base vacía con prefijo `stk10f_`. Apuntar `DATABASE_URL` a esa base y ejecutar

```sh
python manage.py migrate --noinput
python scripts/medir_stk10f.py --concurrencia
```

Cada escenario usa una solicitud de calentamiento y 20 solicitudes medidas. El p95 es el percentil de rango más próximo. Los milisegundos SQL se miden alrededor de `execute`. Los milisegundos de respuesta incluyen sesión, permisos, lógica, renderizado o exportación y excluyen la red del navegador. Las consultas de negocio se contabilizan dentro del servicio del panel. Las compartidas incluyen autenticación, sesión, permisos, navegación y control transaccional. Las filas son las reportadas por PostgreSQL. La estimación en bytes usa `Actual Rows × Plan Width` para cada raíz de consulta, antes de serialización y protocolo. La memoria es el máximo acumulado de RSS del proceso medidor, que también prepara los datos, exporta y ejecuta `EXPLAIN`.

Los registros de consumo previos aportados por el propietario fueron 33 de 500 MB de base, 0,01 de 5 GB de egreso y 750 horas mensuales de Render con una instancia. Son referencias de operación, independientes de este ensayo. Tamaño HTTP, volumen planificado de resultados y egreso facturable de Supabase corresponden a mediciones distintas.

## Consultas, consistencia e índices

Las ventas, ítems, abonos, devoluciones y cierres se consultan por separado para evitar duplicar montos. Se usan agregados, límites SQL y `EXISTS` para catálogo sin líneas. Los valores filtrados por fecha utilizan la columna original y límites UTC. Las agrupaciones convierten a fechas civiles después de aplicar esos filtros. El panel materializa resultados en una lectura corta, sin bloqueos de escritura. PostgreSQL usa `REPEATABLE READ READ ONLY` por consulta del panel. El HTML y los archivos se producen luego de cerrar la lectura. Los datos se consultan bajo demanda. Los resultados privados no se almacenan en caché.

| Operación | Índices existentes relevantes |
| --- | --- |
| Venta | `(fecha DESC, id DESC)`, `usuario_id`, `sesion_caja_id`, `cliente_id`, clave primaria y número único. Estado y método se filtran en las filas del rango. |
| Ítems | Clave primaria, `venta_id`, `producto_id`. |
| Abonos | `(cuenta_por_cobrar_id, fecha_pago)`, `cuenta_por_cobrar_id`, `usuario_id` y `sesion_caja_id`. |
| Cuentas | `(cliente_id, estado)`, `(estado, fecha_vencimiento)`, `venta_id` e índice único parcial sobre la venta fiada segura. |
| Anulaciones | Clave primaria, venta única y `usuario_id`. |
| Cierres | Clave primaria, `propietario_id`, `cerrada_por_id` e índice parcial de sesión abierta por propietario. La fecha de cierre se evalúa sobre un conjunto pequeño. |
| Productos | Clave primaria, categoría, `(categoria_id, activo)`, nombre, SKU y los índices de catálogo activo. |

Los planes `EXPLAIN (ANALYZE, BUFFERS)` muestran agrupación por venta y producto, uniones por ID y una lectura secuencial razonable para un año que contiene casi todos los registros. El cuello de botella fue materializar y agregar las líneas de venta. Se compactaron las filas intermedias, se buscó el nombre histórico solo para resultados del ranking y se unificaron agregados y lecturas de opciones. Con 100.000 ventas, los bloques temporales leídos en el plan principal bajaron de 9.172 a 7.286 en el ensayo escalonado. El rango anual pasó de 3,33 s a 2,49 s p95 en esas dos tomas con carga de pruebas concurrente. Los tiempos aislados figuran abajo. Los planes observados no justificaron índices nuevos. La ampliación agrega cero bytes en índices y cero escrituras de índices por venta.

## Tamaños medidos en PostgreSQL

Con 100.000 ventas y 258.462 ítems sintéticos. El tamaño de tabla incluye el espacio auxiliar asociado.

| Tabla | Tabla, bytes | Índices, bytes |
| --- | ---: | ---: |
| Venta | 19.464.192 | 28.966.912 |
| Ítem de venta | 35.422.208 | 11.886.592 |
| Pago de cliente | 737.280 | 933.888 |
| Sesión de caja | 106.496 | 122.880 |
| Anulación | 245.760 | 147.456 |
| Cuenta por cobrar | 876.544 | 1.802.240 |
| Producto | 106.496 | 221.184 |

Una comparación de dos tablas temporales con las mismas 258.462 líneas midió 26.214.400 bytes de heap con las columnas anteriores y 35.651.584 con las capturas nuevas. El aumento sintético es 9.437.184 bytes, aproximadamente 36,5 bytes por ítem o 9 MiB en esta escala. El tamaño real depende de la proporción de ventas detalladas, costos informados y longitud de los nombres de categoría. La migración PostgreSQL agrega columnas nullable sin valor por defecto. Se conserva la evidencia desconocida en filas existentes.

## Tiempos y volumen por escenario

Las escalas de 3.000 y 30.000 corresponden al ensayo escalonado tras compactar las agregaciones. La escala de 100.000 se repitió con la versión final y sin las suites ejecutándose. En esa repetición había 100.031 ventas por el ensayo inicial de concurrencia. Las pruebas del ensayo escalonado competían por CPU. En esa carga compartida hubo mediciones superiores a 3 s de rangos largos y exportaciones.

| Ventas | Escenario | p95 total, ms | p95 SQL, ms | Negocio | Compartidas | Filas SQL | HTTP, bytes | SQL estimado, bytes | RSS máximo, KiB |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3.000 | Hoy | 293,3 | 152,6 | 16 | 7 | 228 | 62.492 | 18.005 | 116.884 |
| 3.000 | Mes con comparación | 386,4 | 179,8 | 17 | 7 | 218 | 75.687 | 18.008 | 118.932 |
| 3.000 | Año | 1.085,3 | 534,2 | 16 | 7 | 743 | 77.645 | 65.002 | 120.468 |
| 3.000 | Personalizado de 351 días con comparación | 884,3 | 572,7 | 17 | 7 | 768 | 88.060 | 66.631 | 120.852 |
| 3.000 | Excel anual | 795,4 | 400,2 | 16 | 6 | 742 | 26.015 | 64.991 | 121.860 |
| 3.000 | PDF anual | 985,6 | 397,6 | 16 | 6 | 742 | 18.499 | 64.991 | 122.372 |
| 30.000 | Hoy | 223,6 | 156,9 | 16 | 7 | 295 | 62.739 | 23.126 | 137.220 |
| 30.000 | Mes con comparación | 207,3 | 134,3 | 17 | 7 | 268 | 75.995 | 23.174 | 137.220 |
| 30.000 | Año | 514,0 | 442,0 | 16 | 7 | 868 | 78.584 | 73.499 | 137.220 |
| 30.000 | Personalizado de 351 días con comparación | 504,1 | 422,7 | 17 | 7 | 903 | 89.086 | 75.708 | 137.220 |
| 30.000 | Excel anual | 526,1 | 450,3 | 16 | 6 | 867 | 26.228 | 73.488 | 137.220 |
| 30.000 | PDF anual | 550,8 | 377,7 | 16 | 6 | 867 | 18.859 | 73.488 | 137.220 |
| 100.000 | Hoy | 344,2 | 197,5 | 14 | 8 | 327 | 62.866 | 25.192 | 115.608 |
| 100.000 | Mes con comparación | 349,1 | 244,9 | 15 | 8 | 279 | 63.966 | 24.147 | 117.016 |
| 100.000 | Año | 1.458,0 | 1.371,1 | 14 | 8 | 868 | 82.066 | 73.499 | 119.192 |
| 100.000 | Personalizado de 351 días con comparación | 1.462,4 | 1.393,1 | 15 | 8 | 905 | 93.977 | 75.834 | 119.192 |
| 100.000 | Excel anual | 1.450,8 | 1.315,1 | 14 | 7 | 867 | 26.254 | 73.488 | 122.008 |
| 100.000 | PDF anual | 1.593,7 | 1.371,0 | 14 | 7 | 867 | 19.133 | 73.488 | 122.008 |

El resumen diario del panel completo ejecutó 14 consultas de negocio y el mes con comparación ejecutó 15. El volumen SQL estimado del negocio fue 22.652 y 21.607 bytes respectivamente. Una verificación del HTML principal en la base de 100.000 ventas midió 40.473 bytes para el día y 38.733 para el mes sin comparación. El HTML completo incluye navegación y superó 50 KB. El p95 anual aislado con 100.000 ventas fue 1.458,0 ms. El rango personalizado con comparación quedó en 1.462,4 ms.

## Concurrencia del POS

En cada escenario se ejecutaron simultáneamente 30 registros de ventas detalladas y 30 abonos a través del núcleo financiero. En el segundo también se consultó el panel anual. Se repitió la última clave de cada escritor para verificar idempotencia. Los conteos de ventas, abonos y registros de idempotencia coincidieron. La caja conservó el efectivo esperado y el catálogo preservó su inventario. Se muestrearon bloqueadores con `pg_blocking_pids` cada 10 ms.

| Escenario | Ventas p50 / p95, ms | Abonos p50 / p95, ms | Consultas del panel | Muestras con el panel como bloqueador |
| --- | ---: | ---: | ---: | ---: |
| Sin consultas al panel | 8,4 / 38,3 | 8,7 / 16,6 | 0 | 0 |
| Con panel anual | 9,4 / 34,3 | 10,7 / 21,3 | 1 | 0 |

Los intervalos de muestreo y el entorno local limitan las conclusiones sobre la latencia real de Render Free. Los filtros anuales amplios siguen dominados por el volumen de líneas y las exportaciones dependen del mismo cálculo. Una base con otra mezcla de ventas o con carga compartida puede producir tiempos distintos.

[Verificación funcional y capturas](STK_10F_PROGRESO.md)
