# STK-10H.1A · Implementación y progreso

## Alcance y base

La implementación parte de la auditoría aprobada `abc9b0abac4339bf1d8bc972a663bd2e4c39dd2c`, sobre `main` `3e462a4ba915e5e4289db974b3db2cf3ae96f6a8`. Se aplicó la reducción de alcance indicada por el propietario. Se implementaron Inicio del vendedor, Fiados y abonos, Cotizaciones e Historial de ventas. El Inicio administrativo mantiene la composición, sus indicadores, tarjetas, gráficos y accesos. Mi panel, las preferencias y los componentes de navegación conservan la implementación de `main`. La skill de inicio de STOCKEX no estaba disponible.

- [Informe de auditoría y propuestas aprobadas](STK_10H1A_PROPUESTAS_USABILIDAD.md)
- [Guía de los paneles implementados](../funcionalidades/STK_10H1A_PANELES_OPERATIVOS.md)

## Cambios y paridad

| Panel | Implementación y diferencias respecto de la maqueta | Archivos principales |
| --- | --- | --- |
| Inicio del vendedor | El estado y la acción de caja aparecen primero. Se priorizan los accesos de la jornada y el total vendido vigente del día permanece visible con su contexto temporal. La consulta rápida también queda visible. Las ventas recientes se pueden desplegar y los favoritos siguen en Mi panel. | `inventario/views_operaciones.py`, `templates/inventario/inicio_vendedor.html` |
| Fiados y abonos | Filtros secundarios y resumen se despliegan por separado. El saldo y la cuenta elegida se identifican antes de iniciar el abono. Se usa el detalle de cuenta existente con diálogo de edición y revisión, y un retorno contextual a la ficha. El fragmento de actualización incorpora el saldo del cliente correspondiente al origen, junto con el saldo de cuenta y los abonos. Los permisos y la lógica de registro y recuperación provienen del flujo anterior. | `inventario/views_panel_fiados.py`, `templates/inventario/fiados/`, `static/js/abonos.js` |
| Cotizaciones | Cliente y estado son filtros principales. El total y Guardar comparten una barra adaptable. En pantallas bajas y durante la edición móvil la barra pasa al flujo normal para dejar espacio al teclado y al último producto. El cliente y la vigencia siguen visibles y el navegador mantiene el control nativo de fecha. El POST existente ofrece a la interfaz un regreso al listado con filtros de cotizaciones validados y un mensaje del servidor con enlace al detalle. Se mantienen el contrato anterior para los demás consumidores del POST, la recuperación y los permisos de documentos. | `inventario/views_cotizaciones.py`, `templates/inventario/{listar_cotizaciones,crear_cotizacion,detalle_cotizacion}.html`, `static/js/cotizaciones.js` |
| Historial de ventas | El período usa un selector nativo y se aplica con Filtrar. Desde y Hasta se muestran en el rango personalizado. Las fechas de un período anterior se excluyen al aplicar otro. Las ventas usan la misma tabla con filas adaptadas a pantallas estrechas, conservan totales y distinguen anulaciones por texto e icono. Los comprobantes y detalles secundarios se agrupan. La limpieza y la anulación conservan sus permisos, condiciones y confirmaciones. | `inventario/{historial_ventas,views_pos}.py`, `templates/inventario/{listar_ventas,detalle_venta,fragmentos/historial_ventas,fragmentos/estado_venta}.html`, `static/{css/historial-ventas.css,js/historial-ventas.js}` |

La hoja `static/css/paneles-operativos.css` se carga desde las vistas modificadas. El icono del estado de venta requiere activación explícita por la plantilla del historial o del detalle. El fragmento de Inicio administrativo conserva la salida de `main`. El registro de ventas, caja, abonos, cotizaciones, lectores de códigos, sesión y automatización de correos usan los servicios vigentes.

## Aceptación en iPhone físico

1. En Safari, abrir Inicio con caja cerrada y abierta. Revisar campana, soporte, menú lateral, tema y preferencias de texto. Confirmar que el total diario sigue visible al aumentar el texto.
2. Usar datos sintéticos para abrir Fiados, elegir una cuenta, introducir un abono parcial, volver desde la confirmación y revisar el foco. Confirmar una vez, comprobar saldo e historial y practicar recuperación solo en el entorno de prueba.
3. Crear una cotización con varios productos. Alternar el teclado de búsqueda y el numérico, editar la última cantidad, abrir el selector de fecha, probar un error y verificar el acceso a Guardar sin que el teclado o el área segura cubran controles. Repetir con orientación apaisada y texto al 125 %.
4. Aplicar un rango personalizado y filtros avanzados, abrir una venta vigente y otra anulada, y volver con los gestos nativos de Safari. Probar A4, térmica e historial o envío de correo según el perfil del entorno de prueba.
5. Entrar como administrador y comprobar la vista de Inicio, las rutas administrativas, preferencias y favoritos. En ambos perfiles, verificar que Atrás y Adelante retoman el contexto sin forzar un inicio de sesión adicional entre pestañas.

## Verificación del Inicio administrativo y de la navegación

La revisión contra `main` comprobó las plantillas de Inicio administrativo y Mi panel, sus vistas y estilos, la barra superior, el menú lateral y los componentes de preferencias. Con la misma sesión administrativa y la misma jornada sintética en PostgreSQL, el contenido de `<main>` produjo el mismo SHA-256 en ambos árboles, con el tratamiento de tokens descrito por la prueba. El total de consultas de Inicio administrativo también coincidió en las dos mediciones.

## Rendimiento local

Se compararon las respuestas de Django sobre PostgreSQL 15.20, con la misma jornada sintética, los mismos filtros y cuentas autenticadas. Se alternaron la base y la implementación en dos pasadas, con tres solicitudes de calentamiento por vista y entre siete y quince solicitudes medidas. La tabla registra las consultas observadas y el intervalo entre las medianas de cada pasada, en milisegundos. Las suites y el navegador compartían CPU con la medición. Los tiempos muestran la variación de ese entorno y las consultas son la comparación más estable.

| Perfil y vista | Consultas base → final | Medianas base (ms) | Medianas final (ms) |
| --- | ---: | ---: | ---: |
| vendedor · Inicio | 10 → 10 | 401,4–631,5 | 742,5–1193,7 |
| vendedor · Fiados | 9 → 9 | 935,2–1136,6 | 1372,6–1674,0 |
| vendedor · Cotizaciones | 11 → 9 | 401,7–685,3 | 685,3–863,2 |
| vendedor · Historial | 9 → 9 | 762,8–805,9 | 691,8–934,9 |
| administrador · Inicio | 12 → 12 | 1419,0–1720,6 | 1784,3–2045,4 |
| administrador · Fiados | 9 → 9 | 1023,6–2103,2 | 859,9–1872,5 |
| administrador · Cotizaciones | 11 → 9 | 668,9–697,0 | 798,4–834,1 |
| administrador · Historial | 12 → 12 | 762,3–2147,0 | 888,8–945,6 |

Cotizaciones reemplaza la carga de todas las líneas de la página por conteos y reúne el conteo de resultados y el total cotizado en una agregación. La apertura de filtros y de los grupos de documentos conserva el contenido ya cargado. En el detalle de cuenta, el fragmento existente añade una lectura agregada para actualizar el saldo consolidado del cliente junto con el historial de abonos.

## Alcance de las pruebas

Los recorridos usaron datos sintéticos y Django real. Las suites completas usaron un hasher rápido únicamente en los ajustes temporales de prueba. La interrupción dejó resultados de ambas bases y parte de la matriz visual. Se conservaron esas evidencias y se repitieron los casos afectados por correcciones posteriores.

- PostgreSQL 15.20 ejecutó los casos que requieren conexiones independientes y bloqueos de fila. SQLite omitió 22 casos específicos de PostgreSQL, y PostgreSQL omitió el caso de bloqueo temporal específico de SQLite.
- La descarga de Firefox y WebKit devolvió HTTP 403. Edge no estaba instalado en el entorno. Las vistas de iPhone corresponden a Chromium con el perfil iPhone 13 de Playwright, a 390 × 664 píxeles CSS. La validación de Safari, del teclado virtual y del área segura del dispositivo queda pendiente.
- La primera ejecución de PostgreSQL registró un aviso al eliminar la base temporal por dos sesiones aún abiertas. La base era desechable y pertenecía al contenedor de prueba.

| Verificación | Resultado |
| --- | --- |
| Suite SQLite y repetición dirigida | 632 casos aprobados y 22 omitidos en el resultado consolidado. La suite completa recuperada aprobó 631 casos. El único fallo era la fixture del caso nuevo de cuenta vinculada, que pasó con una venta y su cuenta coherentes en la ficha original. |
| Suite PostgreSQL 15 y repetición dirigida | 653 casos aprobados y 1 omitido en el resultado consolidado. La suite completa recuperada aprobó 652 casos. El mismo caso de cuenta vinculada pasó al repetirlo con la fixture corregida. |
| Retorno de Cotizaciones y fechas del Historial | Los dos casos dirigidos pasaron en SQLite y PostgreSQL después de la suite completa. Se verificaron el aviso de guardado, el enlace autorizado, el ajuste de página y el descarte de fechas obsoletas. |
| Apps Script simulado | 13 casos aprobados. |
| Búsqueda y códigos | Pasaron el buscador de 531 y 5.000 productos, las regresiones de códigos con HID y cámara simulados, y la navegación de Productos con sugerencias por selección explícita en Cotizaciones y Venta detallada. |
| Caja, POS y Abonos en Chromium | 18 recorridos aprobados en conjunto, incluidos abono parcial y total, recuperación con la misma solicitud, consulta posterior fallida, caja cambiada, CSRF, caja cerrada, correo de cierre y consolidación de clientes. Se retomaron los siete recorridos pendientes con datos sintéticos equivalentes. |
| Anulación de ventas en Chromium | Pasaron confirmación, permisos y CSRF, doble envío, pérdida de respuesta y consulta posterior, importe original en el listado, filtros y recorrido nativo sin JavaScript. |
| Historial en Chromium | Pasaron alcance por perfil, períodos y rango personalizado, validación, filtros avanzados, paginación, regreso, actualización parcial y navegación sin JavaScript. |
| Sesión en Chromium | Pasaron recargas, Atrás y Adelante, pestañas compartidas, recuperación de red, cierre de sesión y reinicio para administrador y vendedor, en escritorio y Android emulado. También pasó el retiro de los trabajadores anteriores. |
| Aceptación STK-10D en Chromium | Pasaron recuperación de Cotizaciones, PDF, permisos y la matriz de cinco anchos en ambos temas. La comprobación adicional de zoom CSS al 200 % expuso un desbordamiento heredado de la barra superior. |
| Correo de documentos | Pasaron la cotización, el comprobante de venta, la recuperación y los permisos en Chromium. |
| Controles estáticos | Django check, migraciones, Flake8 y Black con la línea base del repositorio, sintaxis de JavaScript y `git diff --check` sin problemas nuevos. |

La reproducción aislada del zoom CSS al 200 % midió 1.425 px de contenido para un área visible de 1.366 px, tanto en `main` como en la implementación. En ambos casos el grupo de acciones de la barra superior llegó al mismo borde de 1.425 px. Se conservó esa barra compartida fuera del alcance aprobado.

## Capturas de la implementación

Las 32 capturas conservan las vistas de escritorio válidas e incorporan los casos de iPhone emulado, caja cerrada y administración del Historial. La primera matriz comprobó seis tamaños entre 320 y 1920 px, en modo claro y oscuro, con texto al 100 % y al 125 %. Se repitieron las mediciones de las vistas que recibieron ajustes visuales posteriores. A 320 px, en tema oscuro y con texto al 125 %, quedaron visibles el saldo anterior, el importe, el medio de pago y el saldo previsto antes de confirmar un abono.

| Vista | Escritorio 1366 × 768 | iPhone emulado 390 × 664 |
| --- | --- | --- |
| Inicio con caja abierta | [Escritorio](stk_10h1a_implementacion/inicio-vendedor-escritorio.png) | [iPhone](stk_10h1a_implementacion/inicio-vendedor-iphone.png) |
| Inicio con caja cerrada | [Escritorio](stk_10h1a_implementacion/inicio-caja-cerrada-escritorio.png) | [iPhone](stk_10h1a_implementacion/inicio-caja-cerrada-iphone.png) |
| Fiados y saldo de cliente | [Listado](stk_10h1a_implementacion/fiados-escritorio.png) · [Ficha](stk_10h1a_implementacion/ficha-cliente-escritorio.png) | [Listado](stk_10h1a_implementacion/fiados-iphone.png) · [Ficha](stk_10h1a_implementacion/ficha-cliente-iphone.png) |
| Abono | [Edición](stk_10h1a_implementacion/registrar-abono-escritorio.png) · [Confirmación](stk_10h1a_implementacion/abono-escritorio.png) | [Edición](stk_10h1a_implementacion/registrar-abono-iphone.png) · [Confirmación](stk_10h1a_implementacion/abono-iphone.png) · [Caja cerrada](stk_10h1a_implementacion/abono-caja-cerrada-iphone.png) |
| Cotizaciones | [Listado](stk_10h1a_implementacion/cotizaciones-escritorio.png) · [Alta](stk_10h1a_implementacion/crear-cotizacion-escritorio.png) · [Detalle](stk_10h1a_implementacion/detalle-cotizacion-escritorio.png) | [Listado](stk_10h1a_implementacion/cotizaciones-iphone.png) · [Alta](stk_10h1a_implementacion/crear-cotizacion-iphone.png) · [Detalle](stk_10h1a_implementacion/detalle-cotizacion-iphone.png) |
| Historial de ventas | [Vendedor](stk_10h1a_implementacion/historial-vendedor-escritorio.png) · [Filtros de administrador](stk_10h1a_implementacion/historial-avanzado-admin-escritorio.png) | [Vendedor](stk_10h1a_implementacion/historial-vendedor-iphone.png) · [Administrador](stk_10h1a_implementacion/historial-admin-iphone.png) |
| Detalle de venta | [Vigente](stk_10h1a_implementacion/detalle-venta-escritorio.png) · [Anulada](stk_10h1a_implementacion/venta-anulada-escritorio.png) | [Vigente](stk_10h1a_implementacion/detalle-venta-iphone.png) · [Anulada](stk_10h1a_implementacion/venta-anulada-iphone.png) · [Caja asociada cerrada](stk_10h1a_implementacion/venta-caja-cerrada-iphone.png) |

Vistas de 320 × 568 con tema oscuro y texto al 125 %. [Inicio](stk_10h1a_implementacion/inicio-vendedor-320-oscuro.png) · [Confirmación de abono](stk_10h1a_implementacion/abono-320-oscuro.png) · [Cotización](stk_10h1a_implementacion/crear-cotizacion-320-oscuro.png) · [Historial](stk_10h1a_implementacion/historial-vendedor-320-oscuro.png)
