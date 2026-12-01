# STK-10E4 · Mesa de ayuda interna

Los vendedores pueden reportar un problema, consultar el historial de sus incidencias y responder desde **Mis reportes**. La ayuda conserva las instrucciones de uso. En Punto de venta, Caja, Fiados, Productos y Cotizaciones el acceso de la barra superior abre un diálogo en la misma pestaña. El formulario toma el módulo como valor inicial y deja en su lugar el formulario comercial, los importes y la recuperación de operaciones pendientes. El enlace alternativo abre una pestaña independiente y sigue el inicio de sesión existente de STOCKEX.

En administración, **Mesa de ayuda** reúne los contadores de nuevas, en revisión, pendientes de respuesta y resueltas. Muestra 20 incidencias por página y admite filtros de estado, categoría, prioridad, vendedor, módulo y fechas de Chile, además de búsqueda por asunto o UUID completo. El listado carga los datos del creador junto con cada incidencia. Las fotografías se consultan desde el detalle.

## Permisos

| Permiso de `inventario` | Vendedor | Administrador |
| --- | --- | --- |
| `crear_incidencia_soporte` | Sí | Sí |
| `consultar_incidencias_propias` | Sí | Sí |
| `responder_incidencias_propias` | Sí | Sí |
| `consultar_adjuntos_soporte` | De sus reportes | De incidencias autorizadas |
| `administrar_incidencias_soporte` | | Sí |
| `gestionar_estado_incidencias` | | Sí |

Las vistas de administración exigen el rol de administrador además del permiso. Las vistas personales filtran por el usuario de la sesión. La vista de una fotografía comprueba ambos UUID, la publicación de la incidencia, el permiso de adjuntos y el acceso al reporte. Las vistas usan la protección vigente de pestaña y sesión, CSRF y escape HTML. Las respuestas privadas llevan `Cache-Control: no-store`. Después de una revocación, los avisos de soporte que requieren el permiso revocado dejan de aparecer en el centro y en el contador.

## Estados y seguimiento

| Estado | Cambios que puede realizar el administrador |
| --- | --- |
| Nuevo | En revisión, Esperando respuesta del vendedor o Resuelto |
| En revisión | Esperando respuesta del vendedor o Resuelto |
| Esperando respuesta del vendedor | En revisión o Resuelto |
| Resuelto | En revisión o Cerrado |
| Cerrado | Estado final |

Una respuesta del vendedor a una solicitud de información devuelve el caso a En revisión. En un caso resuelto, el vendedor puede solicitar la reapertura con una explicación. Cambiarlo a En revisión acepta la solicitud. El administrador también puede rechazarla con una respuesta registrada, o cerrar el caso. La prioridad inicial es Media y el administrador puede cambiarla a Baja, Media, Alta o Crítica durante el seguimiento.

El historial registra las respuestas y los cambios con autor y fecha. Cada formulario de seguimiento lleva una clave de operación por incidencia y actor. El estado, el historial y las notificaciones se escriben en la misma transacción. Los administradores autorizados reciben avisos por reportes nuevos, respuestas y solicitudes de reapertura. El vendedor recibe avisos de respuestas, solicitud de información, revisión, resolución y cierre. Cada aviso enlaza al detalle correspondiente y contiene una referencia, sin copiar el asunto ni la descripción.

## Datos y almacenamiento

La migración `0036_mesa_ayuda` agrega incidencias, adjuntos, eventos, claves de seguimiento y cupos, y asigna los permisos a los grupos existentes. Cada incidencia tiene UUID, autor y fechas de reserva y publicación. PostgreSQL conserva fechas con zona horaria y la interfaz las presenta en `America/Santiago`. Las señales técnicas son categorías de navegador y sistema, la ruta canónica del módulo de origen y la versión de despliegue cuando está disponible. La ruta se obtiene de un catálogo de Django. Se omiten parámetros, identificadores de registros, agente de usuario completo y datos financieros.

El envío usa una clave firmada vinculada al creador. El primer intento válido reserva el UUID de la incidencia y las referencias de sus fotos antes de llamar a Storage. Cada objeto tiene un nombre aleatorio. El manifiesto guarda proveedor, orden, formato, tamaño, SHA-256 y confirmación. Los bytes viven en el contenedor privado. Un reintento de una carga incierta conserva el nombre y verifica el contenido recuperado antes de reconocerlo. El navegador solicita la fotografía a una ruta interna autenticada de STOCKEX.

Si Storage falla, el formulario conserva el texto y ofrece el reintento con las mismas imágenes o el botón **Enviar sin fotografías**. En este último caso, el reporte se publica y el manifiesto conserva las referencias descartadas para su compensación manual. Si la respuesta al envío se pierde después de confirmar, la misma clave devuelve la incidencia publicada. El plazo de reintento es de siete días. La limpieza preserva el historial publicado y puede retirar los objetos descartados y los envíos sin publicar de más de ocho días. La carga, la recuperación y la limpieza se coordinan con bloqueos sobre tablas de soporte en PostgreSQL. Al configurar la URL de Supabase, el arranque de Gunicorn habilita cinco hilos por trabajador. Cada proceso admite tres solicitudes de transferencia de fotos activas. El cupo conserva hilos disponibles para operaciones comerciales y el reporte por escrito durante una demora de Storage.

El cupo es de ocho reportes nuevos por cuenta y día de Santiago, incluidos los borradores reservados. Una misma clave conserva su cupo al reintentar. Un borrador admite hasta 12 intentos de imágenes. El vendedor puede registrar hasta 30 entradas de seguimiento al día por reporte. Los informes de texto funcionan con los adjuntos desactivados.

## Fotografías

| Límite | Criterio |
| --- | --- |
| Hasta 3 de 5 MiB de entrada cada una | Admite fotografías y capturas desde archivo, galería o cámara. El cuerpo HTTP admite 16 MiB con los campos y delimitadores del formulario. |
| 6.000 píxeles por lado y 16 megapíxeles | Limita la memoria al decodificar. WebP se comprueba también en su cabecera RIFF antes de abrirlo con Pillow. |
| Una imagen estática JPEG, PNG o WebP | El formato proviene del contenido. Se verifica y decodifica antes de guardar. |
| 2.560 píxeles en el lado mayor y hasta 3 MiB de salida | LANCZOS para redimensionar. PNG y WebP se intentan codificar sin pérdida. JPEG usa calidad 90 y crominancia 4:4:4. Si hace falta limitar el peso, se vuelve a codificar con calidad 83. Una imagen que siga excediendo el límite se rechaza con un mensaje. |

La salida se genera a partir de los píxeles orientados según EXIF y se eliminan los metadatos de entrada. La vista previa se construye en memoria del navegador y permite quitar archivos antes de enviarlos. El formulario recomienda revisar las fotos para evitar la inclusión de contraseñas, datos bancarios e información innecesaria de clientes.

[Guía de configuración y recuperación](../despliegue/GUIA_CONFIGURACION_ADJUNTOS_SOPORTE.md) · [Verificación y capturas](../calidad/STK_10E4_PROGRESO.md)
