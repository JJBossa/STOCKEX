# Configurar los adjuntos privados de la mesa de ayuda

La activación real se reserva para STK-11B con el propietario de STOCKEX. Se puede mantener la mesa de ayuda operativa por texto mientras se prepara el almacenamiento.

## 1. Crear el contenedor

1. Abre **Storage → New bucket** en el proyecto de Supabase acordado con el propietario. Crea `stockex-soporte` con **Public bucket** desactivado.
2. Fija el máximo por archivo en **3 MiB** (3.145.728 bytes) y permite `image/jpeg` e `image/webp`, los dos formatos de salida. El máximo global del proyecto debe admitir ese tamaño.
3. Revisa las políticas existentes de `storage.objects` para `anon`, `authenticated` y `PUBLIC`. Ninguna política debe permitir que esos roles lean, enumeren, inserten, actualicen o eliminen objetos de `stockex-soporte`. Revisa en especial las políticas amplias que omiten `bucket_id` o comprueban una condición general. Verifica el alcance de los cambios con el propietario antes de tocar políticas de otros contenedores. [Contenedores privados](https://supabase.com/docs/guides/storage/buckets/fundamentals) · [Control de acceso de Storage](https://supabase.com/docs/guides/storage/security/access-control)

## 2. Preparar la credencial y Render

En **Settings → API Keys**, crea una clave secreta nombrada para el backend de soporte y resérvala para ese componente. La clave permite acceso elevado por `service_role` a todo el proyecto, incluido el acceso que omite RLS. El nombre facilita la rotación. Si el propietario requiere aislamiento de ese privilegio, puede destinar un proyecto de Supabase exclusivo a los objetos de soporte. Las autorizaciones de los vendedores y administradores se comprueban en Django. [Claves y roles de Supabase](https://supabase.com/docs/guides/getting-started/api-keys)

En **Render → servicio web de STOCKEX → Environment**, configura estas variables del lado del servidor. Guarda la clave directamente en el entorno y limita el acceso a las personas responsables del despliegue. Evita incluirla en el repositorio, la consola, capturas, reportes o registros HTTP.

| Variable | Valor |
| --- | --- |
| `SOPORTE_ADJUNTOS_HABILITADOS` | `false` hasta completar la preparación. Usar `true` al activar cargas. |
| `SOPORTE_ADJUNTOS_BACKEND` | `supabase` |
| `SOPORTE_SUPABASE_URL` | `https://<referencia-del-proyecto>.supabase.co` |
| `SOPORTE_SUPABASE_BUCKET` | `stockex-soporte` |
| `SOPORTE_SUPABASE_CLAVE` | Clave `sb_secret_…` de ese proyecto. Una clave JWT `service_role` vigente también es compatible. |
| `STOCKEX_VERSION` | Opcional. Etiqueta técnica de hasta 40 caracteres. En Render se puede usar `RENDER_GIT_COMMIT`. |

Aplica `python manage.py migrate --noinput` con la configuración de PostgreSQL del servicio antes de habilitar la interfaz de la versión. Comprueba que la última migración de inventario es `0036_mesa_ayuda`. Los roles existentes reciben los permisos durante la migración. Si el entorno aprovisiona sus grupos después de migrar, ejecuta `python manage.py crear_grupos_permisos`. Comprueba las variables aplicadas siguiendo la operación habitual de Render y ejecuta `python manage.py check --deploy` con los ajustes reales del servicio. [Variables de entorno de Render](https://render.com/docs/configure-environment-variables)

Django envía la clave moderna en `apikey`. En la modalidad JWT usa también `Authorization`. Las peticiones no siguen redirecciones. La aplicación entrega cada foto por una vista privada, sin publicar enlaces directos ni firmados. Render usa almacenamiento temporal para recibir el formulario y Supabase conserva la copia publicada. Al configurar su URL, el arranque normal de STOCKEX habilita cinco hilos por trabajador, con hasta tres solicitudes de transferencia de fotos activas por proceso. Si se ajusta el arranque de Gunicorn, conserva al menos cinco hilos para que las transferencias de soporte dejen capacidad para las operaciones comerciales. Si se detienen las cargas con `SOPORTE_ADJUNTOS_HABILITADOS=false`, se conservan la función de texto y las lecturas históricas mientras las credenciales de Storage estén disponibles.

## 3. Verificar con información sintética

1. Con la bandera desactivada, inicia sesión como vendedor de prueba, envía un reporte de texto y comprueba el aviso y el detalle como administrador de prueba.
2. Activa las cargas y envía una captura sintética. Comprueba que aparece un objeto en el contenedor privado y una fotografía en el detalle autorizado. Refresca e inicia sesión tras el reinicio del servicio para comprobar persistencia.
3. Comprueba con otra cuenta de vendedor que el detalle y la URL interna de la fotografía se rechazan. En una sesión anónima, comprueba que el acceso a esa URL exige iniciar sesión y que la ruta pública de Storage no entrega el objeto sintético.
4. En un entorno aislado, simula una credencial inválida o interrumpe el acceso al contenedor antes de enviar. Verifica que el texto permanece y que funciona **Enviar sin fotografías**. Reactiva la lectura y prueba el reintento de un envío distinto usando las mismas imágenes. Comprueba que cada envío deja un único reporte y cada foto un solo objeto.

## 4. Recuperar un envío y suspender cargas

Para detener nuevas cargas, cambia la bandera a `false`. Conserva el proyecto, el contenedor y la credencial si los usuarios deben seguir consultando fotografías. Cuando vuelva Storage, los reintentos que conserven el formulario y vuelvan a seleccionar las mismas fotos usan el manifiesto original. El formulario vence a los siete días. También se puede publicar explícitamente por texto durante una caída.

Un fallo entre el proveedor y PostgreSQL deja las referencias en el manifiesto. Si el objeto se escribió pero se perdió la confirmación, repetir la carga conserva su nombre y verifica que los bytes existentes corresponden al intento. La opción sin fotos marca los objetos para compensación y publica el texto sin esperar a Storage. Para revisar o limpiar un lote de borradores de más de ocho días y adjuntos descartados, usa el entorno de administración con el mismo contenedor y credencial del manifiesto.

```bash
python manage.py limpiar_adjuntos_soporte --limite 100
python manage.py limpiar_adjuntos_soporte --limite 100 --aplicar
```

El primer comando informa cuántos envíos candidatos encontró. El segundo borra objetos a través de Storage y elimina sus referencias cuando el proveedor confirma. Si el proveedor falla, se conservan las referencias y se puede repetir el comando. El procedimiento se ejecuta manualmente y se limita a objetos de envíos descartados o que no se publicaron. Si un objeto publicado falta, restaura exactamente los bytes del respaldo con su nombre original y comprueba tamaño y SHA-256 antes de habilitar de nuevo la lectura.

## 5. Capacidad, respaldo y retención

La aplicación permite tres imágenes de entrada de 5 MiB por reporte y guarda como máximo 9 MiB optimizados. Con 100 reportes al mes, dos fotos de 0,8 MiB de media ocuparían unos 160 MiB por mes. Cien reportes con tres archivos al máximo ocuparían 900 MiB, más los envíos que esperan compensación. Considera también la transferencia de cada consulta de una fotografía y del respaldo. Consulta la capacidad disponible en el plan del proyecto antes de activar. [Límites de Storage](https://supabase.com/docs/guides/storage/uploads/file-limits)

1. Haz un respaldo de PostgreSQL que incluya las tablas de soporte y un inventario con UUID, nombre de objeto, tamaño y SHA-256 de los adjuntos confirmados. Para cerrar una ventana de respaldo, desactiva las cargas y deja terminar los envíos iniciados.
2. Copia los objetos enumerados por el inventario mediante un cliente autorizado de Storage o S3 a un destino privado y cifrado. Conserva los nombres. Guarda las credenciales de copia en un gestor de secretos y evita incluirlas en el respaldo. El respaldo de PostgreSQL cubre las referencias de la aplicación. Los objetos requieren su propia copia. [Respaldos de Supabase](https://supabase.com/docs/guides/platform/backups) · [Autenticación S3 de Storage](https://supabase.com/docs/guides/storage/s3/authentication)
3. Compara tamaños y SHA-256. Prueba periódicamente la restauración en un entorno aislado con un contenedor privado y una base temporal. Verifica el acceso del titular y del administrador y el rechazo a otro vendedor.

Propuesta para aprobación del propietario en STK-11B. Conservar las fotos durante 12 meses desde el cierre y revisar excepciones antes de retirar archivos. Mantener el texto y el historial de cada incidencia. La versión actual conserva los adjuntos históricos hasta que se apruebe y ejecute un procedimiento de retención.

## Desarrollo local

Configura `DEBUG=True`, `SOPORTE_ADJUNTOS_HABILITADOS=true`, `SOPORTE_ADJUNTOS_BACKEND=local` y `SOPORTE_ADJUNTOS_LOCAL` con una ruta absoluta privada fuera del repositorio, de `MEDIA_ROOT` y de `STATIC_ROOT`. La copia queda accesible a través de la misma vista autorizada. Django limita este proveedor a desarrollo con `DEBUG=True` fuera de Render. Las pruebas automatizadas de Supabase usan respuestas simuladas y archivos sintéticos.
