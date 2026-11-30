import json
import logging
import re
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import serializers
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from .models import (
    Categoria,
    Factura,
    ItemFactura,
    MovimientoStock,
    Producto,
    Proveedor,
)
from .utils import es_administrador

logger = logging.getLogger(__name__)
NOMBRE_COPIA = re.compile(r"backup_[0-9]{8}_[0-9]{6}(?:_[0-9a-f]{32})?\.json")


def directorio_backups():
    return Path(__file__).resolve().parent.parent.parent / "backups"


@login_required
@require_POST
def crear_backup(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    temporal = None
    try:
        directorio = directorio_backups()
        directorio.mkdir(exist_ok=True)
        fecha = timezone.localtime()
        destino = directorio / f"backup_{fecha:%Y%m%d_%H%M%S}_{uuid4().hex}.json"
        datos = {
            nombre: serializers.serialize("json", modelo.objects.all())
            for nombre, modelo in (
                ("categorias", Categoria),
                ("productos", Producto),
                ("proveedores", Proveedor),
                ("facturas", Factura),
                ("items_factura", ItemFactura),
                ("movimientos_stock", MovimientoStock),
            )
        }
        datos["metadata"] = {
            "fecha_backup": fecha.isoformat(),
            "usuario": request.user.username,
            "total_productos": Producto.objects.count(),
            "total_categorias": Categoria.objects.count(),
        }
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directorio, delete=False
        ) as archivo:
            temporal = Path(archivo.name)
            json.dump(datos, archivo, indent=2, ensure_ascii=False)
        temporal.replace(destino)
        messages.success(request, f"Copia de catálogo creada: {destino.name}.")
    except Exception:
        logger.exception("No se pudo crear la copia de catálogo.")
        messages.error(
            request, "No se pudo crear la copia de catálogo. Vuelve a intentarlo."
        )
    finally:
        if temporal:
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                logger.exception("No se pudo retirar el archivo temporal de copia.")
    return redirect("gestionar_backups")


@login_required
@require_safe
def gestionar_backups(request):
    if not es_administrador(request.user):
        return redirect("inicio")
    if not request.user.is_superuser:
        raise PermissionDenied

    backups = []
    for archivo in sorted(directorio_backups().glob("backup_*.json"), reverse=True):
        if (
            not NOMBRE_COPIA.fullmatch(archivo.name)
            or archivo.is_symlink()
            or not archivo.is_file()
        ):
            continue
        try:
            datos = archivo.stat()
        except FileNotFoundError:
            continue
        backups.append(
            {
                "nombre": archivo.name,
                "tamaño": datos.st_size / 1024,
                "fecha": datetime.fromtimestamp(
                    datos.st_mtime, tz=timezone.get_current_timezone()
                ),
            }
        )
    return render(request, "inventario/gestionar_backups.html", {"backups": backups})


@login_required
@require_safe
def descargar_backup(request, nombre_archivo):
    if not request.user.is_superuser:
        raise PermissionDenied
    if not NOMBRE_COPIA.fullmatch(nombre_archivo):
        raise Http404
    backup = directorio_backups() / nombre_archivo
    if backup.is_symlink() or not backup.is_file():
        raise Http404
    try:
        return FileResponse(
            backup.open("rb"), as_attachment=True, filename=nombre_archivo
        )
    except FileNotFoundError as error:
        raise Http404 from error


@login_required
@require_POST
def eliminar_backup(request, nombre_archivo):
    if not request.user.is_superuser:
        raise PermissionDenied
    return JsonResponse(
        {"error": "La eliminación de copias está suspendida."}, status=423
    )
