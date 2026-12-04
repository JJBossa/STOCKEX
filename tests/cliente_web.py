"""Cliente de pruebas que marca el arranque al forzar una sesión Django."""

from django.conf import settings
from django.test import Client

from inventario.sesion_web import CLAVE_ARRANQUE


class ClienteWeb(Client):
    def _login(self, user, backend=None):
        super()._login(user, backend)
        sesion = self.session
        sesion[CLAVE_ARRANQUE] = settings.STOCKEX_WEB_BOOT_ID
        sesion.save()
