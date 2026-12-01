import os
import re
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import BoundedSemaphore

import requests
from django.conf import settings

from .soporte_imagenes import MAX_SALIDA


class AlmacenamientoSoporteError(Exception):
    pass


class AlmacenamientoSoporteOcupado(AlmacenamientoSoporteError):
    pass


_cupo_supabase = BoundedSemaphore(3)


@contextmanager
def cupo_almacenamiento(proveedor):
    remoto = proveedor == "supabase"
    if remoto and not _cupo_supabase.acquire(blocking=False):
        raise AlmacenamientoSoporteOcupado
    try:
        yield
    finally:
        if remoto:
            _cupo_supabase.release()


class AlmacenamientoLocal:
    nombre = "local"

    def __init__(self, raiz):
        self.raiz = raiz

    def guardar(self, objeto, imagen):
        temporal = None
        try:
            self.raiz.mkdir(parents=True, exist_ok=True, mode=0o700)
            with NamedTemporaryFile(
                dir=self.raiz, prefix=".carga-", delete=False
            ) as archivo:
                temporal = Path(archivo.name)
                archivo.write(imagen.contenido)
                archivo.flush()
                os.fsync(archivo.fileno())
            try:
                os.link(temporal, self.raiz / objeto)
            except FileExistsError:
                if self.leer(objeto) != imagen.contenido:
                    raise AlmacenamientoSoporteError from None
        except OSError:
            raise AlmacenamientoSoporteError from None
        finally:
            if temporal:
                try:
                    temporal.unlink(missing_ok=True)
                except OSError:
                    raise AlmacenamientoSoporteError from None

    def leer(self, objeto):
        try:
            with (self.raiz / objeto).open("rb") as archivo:
                return archivo.read(MAX_SALIDA + 1)
        except OSError:
            raise AlmacenamientoSoporteError from None

    def borrar(self, objeto):
        try:
            (self.raiz / objeto).unlink(missing_ok=True)
        except OSError:
            raise AlmacenamientoSoporteError from None


class AlmacenamientoSupabase:
    nombre = "supabase"

    def __init__(self, url, bucket, clave):
        self.url = f"{url}/storage/v1/object/{bucket}"
        self.url_lectura = f"{url}/storage/v1/object/authenticated/{bucket}"
        self.headers = {"apikey": clave}
        if not clave.startswith("sb_secret_"):
            self.headers["Authorization"] = f"Bearer {clave}"

    def _solicitar(self, metodo, url, **opciones):
        headers = {**self.headers, **opciones.pop("headers", {})}
        try:
            return requests.request(
                metodo,
                url,
                headers=headers,
                timeout=(2, 5),
                allow_redirects=False,
                stream=True,
                **opciones,
            )
        except requests.RequestException:
            raise AlmacenamientoSoporteError from None

    def guardar(self, objeto, imagen):
        try:
            with self._solicitar(
                "POST",
                f"{self.url}/{objeto}",
                data=imagen.contenido,
                headers={"Content-Type": imagen.mime, "x-upsert": "false"},
            ) as respuesta:
                if respuesta.status_code in (200, 201):
                    return
        except AlmacenamientoSoporteError:
            pass
        # The object may already exist after an interrupted response or retry.
        if self.leer(objeto) != imagen.contenido:
            raise AlmacenamientoSoporteError

    def leer(self, objeto):
        contenido = bytearray()
        try:
            with self._solicitar("GET", f"{self.url_lectura}/{objeto}") as respuesta:
                if respuesta.status_code != 200:
                    raise AlmacenamientoSoporteError
                for bloque in respuesta.iter_content(64 * 1024):
                    contenido.extend(bloque)
                    if len(contenido) > MAX_SALIDA:
                        raise AlmacenamientoSoporteError
        except requests.RequestException:
            raise AlmacenamientoSoporteError from None
        return bytes(contenido)

    def borrar(self, objeto):
        with self._solicitar(
            "DELETE", self.url, json={"prefixes": [objeto]}
        ) as respuesta:
            if respuesta.status_code != 200:
                raise AlmacenamientoSoporteError


def obtener_almacenamiento(nombre):
    if nombre == "local" and settings.DEBUG and not settings.SOPORTE_EN_RENDER:
        configurada = settings.SOPORTE_ADJUNTOS_LOCAL
        if configurada and Path(configurada).is_absolute():
            try:
                raiz = Path(configurada).resolve()
                publicas = [
                    settings.BASE_DIR,
                    settings.MEDIA_ROOT,
                    settings.STATIC_ROOT,
                ]
                accesible = any(
                    item and raiz.is_relative_to(Path(item).resolve())
                    for item in publicas
                )
            except (OSError, RuntimeError):
                raise AlmacenamientoSoporteError from None
            if not accesible:
                return AlmacenamientoLocal(raiz)
    if nombre == "supabase":
        url = settings.SOPORTE_SUPABASE_URL.rstrip("/")
        bucket = settings.SOPORTE_SUPABASE_BUCKET
        clave = settings.SOPORTE_SUPABASE_CLAVE
        if (
            re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url)
            and re.fullmatch(r"[a-z0-9][a-z0-9-]{2,62}", bucket)
            and clave
        ):
            return AlmacenamientoSupabase(url, bucket, clave)
    raise AlmacenamientoSoporteError


def proveedor_carga():
    if settings.SOPORTE_ADJUNTOS_HABILITADOS:
        try:
            return obtener_almacenamiento(settings.SOPORTE_ADJUNTOS_BACKEND)
        except AlmacenamientoSoporteError:
            pass
    return None


def leer_adjunto(adjunto):
    contenido = obtener_almacenamiento(adjunto.proveedor).leer(adjunto.objeto)
    if (
        len(contenido) != adjunto.bytes
        or sha256(contenido).hexdigest() != adjunto.sha256
    ):
        raise AlmacenamientoSoporteError
    return contenido
