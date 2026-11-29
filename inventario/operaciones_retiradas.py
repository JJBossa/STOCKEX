from hashlib import sha256

from .models import OperacionFinancieraRetirada

CODIGO_RETIRADA = "operacion_retirada"
MENSAJE_RETIRADA = (
    "Esta operación fue retirada durante el mantenimiento de datos de prueba."
)


def huella_clave(tipo, usuario_id, clave, sesion_id=None):
    datos = f"{tipo}:{usuario_id}:{sesion_id}:{clave}"
    return sha256(datos.encode()).hexdigest()


def clave_retirada(tipo, usuario_id, clave, sesion_id=None):
    return OperacionFinancieraRetirada.objects.filter(
        pk=huella_clave(tipo, usuario_id, clave, sesion_id)
    ).exists()
