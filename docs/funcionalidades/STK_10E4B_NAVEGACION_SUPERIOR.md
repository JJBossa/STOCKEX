# STK-10E4B · Navegación superior y menú de cuenta

En vendedor y administrador, la barra superior muestra el control del lateral y el nombre de la sección a la izquierda. A la derecha están Notificaciones, Soporte, el tema y la cuenta. Los tres paneles usan el comportamiento de Bootstrap para apertura, clic externo, Escape y devolución de foco. Comparten una superficie alineada al borde de la barra y permiten desplazamiento interno cuando el contenido supera la altura disponible.

## Notificaciones

La campana muestra la cantidad confirmada de avisos sin leer. Con cero se oculta la insignia. A partir de 100 muestra `99+` y su nombre accesible conserva la cantidad real. Un signo `?` indica una cantidad sin confirmar después de un fallo.

Se solicita el contador cuando se presenta una página autenticada y visible. En el centro se reutiliza la cifra ya calculada por Django. Abrir la campana consulta hasta cinco avisos recientes, incluidos los leídos, con título, estado y fecha de Santiago. Cada aviso conduce a su destino interno o a su entrada del centro. Abrir el panel conserva el estado de lectura. El usuario puede reintentar desde el panel o entrar a **Ver todas las notificaciones**. En los avisos de soporte, el panel muestra un título genérico y el enlace al detalle autorizado.

El centro conserva las acciones individuales y masivas. Tras confirmar un cambio, la campana del documento recibe la cifra confirmada. Las otras pestañas reciben una señal sin datos y consultan bajo su propia sesión cuando están visibles. La lectura del contador y la del panel se ejecutan de una en una por documento. Una pestaña oculta aplaza las lecturas e interrumpe su solicitud activa. Al regresar, la campana espera a que el control de sesión existente vuelva a mostrar la página. La cifra se actualiza al abrir el panel, al navegar o tras una acción confirmada.

El endpoint existente `/api/notificaciones/` conserva su respuesta histórica. Sus vistas `contador` y `panel` usan las mismas reglas de cuenta y permisos, exigen la autorización de pestaña y devuelven respuestas privadas. El panel omite el mensaje y valida sus enlaces internos. Las acciones de marcado conservan POST y CSRF.

## Soporte y operaciones pendientes

El vendedor dispone de **Reportar un problema**, **Mis reportes** y **Ayuda de STOCKEX**. El administrador autorizado también ve **Mesa de ayuda**. El lateral del vendedor incorpora dos accesos de soporte. El administrador conserva Mesa de ayuda en su lateral.

En Punto de venta, Caja, Fiados, Productos y Cotizaciones, el reporte conserva el diálogo contextual de STK-10E4. Se cierra el menú superior o el lateral móvil antes de abrirlo. El foco regresa al control desde el cual se inició la acción. Los demás enlaces de consulta de soporte y notificaciones abren una pestaña independiente en estas pantallas. La pestaña de trabajo conserva sus formularios y recuperaciones. La pestaña nueva aplica el inicio de sesión y la protección de identidad que ya usa STOCKEX.

## Cuenta, idioma y accesibilidad

La inicial y el nombre provienen de la cuenta activa. El rótulo de rol se muestra cuando la cuenta corresponde a un vendedor o administrador. **Mi panel** reutiliza el Dashboard del vendedor. El menú incluye **Mis favoritos**, **Accesibilidad** y **Cerrar sesión**. El cierre conserva POST y CSRF.

Accesibilidad permite disminuir o aumentar el tamaño del texto y activar o desactivar los atajos con una sola letra. El tema se elige desde la barra y conserva su preferencia. El ajuste anterior de alto contraste queda inactivo. Los temas claro y oscuro usan los colores compartidos. El foco sigue visible al activar los colores forzados del sistema operativo.

El único idioma operativo es español. Django ignora idiomas anteriores en cookies, sesión y preferencias del navegador. Las dos rutas de cambio de idioma quedaron retiradas. Se conservan la zona `America/Santiago`, el formato monetario CLP y los recursos internos de traducción. El navegador determina el idioma de sus controles nativos.

[Pruebas, mediciones y capturas](../calidad/STK_10E4B_PROGRESO.md)
