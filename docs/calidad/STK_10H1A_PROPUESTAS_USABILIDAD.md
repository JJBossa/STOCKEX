# STK-10H.1A · Auditoría y propuestas de usabilidad

**Estado de revisión.** Diseños pendientes de aprobación del propietario. La rama `feat/stk-10h1a-simplificacion-paneles-operativos` parte de `origin/main` en `3e462a4ba915e5e4289db974b3db2cf3ae96f6a8`, fusión verificada del [PR #42 de STK-10I.1](https://github.com/JJBossa/STOCKEX/pull/42).

## Método y evidencia

- Se consultaron la [auditoría de STK-10H](STK_10H_AUDITORIA_USABILIDAD.md), la [experiencia de Mi caja](../funcionalidades/STK_10H_EXPERIENCIA_OPERATIVA.md), su [progreso y verificaciones](STK_10H_PROGRESO.md) y [STK-10I.1](STK_10I1_NAVEGACION_PRODUCTOS.md). La skill de inicio de STOCKEX no estaba disponible. Se siguieron las convenciones de documentación y de pruebas del repositorio.
- Se reutilizaron el arranque, la autenticación y los perfiles de [`experiencia-operativa.mjs`](../../tests/browser/experiencia-operativa.mjs) con SQLite desechable, Django 5.2.19 y datos sintéticos. Se recorrieron las vistas principales y sus fichas con dos sesiones independientes. La jornada incluyó una caja cerrada, ventas vigentes y anuladas, saldos a cero, una deuda vencida, un abono parcial y cotizaciones propias y ajenas. Los servicios existentes crearon las operaciones en la base temporal. Se utilizaron las versiones de Bootstrap e iconos de la aplicación, con CSS y JS servidos desde copias verificadas por integridad.
- **Antes** corresponde a capturas de Django real. **Después** corresponde a una [maqueta navegable](stk_10h1a_capturas/propuesta.html) bajo `docs/calidad/`, con datos de ejemplo. Sirve para revisar jerarquía, densidad, estados, agrupación y foco. Las acciones de la maqueta ilustran el flujo y sus controles locales. La lógica del servidor se verificará en la implementación aprobada.
- Se usó Playwright 1.62.1 con Chromium 156.0.8078.79. Los pares usan escritorio de **1366 × 768** e **iPhone 13 emulado de 390 × 664 píxeles CSS**, con entrada táctil emulada. Las coordenadas del informe indican píxeles CSS desde el inicio del documento. Un control que empieza después de 664 requiere desplazamiento en ese perfil.
- Se midió el ancho del documento y del contenido, distinguiendo el desplazamiento de las tablas internas. La medición incluyó 320 × 568, 390 × 664, 768 × 1024, 950 × 510, 1366 × 768 y 1920 × 1080, con tema oscuro y texto al 125 %, además de las capturas en tema claro. WebKit quedó bloqueado por HTTP 403 al intentar descargar el motor. Safari en iPhone físico, Firefox, Edge y PostgreSQL 15 quedan en la matriz de aceptación posterior.

## 1. Inicio

### Vendedor

**Comprobado.** Con caja cerrada, el acceso principal al POS empieza en y = 119 y **Abrir caja** aparece después de los accesos, en y = 347. Con caja abierta, **Gestionar caja** está en y = 283. El menú repite parte de los accesos del contenido y el enlace de Cotizaciones abre el listado. Hay una tarjeta de ventas del día, una búsqueda rápida y otra tarjeta de últimas ventas. En **Mi panel** (`/dashboard-usuario/`), los contadores y productos recientes preceden a favoritos, cuyo enlace quedó en y = 955 en ambos perfiles.

**Propuesta y beneficio.** Mostrar el estado de caja antes del resto de las acciones. Priorizar **Abrir caja** si corresponde y **Punto de venta** cuando pueda operar. Conservar acceso directo a consulta de productos, Fiados, Nueva cotización y Mis ventas. Mantener listados de cotizaciones en el menú, y la consulta rápida, favoritos y ventas recientes en secciones desplegables. La maqueta de **Mi panel** adelanta favoritos y deja disponibles el resumen del catálogo y los productos recientes. Esto reduce pasos para empezar el turno, cotizar o consultar un precio.

**Archivos a evaluar.** `templates/inventario/inicio_vendedor.html`, `templates/inventario/dashboard_usuario.html` y `static/css/operaciones.css`. `inventario/views_operaciones.py`, `inventario/views_reportes.py` y `templates/inventario/buscador_productos.html` son referencias para preservar estado, contexto y enlaces.

**Riesgo y prevención.** Un acceso directo debe respetar el permiso que corresponde a esa acción. Mantener las variantes sin permiso de apertura, sin permiso POS, con acceso de consulta y con caja abierta o cerrada. Reusar el buscador, su alternativa sin JavaScript y las rutas de STK-10I.1.

**Aceptación.** En la primera pantalla se identifica el estado y la acción válida. Verificar ambos estados de caja, permisos parciales, acceso a productos y favoritos, consulta de ventas propias y creación de cotizaciones desde Inicio. Repetir navegación con teclado, Atrás/Adelante y texto ampliado.

### Administrador

**Comprobado.** El Inicio presenta cinco tarjetas de operación antes de los paneles de métodos de pago, cuentas por cobrar, cajas y ventas recientes. En escritorio, **Cajas abiertas** comienza cerca del final de la primera pantalla. Los accesos a gestión ya están agrupados en la navegación lateral. Se inspeccionó `static/js/dashboard-drag-drop.js`: sus controles de orden y ocultación esperan `dashboard-widgets` y `btn-personalizar-dashboard`. Las plantillas revisadas de Inicio y Mi panel no los montan ni cargan ese script. Sí están presentes las preferencias de tema, texto y navegación plegable, además de los favoritos de productos en Mi panel.

**Propuesta y beneficio.** Una sola banda resume ventas vigentes, cajas abiertas y deuda pendiente. El siguiente nivel presenta accesos de trabajo y deja disponibles los promedios, montos por medio de pago, fiados, abonos, cajas, cierres y últimas ventas en grupos con título. Los módulos secundarios quedan localizables en los grupos que ya tiene el menú. El administrador puede ver primero si hay actividad, cajas abiertas o deuda sin recorrer todas las tarjetas.

**Archivos a evaluar.** `templates/inventario/administracion/inicio.html` y los estilos del panel. Para inventariar accesos y preferencias, revisar `templates/navegacion/lateral_admin.html`, `templates/navegacion/cuenta.html`, `templates/navegacion/preferencias.html`, `static/js/dark-mode.js` y `inventario/views_administracion.py`. El arrastre queda como antecedente del inventario de personalización.

**Riesgo y prevención.** Verificar la paridad de destinos antes y después con los distintos permisos de administración, incluidos supervisión e historial de caja, estadísticas, reportes, auditoría y mantenimiento. Conservar la capa de navegación compartida y sus preferencias. La maqueta ilustra agrupaciones y delega el inventario exacto de enlaces a las plantillas vigentes.

**Aceptación.** Comparar los destinos visibles en Inicio y menú para administrador y para un administrador con permisos limitados. Comprobar favoritos, navegación plegable, tema y tamaño de texto después de recargar. Confirmar que las cifras del resumen coinciden con la fuente vigente y que todos los desgloses siguen accesibles.

## 2. Fiados y abonos

**Comprobado.** El resumen de deuda ocupa la primera pantalla de Fiados. Para la vendedora a 390 px, la búsqueda empieza en y = 552, el botón **Filtrar** en y = 772 y el enlace de Emilia en y = 1214. La tabla de clientes exige desplazamiento interno para llegar a todos los campos. La ficha muestra un saldo temprano, pero para abonar hay que reconocer y abrir el número de cuenta en otra tabla. En la página de la cuenta, el importe empieza en y = 785 y **Revisar abono** en y = 1159. El formulario intercala referencia y observaciones antes de la revisión. La confirmación actual enfoca **Volver** y presenta saldo, importe, medio y saldo proyectado en un solo párrafo.

**Propuesta y beneficio.** Abrir con búsqueda por nombre, RUT, teléfono o ID y acceso inmediato a **Con deuda**. Conservar estado del cliente, orden, vencidas y limpieza en **Más filtros**, con el resumen financiero debajo de los resultados. Usar filas que muestran nombre, monto y estado textual juntos, incluido **Sin saldo**, **Vencida** o **Por conciliar**. En la ficha, colocar nombre, saldo y estado junto a **Registrar abono**. Mantener cada deuda identificable y exigir selección explícita de cuenta cuando haya más de una elegible. Mostrar movimientos, datos personales, condiciones de crédito e historial después.

**Propuesta de abono.** Reusar el patrón de Mi caja. Un diálogo conserva cliente, cuenta y caja, ofrece importe y medio de pago, muestra el saldo previsto y pliega los campos opcionales. En la revisión se leen saldo vigente, importe y medio, y saldo previsto en renglones separados. El foco inicial recae en **Cancelar** y al revisar pasa a **Volver**. Con caja cerrada aparece el motivo y el acceso permitido a apertura. La propuesta conserva el vínculo a la cuenta, la actualización de saldo y la recuperación de intentos. La muestra usa un saldo de $8.500 y un abono de $3.000, con resultado previsto de $5.500.

**Archivos a evaluar.** `templates/inventario/fiados/{panel,cliente,cuenta,datos_cuenta,fragmento_cuenta,historial_abonos}.html`, `static/js/abonos.js` y los estilos de caja y diálogo usados por el módulo. Trazar contexto y permisos en `inventario/views_panel_fiados.py` y `inventario/views_fiados.py`. Usar `inventario/fiados.py` y las pruebas financieras como contratos de verificación.

**Riesgo y prevención.** Una ficha puede agrupar varias cuentas y titulares vinculados. El destino del abono debe seguir siendo una cuenta inequívoca y autorizada. Mostrar aviso ante conciliación, caja cerrada, sesión cambiada o saldo desactualizado. Reusar revisión, validación del servidor, límites, estado de recuperación y la misma clave y cuerpo idempotentes ante una respuesta perdida.

**Aceptación.** Probar nombres, RUT, teléfono e ID, estados, paginación y retorno a filtros. Verificar saldo cero, deuda vencida, cuentas vinculadas, cuenta pagada, cliente inactivo y restricción de permisos. Probar parcial y completo, tres medios, importe inválido o mayor al saldo, caja cerrada, concurrencia, reintento y conciliación en SQLite y PostgreSQL 15. Verificar teclado, Escape, restauración del foco y anuncios de error o éxito.

## 3. Cotizaciones

**Comprobado.** El listado deja abiertos todos los filtros. A 390 px, el botón **Filtrar** empieza en y = 587 y el primer enlace de resultado en y = 803. En el alta de vendedora, el buscador de productos empieza en y = 649 y **Guardar cotización** en y = 1340 con dos líneas. En el detalle, las variantes A4, térmica, descarga y correo ocupan varias líneas antes de productos. Volver desde el detalle preservó cliente y estado. Volver desde el alta perdió los filtros en ambos perfiles. Guardar con permiso de consulta abrió el detalle sin un mensaje de éxito visible en esos recorridos.

**Propuesta y beneficio.** En el listado, mantener cliente y estado visibles y ofrecer número y rango de fechas en **Más filtros**. Identificar por cliente, fecha, importe y estado. En el alta, acercar la búsqueda de cliente y de productos y mostrar las cantidades sobre sus líneas. Mantener vigencia visible y dejar contacto, descuentos autorizados y notas en un grupo secundario. Mostrar total y guardado en una barra que respete el área segura del iPhone. Alinear Guardar y Cancelar con el origen autorizado del listado, conservar consulta y página, anunciar el éxito y dejar un enlace al detalle cuando exista permiso. En el detalle, agrupar A4, térmica, descarga y correo en un control accesible con destinos etiquetados. La maqueta muestra **Historial de correo**, como en la configuración local. Con envío habilitado y permiso, la acción correspondiente es **Enviar por correo**.

**Archivos a evaluar.** `templates/inventario/{listar_cotizaciones,crear_cotizacion,detalle_cotizacion}.html`, `static/js/cotizaciones.js` y los estilos del módulo. Revisar `inventario/views_cotizaciones.py` para propagar un contexto de retorno validado y la retroalimentación del guardado. `templates/inventario/buscador_productos.html` es la referencia del buscador compartido.

**Riesgo y prevención.** Una barra fija puede tapar campos con el teclado de iOS. Probar área segura, zoom y foco de los errores. Preservar el importe confirmado por el servidor, el guardado recuperable y el descuento sujeto a permiso. Retener la vigencia, las fechas, el historial de correo y las restricciones de A4 y térmica. El endpoint de conversión en venta responde con la operación suspendida en esta base. En la búsqueda, Enter sobre una consulta aproximada o aceptar la corrección solo debe orientar la búsqueda. Agregar una línea requiere una selección deliberada.

**Aceptación.** Probar alta con ficha existente y nombre libre, cantidades y edición, fechas inválidas o vencidas, descuentos, errores con borrador conservado, confirmación, cancelación, recuperación y retorno con filtros y páginas. Probar documentos con y sin configuración de correo y según permiso. Repetir búsqueda de STK-10I.1 con transposición, acentos, Enter, selección por flechas y clic, SKU y código exacto, junto con la regresión del lector de STK-10I.

## 4. Historial de ventas

**Comprobado.** En móvil, período y filtros anteceden cuatro indicadores y el desglose por medios. Las ventas comienzan en y = 908 para administrador y y = 773 para vendedora. La región de tabla mide 336 px y su contenido requiere 691 px en administración y 611 px en venta. El desplazamiento interno separa número y fecha del estado y el enlace **Ver**. El estado ya usa las palabras **Vigente** y **Anulada**. Los recorridos volvieron del detalle con período, estado y página. En una venta vigente de caja cerrada, el administrador ve el impedimento en el detalle. La vendedora no ve la acción de anular.

**Propuesta y beneficio.** Abrir con número de venta y fechas visibles, conservar períodos y ofrecer método de pago, estado, modalidad y operador bajo **Filtros avanzados**. Mantener un resumen breve y situar las filas inmediatamente después. Cada fila reúne fecha, número, total, medio, estado con texto e icono, y acceso a detalle. En la ficha, poner el total y el estado junto a **Comprobantes** y agrupar las acciones secundarias. Explicar la indisponibilidad en el lugar de la acción, según caja, estado o permiso. Dejar los motivos de eliminación y los controles administrativos bajo sus condiciones vigentes.

**Archivos a evaluar.** `templates/inventario/{listar_ventas,detalle_venta}.html`, `templates/inventario/fragmentos/{historial_ventas,estado_venta}.html`, `static/css/historial-ventas.css`, `static/js/historial-ventas.js` y `static/js/anulacion-venta.js`. Rastrear filtros, permisos y códigos de respuesta en `inventario/views_pos.py`, `inventario/historial_ventas.py`, `inventario/filtros_ventas.py` y `inventario/anulacion_ventas.py`.

**Riesgo y prevención.** Agrupar acciones puede ocultar un impedimento o facilitar un cambio irreversible. Mantener acceso a detalle y comprobantes según permiso. Mostrar la explicación antes de cualquier confirmación y dar foco inicial a **Volver**. La disponibilidad debe provenir de los servicios vigentes y considerar la sesión asociada a la venta, los estados históricos y la exclusión contable de anuladas. Si hubo un origen en Inteligencia comercial, conservar también ese regreso.

**Aceptación.** Verificar ventas propias y ajenas, históricas, vigentes y anuladas, caja abierta y cerrada, anulaciones permitidas y rechazadas, comprobantes, correo y permisos de limpieza. Probar filtros rápidos y avanzados, paginación, actualización parcial y retorno con consulta, Atrás y Adelante. Verificar medidas, signos y totales originales sin cambios en los registros y repetir regresiones financieras en SQLite y PostgreSQL 15.

## Comparación visual

Las capturas mantienen el mismo ancho, perfil y punto de entrada en cada par. Las variantes desplazadas muestran controles que quedan por debajo de la primera pantalla en la versión vigente. Las capturas ampliadas de tema oscuro están en los directorios [antes](stk_10h1a_capturas/antes/) y [después](stk_10h1a_capturas/despues/).

### Inicio

| Antes · iPhone | Después · iPhone |
| --- | --- |
| ![Inicio, antes en iPhone](stk_10h1a_capturas/antes/inicio-vendedor-iphone.png) | ![Inicio, despues en iPhone](stk_10h1a_capturas/despues/inicio-vendedor-iphone.png) |

| Vista y perfil | Escritorio | iPhone emulado |
| --- | --- | --- |
| Inicio administrativo | [Antes](stk_10h1a_capturas/antes/inicio-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/inicio-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/inicio-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/inicio-admin-iphone.png) |
| Inicio del vendedor | [Antes](stk_10h1a_capturas/antes/inicio-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/inicio-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/inicio-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/inicio-vendedor-iphone.png) |
| Mi panel · administrador | [Antes](stk_10h1a_capturas/antes/dashboard-usuario-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/dashboard-usuario-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/dashboard-usuario-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/dashboard-usuario-admin-iphone.png) |
| Mi panel · vendedor | [Antes](stk_10h1a_capturas/antes/dashboard-usuario-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/dashboard-usuario-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/dashboard-usuario-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/dashboard-usuario-vendedor-iphone.png) |

### Fiados y abonos

| Antes · iPhone | Después · iPhone |
| --- | --- |
| ![Fiados y abonos, antes en iPhone](stk_10h1a_capturas/antes/confirmar-abono-vendedor-iphone.png) | ![Fiados y abonos, despues en iPhone](stk_10h1a_capturas/despues/confirmar-abono-vendedor-iphone.png) |

| Vista y perfil | Escritorio | iPhone emulado |
| --- | --- | --- |
| Clientes · administrador | [Antes](stk_10h1a_capturas/antes/fiados-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/fiados-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/fiados-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/fiados-admin-iphone.png) |
| Clientes · vendedor | [Antes](stk_10h1a_capturas/antes/fiados-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/fiados-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/fiados-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/fiados-vendedor-iphone.png) |
| Ficha · administrador | [Antes](stk_10h1a_capturas/antes/cliente-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/cliente-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cliente-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/cliente-admin-iphone.png) |
| Ficha · vendedor | [Antes](stk_10h1a_capturas/antes/cliente-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/cliente-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cliente-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/cliente-vendedor-iphone.png) |
| Cuenta · administrador | [Antes](stk_10h1a_capturas/antes/cuenta-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/cuenta-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cuenta-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/cuenta-admin-iphone.png) |
| Cuenta · vendedor | [Antes](stk_10h1a_capturas/antes/cuenta-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/cuenta-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cuenta-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/cuenta-vendedor-iphone.png) |
| Registro de abono · administrador | [Antes](stk_10h1a_capturas/antes/cuenta-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/editar-abono-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cuenta-admin-iphone-desplazado.png) · [Después](stk_10h1a_capturas/despues/editar-abono-admin-iphone.png) |
| Registro de abono · vendedor | [Antes](stk_10h1a_capturas/antes/cuenta-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/editar-abono-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cuenta-vendedor-iphone-desplazado.png) · [Después](stk_10h1a_capturas/despues/editar-abono-vendedor-iphone.png) |
| Revisión del abono · administrador | [Antes](stk_10h1a_capturas/antes/confirmar-abono-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/confirmar-abono-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/confirmar-abono-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/confirmar-abono-admin-iphone.png) |
| Revisión del abono · vendedor | [Antes](stk_10h1a_capturas/antes/confirmar-abono-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/confirmar-abono-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/confirmar-abono-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/confirmar-abono-vendedor-iphone.png) |

### Cotizaciones

| Antes · iPhone | Después · iPhone |
| --- | --- |
| ![Cotizaciones, antes en iPhone](stk_10h1a_capturas/antes/crear-cotizacion-vendedor-iphone.png) | ![Cotizaciones, despues en iPhone](stk_10h1a_capturas/despues/crear-cotizacion-vendedor-iphone.png) |

| Vista y perfil | Escritorio | iPhone emulado |
| --- | --- | --- |
| Listado · administrador | [Antes](stk_10h1a_capturas/antes/cotizaciones-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/cotizaciones-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cotizaciones-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/cotizaciones-admin-iphone.png) |
| Listado · vendedor | [Antes](stk_10h1a_capturas/antes/cotizaciones-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/cotizaciones-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/cotizaciones-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/cotizaciones-vendedor-iphone.png) |
| Alta · administrador | [Antes](stk_10h1a_capturas/antes/crear-cotizacion-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/crear-cotizacion-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/crear-cotizacion-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/crear-cotizacion-admin-iphone.png) |
| Alta · vendedor | [Antes](stk_10h1a_capturas/antes/crear-cotizacion-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/crear-cotizacion-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/crear-cotizacion-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/crear-cotizacion-vendedor-iphone.png) |
| Detalle · administrador | [Antes](stk_10h1a_capturas/antes/detalle-cotizacion-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/detalle-cotizacion-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/detalle-cotizacion-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/detalle-cotizacion-admin-iphone.png) |
| Detalle · vendedor | [Antes](stk_10h1a_capturas/antes/detalle-cotizacion-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/detalle-cotizacion-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/detalle-cotizacion-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/detalle-cotizacion-vendedor-iphone.png) |

### Historial de ventas

| Antes · iPhone | Después · iPhone |
| --- | --- |
| ![Historial de ventas, antes en iPhone](stk_10h1a_capturas/antes/ventas-vendedor-iphone.png) | ![Historial de ventas, despues en iPhone](stk_10h1a_capturas/despues/ventas-vendedor-iphone.png) |

| Vista y perfil | Escritorio | iPhone emulado |
| --- | --- | --- |
| Listado · administrador | [Antes](stk_10h1a_capturas/antes/ventas-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/ventas-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/ventas-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/ventas-admin-iphone.png) |
| Listado · vendedor | [Antes](stk_10h1a_capturas/antes/ventas-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/ventas-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/ventas-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/ventas-vendedor-iphone.png) |
| Venta vigente · administrador | [Antes](stk_10h1a_capturas/antes/detalle-venta-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/detalle-venta-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/detalle-venta-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/detalle-venta-admin-iphone.png) |
| Venta vigente · vendedor | [Antes](stk_10h1a_capturas/antes/detalle-venta-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/detalle-venta-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/detalle-venta-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/detalle-venta-vendedor-iphone.png) |
| Venta anulada · administrador | [Antes](stk_10h1a_capturas/antes/venta-anulada-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/venta-anulada-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/venta-anulada-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/venta-anulada-admin-iphone.png) |
| Venta anulada · vendedor | [Antes](stk_10h1a_capturas/antes/venta-anulada-vendedor-escritorio.png) · [Después](stk_10h1a_capturas/despues/venta-anulada-vendedor-escritorio.png) | [Antes](stk_10h1a_capturas/antes/venta-anulada-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/venta-anulada-vendedor-iphone.png) |
| Venta de caja cerrada · administrador | [Antes](stk_10h1a_capturas/antes/venta-caja-cerrada-admin-escritorio.png) · [Después](stk_10h1a_capturas/despues/venta-caja-cerrada-admin-escritorio.png) | [Antes](stk_10h1a_capturas/antes/venta-caja-cerrada-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/venta-caja-cerrada-admin-iphone.png) |

### Variantes y confirmaciones

- Inicio con caja cerrada · vendedor · [Antes](stk_10h1a_capturas/antes/inicio-caja-cerrada-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/inicio-caja-cerrada-vendedor-iphone.png).
- Abono bloqueado por caja cerrada · vendedor · [Antes](stk_10h1a_capturas/antes/abono-caja-cerrada-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/abono-caja-cerrada-vendedor-iphone.png).
- Resultado del guardado de cotización · administrador · [Antes](stk_10h1a_capturas/antes/guardar-cotizacion-admin-iphone.png) · [Después](stk_10h1a_capturas/despues/guardar-cotizacion-admin-iphone.png).
- Resultado del guardado de cotización · vendedor · [Antes](stk_10h1a_capturas/antes/guardar-cotizacion-vendedor-iphone.png) · [Después](stk_10h1a_capturas/despues/guardar-cotizacion-vendedor-iphone.png).
- Fiados después de desplazar hasta los clientes · [Administrador](stk_10h1a_capturas/antes/fiados-admin-iphone-desplazado.png) · [Vendedor](stk_10h1a_capturas/antes/fiados-vendedor-iphone-desplazado.png).
- Cuenta después de desplazar hasta el formulario de abono · [Administrador](stk_10h1a_capturas/antes/cuenta-admin-iphone-desplazado.png) · [Vendedor](stk_10h1a_capturas/antes/cuenta-vendedor-iphone-desplazado.png).
- Cotizaciones después de desplazar hasta los resultados · [Administrador](stk_10h1a_capturas/antes/cotizaciones-admin-iphone-desplazado.png) · [Vendedor](stk_10h1a_capturas/antes/cotizaciones-vendedor-iphone-desplazado.png).
- Alta de cotización después de desplazar hasta Guardar · [Administrador](stk_10h1a_capturas/antes/crear-cotizacion-admin-iphone-desplazado.png) · [Vendedor](stk_10h1a_capturas/antes/crear-cotizacion-vendedor-iphone-desplazado.png).
- Historial después de desplazar hasta las ventas · [Administrador](stk_10h1a_capturas/antes/ventas-admin-iphone-desplazado.png) · [Vendedor](stk_10h1a_capturas/antes/ventas-vendedor-iphone-desplazado.png).
- Abono confirmado y saldo resultante en la propuesta · [Administrador](stk_10h1a_capturas/despues/abono-confirmado-admin-iphone.png) · [Vendedor](stk_10h1a_capturas/despues/abono-confirmado-vendedor-iphone.png).
- Comprobantes agrupados en la propuesta · [Administrador](stk_10h1a_capturas/despues/comprobantes-venta-admin-iphone.png) · [Vendedor](stk_10h1a_capturas/despues/comprobantes-venta-vendedor-iphone.png).

## Verificaciones de esta fase

| Comprobación | Resultado |
| --- | --- |
| Ancho y tema de la interfaz vigente | A 390 px, el documento y el panel principal se ajustaron al ancho en las vistas capturadas. Persisten regiones internas de tabla que requieren navegación horizontal. Se midieron 108 combinaciones adicionales de vistas, perfiles y tamaños con tema oscuro y texto al 125 %. |
| Navegación de Fiados | Ambos perfiles recuperaron `q=Emilia&deuda=1` al volver de cuenta a ficha y listado. El importe quedó deshabilitado con caja cerrada. |
| Navegación de Cotizaciones | Ambos perfiles conservaron los filtros al volver desde el detalle. Con cambios en el alta se abrió la confirmación de descarte con foco en Cancelar. Una vez confirmado, el listado perdió sus filtros. Guardar abrió el detalle sin mensaje de éxito visible. |
| Búsqueda de Cotizaciones | En ambos perfiles, Enter sobre «Juggo de manzana» y aceptar la sugerencia dejaron vacía la lista de productos. Se añadieron dos líneas con selección explícita para las capturas del formulario. |
| Historial y permisos | El enlace de regreso conservó período, estado y página. Atrás y Adelante recuperaron la lista filtrada y el detalle. La venta y cotización ajenas devolvieron 200 al administrador de la prueba y 404 al vendedor. |
| Foco y preferencias | La revisión de abono vigente enfocó Volver en ambos perfiles. Mi panel mostró los favoritos de cada cuenta y el tema oscuro se mantuvo tras recargar. En la maqueta se verificó el foco de Cancelar, Volver y las confirmaciones ilustradas. |
| Maqueta responsive | Se revisó el ajuste horizontal en los seis tamaños con tema claro y normal, y con tema oscuro al 125 %. En iPhone emulado, el primer resultado de Fiados se ve junto a su estado y saldo. El botón Guardar cotización queda visible con dos productos y la propuesta de Historial muestra el primer resultado en la pantalla inicial. |

La prueba de permisos usó el administrador con privilegios completos de la fixture de STK-10H y una cuenta con el grupo Vendedor. La aceptación debe incluir un administrador con permisos parciales y una cuenta de consulta. Los recorridos históricos de `pulido-stk10d1b.mjs` y `usabilidad-notificaciones.mjs` tienen fallos de línea base documentados en [STK-10I.1](STK_10I1_NAVEGACION_PRODUCTOS.md#verificación-del-complemento). Aquí se comprobaron los recorridos dirigidos descritos en la tabla.

## Condiciones para aceptar la implementación

- Recorrer listas y detalles con filtros activos y resultados vacíos, paginación, mensajes de éxito y errores de validación. Probar los destinos de Guardar y Cancelar, los enlaces Atrás y Adelante, y la autenticación compartida entre pestañas de STK-10E4D.
- Repetir a 320, 390 y 768 px, 950 × 510, 1366 × 768 y 1920 × 1080, en ambos temas y con texto ampliado. Revisar contraste, zonas táctiles, etiquetas, desplazamiento, orden de tabulación y focos. Repetir en Chromium, Edge, Firefox y WebKit según disponibilidad. Validar con Safari en un iPhone físico, incluido teclado, área segura, gestos de navegación y controles de fecha.
- Ejecutar pruebas dirigidas de Django y regresiones financieras en SQLite y PostgreSQL 15 cuando esté disponible, incluidos pedidos simultáneos, respuestas perdidas y recuperación con idempotencia. Verificar caja, abonos, cotizaciones, ventas, anulaciones y permisos. Conservar la lógica de búsqueda y el lector de STK-10I y STK-10I.1 mediante sus regresiones.
- Ejecutar Django check, verificación de migraciones, lint del repositorio, sintaxis de JavaScript y `git diff --check`. Revisar paridad de accesos, contenido y permisos antes de aceptar las plantillas definitivas.
- Registrar por separado los resultados en navegador emulado y dispositivo físico, junto con todo fallo heredado o limitación del entorno.

**Punto de decisión.** El propietario debe aprobar los diseños antes de iniciar la implementación definitiva.
