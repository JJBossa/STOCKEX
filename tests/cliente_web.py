"""Cliente de pruebas que presenta la autorización emitida durante el login."""

from types import SimpleNamespace

from django.conf import settings
from django.test import Client

from inventario.sesion_web import CABECERA_PESTANA, CLAVE_ARRANQUE, credencial_pestana


class ClienteWeb(Client):
    def _login(self, user, backend=None):
        super()._login(user, backend)
        sesion = self.session
        sesion[CLAVE_ARRANQUE] = settings.STOCKEX_WEB_BOOT_ID
        sesion.save()
        self.credencial = credencial_pestana(SimpleNamespace(session=sesion))

    def request(self, **request):
        if settings.SESSION_COOKIE_NAME in self.cookies:
            request.setdefault("HTTP_X_STOCKEX_TAB", getattr(self, "credencial", ""))
        respuesta = super().request(**request)
        if CABECERA_PESTANA in respuesta:
            self.credencial = respuesta[CABECERA_PESTANA]
        return respuesta
