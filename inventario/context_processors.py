"""Traducciones y permisos de la navegación compartida."""

from django.conf import settings

from .translations import get_translations_dict, translate


def translations(request):
    idioma = settings.LANGUAGE_CODE
    textos = get_translations_dict(idioma)
    return {
        "translations": textos,
        "t": textos,
        "translate": lambda texto: translate(texto, idioma),
        "current_language": idioma,
    }


def permisos_navegacion(request):
    from .views_exportacion_avanzada import exportaciones_autorizadas
    from .limpieza_financiera import PERMISOS

    usuario = request.user
    activo = usuario.is_authenticated and usuario.is_active
    grupos = set()
    if activo and not usuario.is_superuser:
        grupos = set(
            usuario.groups.filter(name__in=("Administrador", "Vendedor")).values_list(
                "name", flat=True
            )
        )
    es_admin = activo and (usuario.is_superuser or "Administrador" in grupos)
    rol = "Administrador" if es_admin else ("Vendedor" if "Vendedor" in grupos else "")
    return {
        "es_administrador_nav": es_admin,
        "rol_navegacion": rol,
        "puede_exportar_avanzado": es_admin
        and bool(exportaciones_autorizadas(request.user)),
        "puede_mantenimiento_nav": es_admin
        and any(request.user.has_perms(permisos) for permisos in PERMISOS.values()),
    }
