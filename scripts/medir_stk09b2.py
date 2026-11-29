"""Compara tiempos locales y consultas de Django en una base sintética desechable."""

import argparse
import json
import os
import runpy
import sys
from contextlib import redirect_stdout
from datetime import timedelta
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def medir(cliente, url, repeticiones, conexion):
    assert cliente.get(url).status_code == 200
    sql = 0

    def contar(execute, consulta, params, many, context):
        nonlocal sql
        sql += 1
        return execute(consulta, params, many, context)

    with conexion.execute_wrapper(contar):
        respuesta = cliente.get(url)
    assert sql > 0
    tiempos = []
    for _ in range(repeticiones):
        inicio = perf_counter()
        resultado = cliente.get(url)
        tiempos.append((perf_counter() - inicio) * 1000)
        assert resultado.status_code == 200
    return {
        "mediana_ms": round(median(tiempos), 2),
        "p95_ms": round(sorted(tiempos)[ceil(repeticiones * 0.95) - 1], 2),
        "sql": sql,
        "bytes_html": len(respuesta.content),
    }


def ejecutar(args, directorio):
    codigo = args.base or ROOT
    os.chdir(codigo)
    sys.path.insert(0, str(codigo))
    os.environ.update(
        DJANGO_SETTINGS_MODULE="control_stock.settings",
        DATABASE_URL=f"sqlite:///{directorio}/medicion.sqlite3",
        DEBUG="True",
    )

    import django

    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection
    from django.test import Client, override_settings

    settings.DEBUG = False
    with override_settings(
        ALLOWED_HOSTS=["testserver"],
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
        STATIC_ROOT=ROOT / "staticfiles",
    ):
        assert Path(connection.settings_dict["NAME"]).parent == Path(directorio)
        call_command("migrate", verbosity=0, interactive=False)
        sinteticos = runpy.run_path(str(ROOT / "tests/datos_estadisticas.py"))
        with redirect_stdout(sys.stderr):
            datos = sinteticos["jornada"]()
        sinteticos["volumen"](datos, args.ventas, 170)
        admin, vendedor = Client(), Client()
        admin.force_login(datos["admin"])
        vendedor.force_login(datos["ana"])
        desde = datos["hoy"] - timedelta(days=179)
        filtros = (
            f"periodo=personalizado&fecha_desde={desde}&fecha_hasta={datos['hoy']}"
        )
        operador = f"vendedor={datos['ana'].pk}"
        rutas = [
            ("inicio_admin", admin, "/"),
            ("historial_operador", admin, f"/ventas/?{filtros}&{operador}"),
            ("supervision", admin, "/caja/supervision/"),
            ("inicio_vendedor", vendedor, "/"),
            ("pos_vendedor", vendedor, "/pos/"),
        ]
        if args.base:
            rutas += [
                (
                    "reporte_previo",
                    admin,
                    f"/reportes/?fecha_desde={desde}&fecha_hasta={datos['hoy']}",
                )
            ]
        else:
            rutas += [
                ("estadisticas", admin, f"/estadisticas/?{filtros}"),
                (
                    "estadisticas_operador",
                    admin,
                    f"/estadisticas/?{filtros}&{operador}",
                ),
            ]
        metricas = {
            nombre: medir(cliente, url, args.repeticiones, connection)
            for nombre, cliente, url in rutas
        }
        print(json.dumps(metricas, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base", type=Path, help="Árbol de referencia exportado de Git."
    )
    parser.add_argument("--ventas", type=int, default=18_000)
    parser.add_argument("--repeticiones", type=int, default=30)
    args = parser.parse_args()
    if args.base:
        args.base = args.base.resolve()
    with TemporaryDirectory(prefix="stk09b2-medicion-") as td:
        ejecutar(args, td)


if __name__ == "__main__":
    main()
