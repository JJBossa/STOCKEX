"""Mide respuestas locales de STOCKEX con una base sintética nueva."""

import argparse
import json
import os
import resource
import runpy
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter, process_time
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def percentiles(tiempos):
    orden = sorted(tiempos)
    return {
        "p50_ms": round(median(orden) * 1000, 3),
        "p95_ms": round(orden[(95 * len(orden) + 99) // 100 - 1] * 1000, 3),
    }


def medir(preparar, comprobar, repeticiones, conexion, *, plan=None):
    for _ in range(5):
        comprobar(preparar()())
    consultas = []

    def contar(execute, sql, params, many, context):
        consultas.append((sql, params))
        return execute(sql, params, many, context)

    invocar = preparar()
    with conexion.execute_wrapper(contar):
        respuesta = invocar()
    comprobar(respuesta)
    tiempos = []
    cpu = 0.0
    for _ in range(repeticiones):
        invocar = preparar()
        inicio_cpu = process_time()
        inicio = perf_counter()
        resultado = invocar()
        tiempos.append(perf_counter() - inicio)
        cpu += process_time() - inicio_cpu
        comprobar(resultado)
    if plan is not None:
        explicar(conexion, consultas, plan)
    return {
        **percentiles(tiempos),
        "cpu_media_ms": round(cpu * 1000 / repeticiones, 3),
        "sql": len(consultas),
        "bytes": len(respuesta.content),
        "encoding": respuesta.headers.get("Content-Encoding", "identity"),
    }


def explicar(conexion, consultas, destino):
    with conexion.cursor() as cursor, destino.open("w", encoding="utf8") as archivo:
        for sql, params in consultas:
            if not sql.lstrip().upper().startswith("SELECT"):
                continue
            cursor.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params)
            print(
                sql, *(fila[0] for fila in cursor), sep="\n", end="\n\n", file=archivo
            )


def sembrar(args):
    from inventario.models import Categoria, Cliente, Producto

    sinteticos = runpy.run_path(str(ROOT / "tests/datos_estadisticas.py"))
    with redirect_stdout(sys.stderr):
        datos = sinteticos["jornada"]()
    sinteticos["volumen"](datos, args.ventas, 365)
    categoria = Categoria.objects.create(nombre="Bebidas frías")
    productos = Producto.objects.bulk_create(
        [
            Producto(
                nombre=f"Bebida limón sintética {i:06d}",
                sku=f"{i:07d}",
                categoria=categoria if i % 3 else None,
                precio=900 + i % 10,
                stock=0 if i % 7 == 0 else 1000,
            )
            for i in range(1, args.productos + 1)
        ],
        batch_size=500,
    )
    clientes = [
        Cliente(nombre=f"Persona sintética {i:06d}", limite_credito=0)
        for i in range(1, args.clientes + 1)
    ]
    Cliente.objects.bulk_create(clientes, batch_size=500)
    return datos, productos[:3]


def comprobar(estado, **valores):
    def validar(respuesta):
        assert respuesta.status_code == estado, (
            respuesta.status_code,
            respuesta.content[:600],
        )
        if valores:
            cuerpo = respuesta.json()
            assert all(cuerpo.get(k) == v for k, v in valores.items()), cuerpo

    return validar


def escenarios(args, datos, productos, connection):
    from django.contrib.auth.models import Group, User
    from django.test import Client, override_settings
    from django.urls import reverse

    from inventario import caja
    from inventario.bloqueo_caja import id_sesion_activa

    admin, vendedor, cierre = Client(), Client(), Client()
    admin.force_login(datos["admin"])
    vendedor.force_login(datos["ana"])
    operador = User.objects.create_user("stk09c-cierre")
    operador.groups.add(Group.objects.get(name="Vendedor"))
    cierre.force_login(operador)
    activo = id_sesion_activa(datos["ana"])
    hoy = datos["hoy"]
    cliente = datos["principal"]
    cuenta = datos["cuenta_a"]

    def consulta(web, ruta, parametros=None, **headers):
        return lambda: lambda: web.get(ruta, parametros, headers=headers)

    def enviar(web, usuario, ruta, cuerpo, clave=None):
        headers = {
            "Idempotency-Key": clave or str(uuid4()),
            "X-Stockex-Account": str(usuario.pk),
        }
        return lambda: web.post(
            ruta, cuerpo, content_type="application/json", headers=headers
        )

    def preparar_cierre():
        sesion = caja.abrir_caja(
            operador, str(uuid4()), {"efectivo_inicial": 1000}
        ).registro
        return enviar(
            cierre,
            operador,
            reverse("caja_cerrar", args=[sesion.pk]),
            {"efectivo_contado": 1000, "huella": str(sesion.version_resumen)},
        )

    def venta(**campos):
        return lambda: enviar(
            vendedor,
            datos["ana"],
            "/pos/registrar-venta/",
            {"sesion_caja_id": activo, **campos},
        )

    items = [
        {"producto_id": p.pk, "cantidad": 1, "precio_visto": int(p.precio)}
        for p in productos
    ]
    rapida = {"modalidad": "rapida", "monto": 900}
    catalogo = "/api/catalogo-productos/"
    etag = vendedor.get(catalogo)["ETag"]
    params = {
        "periodo": "personalizado",
        "fecha_desde": hoy - timedelta(days=366),
        "fecha_hasta": hoy,
    }
    filtros_historial = {**params, "vendedor": datos["ana"].pk}

    def historial_mantenimiento():
        @override_settings(LIMPIEZA_DATOS_PRUEBA_HABILITADA=True)
        def preparar_respuesta():
            return admin.get("/ventas/", filtros_historial)

        return preparar_respuesta

    lecturas = {
        "inicio_vendedor": consulta(vendedor, "/"),
        "pos": consulta(vendedor, "/pos/"),
        "catalogo": consulta(vendedor, catalogo),
        "catalogo_gzip": consulta(vendedor, catalogo, **{"Accept-Encoding": "gzip"}),
        "caja": consulta(vendedor, "/caja/activa/"),
        "historial": consulta(
            admin, "/ventas/", {**params, "vendedor": datos["ana"].pk}
        ),
        "historial_mantenimiento": historial_mantenimiento,
        "inicio_admin": consulta(admin, "/"),
        "estadisticas": consulta(admin, "/estadisticas/", params),
        "estadisticas_dia": consulta(admin, "/estadisticas/", {"periodo": "hoy"}),
        "estadisticas_semana": consulta(
            admin, "/estadisticas/", {"periodo": "semana_actual"}
        ),
        "estadisticas_mes": consulta(admin, "/estadisticas/", {"periodo": "mes"}),
        "estadisticas_operador": consulta(
            admin, "/estadisticas/", {**params, "vendedor": datos["ana"].pk}
        ),
        "buscar_cliente": consulta(
            vendedor, "/fiados/clientes/", {"q": "Camila Campos"}
        ),
        "buscar_cliente_aproximado": consulta(
            vendedor, "/fiados/clientes/", {"q": "Camila Campso"}
        ),
        "directorio": consulta(admin, "/clientes/"),
        "ficha_cliente": consulta(admin, f"/clientes/{cliente.pk}/"),
        "fiados": consulta(admin, reverse("fiados_panel")),
    }
    operaciones = {
        nombre: (preparar, comprobar(200)) for nombre, preparar in lecturas.items()
    }
    operaciones.update(
        {
            "catalogo_304": (
                consulta(vendedor, catalogo, **{"If-None-Match": etag}),
                comprobar(304),
            ),
            "venta_efectivo": (
                venta(**rapida, metodo_pago="efectivo"),
                comprobar(201, total=900),
            ),
            "venta_tarjeta": (
                venta(**rapida, metodo_pago="tarjeta"),
                comprobar(201, total=900),
            ),
            "venta_transferencia": (
                venta(**rapida, metodo_pago="transferencia"),
                comprobar(201, total=900),
            ),
            "venta_detallada": (
                venta(modalidad="detallada", metodo_pago="tarjeta", items=items),
                comprobar(201, total=sum(i["precio_visto"] for i in items)),
            ),
            "fiado": (
                venta(
                    **{**rapida, "monto": 5},
                    metodo_pago="credito",
                    cliente_id=cliente.pk,
                ),
                comprobar(201, total=5, es_credito=True),
            ),
            "abono": (
                lambda: enviar(
                    vendedor,
                    datos["ana"],
                    reverse("fiados_abonar", args=[cuenta.pk]),
                    {
                        "sesion_caja_id": activo,
                        "importe": 1,
                        "metodo_pago": "efectivo",
                    },
                ),
                comprobar(201, importe=1),
            ),
            "cierre": (preparar_cierre, comprobar(201, efectivo_contado=1000)),
        }
    )
    reintentar = enviar(
        vendedor,
        datos["ana"],
        "/pos/registrar-venta/",
        {**rapida, "sesion_caja_id": activo, "metodo_pago": "tarjeta"},
    )
    comprobar(201, total=900)(reintentar())
    operaciones["reintento"] = (
        lambda: reintentar,
        comprobar(200, repetida=True, total=900),
    )

    resultados = {}
    for nombre, (preparar, validar) in operaciones.items():
        if args.operacion and nombre not in args.operacion:
            continue
        plan = (
            args.planes / (nombre + ".txt")
            if args.planes
            and nombre
            in {
                "estadisticas",
                "catalogo_304",
                "historial",
                "buscar_cliente",
                "ficha_cliente",
                "directorio",
            }
            else None
        )
        resultados[nombre] = medir(
            preparar, validar, args.muestras, connection, plan=plan
        )
    return resultados


def concurrencia(args):
    from django.contrib.auth.models import Group, User
    from django.db import DatabaseError, connection, connections
    from django.db.models import Sum

    from inventario import caja, fiados, registro_ventas
    from inventario.models import Cliente, PagoCliente, Venta

    grupo = Group.objects.get(name="Vendedor")
    operadores = [
        User.objects.create_user(f"stk09c-concurrente-{i}") for i in range(10)
    ]
    sesiones = []
    clientes = []
    cuentas = []
    for operador in operadores:
        operador.groups.add(grupo)
        sesion = caja.abrir_caja(
            operador, str(uuid4()), {"efectivo_inicial": 0}
        ).registro
        sesiones.append(sesion)
        cliente = Cliente.objects.create(
            nombre=f"Sintético {operador.pk}", limite_credito=0
        )
        clientes.append(cliente)
        venta = registro_ventas.registrar_venta(
            operador,
            str(uuid4()),
            {
                "modalidad": "rapida",
                "metodo_pago": "credito",
                "monto": 10000,
                "cliente_id": cliente.pk,
                "sesion_caja_id": sesion.pk,
            },
        )
        cuentas.append(venta.cuenta_id)

    def rapida(i, clave, *, cliente=None):
        return registro_ventas.registrar_venta(
            operadores[i],
            clave,
            {
                "modalidad": "rapida",
                "monto": 100,
                "sesion_caja_id": sesiones[i].pk,
                **(
                    {"metodo_pago": "credito", "cliente_id": cliente.pk}
                    if cliente
                    else {"metodo_pago": "tarjeta"}
                ),
            },
        ).venta

    def abono(i, clave, cuenta):
        return fiados.registrar_abono(
            operadores[i],
            cuenta,
            clave,
            {
                "sesion_caja_id": sesiones[i].pk,
                "importe": 1,
                "metodo_pago": "efectivo",
            },
        ).registro

    escenarios = {
        "ventas_cajas_distintas": (rapida, Venta, "total", 100),
        "ventas_misma_caja": (lambda i, clave: rapida(0, clave), Venta, "total", 100),
        "fiados_mismo_cliente": (
            lambda i, clave: rapida(i, clave, cliente=clientes[0]),
            Venta,
            "total",
            100,
        ),
        "abonos_distintas_cuentas": (
            lambda i, clave: abono(i, clave, cuentas[i]),
            PagoCliente,
            "monto",
            1,
        ),
        "abonos_misma_cuenta": (
            lambda i, clave: abono(i, clave, cuentas[0]),
            PagoCliente,
            "monto",
            1,
        ),
    }
    resultados = {}
    for nombre, (operar, modelo, campo, importe) in escenarios.items():
        resultados[nombre] = {}
        for cantidad in (1, 2, 5, 10):
            barrera = Barrier(cantidad + 1, timeout=15)
            claves = [
                [str(uuid4()) for _ in range(args.muestras)] for _ in range(cantidad)
            ]

            def trabajador(i):
                latencias, bloqueos, ids, errores = [], [], [], []
                try:
                    connection.ensure_connection()
                    barrera.wait()

                    def medir_bloqueo(execute, sql, params, many, context):
                        if (
                            "inventario_bloqueocaja" not in sql
                            or "FOR UPDATE" not in sql
                        ):
                            return execute(sql, params, many, context)
                        inicio = perf_counter()
                        try:
                            return execute(sql, params, many, context)
                        finally:
                            bloqueos.append(perf_counter() - inicio)

                    with connection.execute_wrapper(medir_bloqueo):
                        for clave in claves[i]:
                            inicio = perf_counter()
                            try:
                                ids.append(operar(i, clave).pk)
                                latencias.append(perf_counter() - inicio)
                            except (
                                DatabaseError,
                                caja.ErrorCaja,
                                registro_ventas.ErrorRegistroVenta,
                            ) as error:
                                causa = error.__cause__
                                codigo = getattr(
                                    causa, "sqlstate", getattr(causa, "pgcode", None)
                                )
                                errores.append(
                                    codigo
                                    or str(
                                        getattr(error, "estado", type(error).__name__)
                                    )
                                )
                finally:
                    connections.close_all()
                return latencias, bloqueos, ids, errores

            with ThreadPoolExecutor(max_workers=cantidad) as concurridos:
                futuros = [concurridos.submit(trabajador, i) for i in range(cantidad)]
                inicio = perf_counter()
                barrera.wait()
                acumulados = [futuro.result() for futuro in futuros]
                duracion = perf_counter() - inicio
            latencias, bloqueos, ids, errores = (
                [valor for parte in partes for valor in parte]
                for partes in zip(*acumulados)
            )
            assert len(ids) == cantidad * args.muestras and not errores, errores
            numero_antes = modelo.objects.count()
            assert operar(0, claves[0][0]).pk == acumulados[0][2][0]
            assert modelo.objects.count() == numero_antes
            total = modelo.objects.filter(pk__in=ids).aggregate(total=Sum(campo))[
                "total"
            ]
            assert len(ids) == len(set(ids)) and total == len(ids) * importe
            resultados[nombre][cantidad] = {
                "operaciones": len(ids),
                "ops_s": round(len(ids) / duracion, 1),
                **percentiles(latencias),
                "bloqueo_sql": percentiles(bloqueos),
                "errores": errores,
                "duplicados": len(ids) - len(set(ids)),
            }
    return resultados


def ejecutar(args, temporal):
    os.chdir(args.arbol)
    sys.path.insert(0, str(args.arbol))
    archivo = args.sqlite or Path(temporal) / "medicion.sqlite3"
    if not args.postgres and archivo.exists():
        raise SystemExit("La base SQLite debe ser nueva.")
    os.environ.update(
        DJANGO_SETTINGS_MODULE="control_stock.settings",
        DATABASE_URL=args.postgres or f"sqlite:///{archivo}",
        DEBUG="True",
        SECRET_KEY="stockex-benchmark-local",
        CIERRE_CORREO_HABILITADO="False",
    )
    import django

    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection
    from django.test import override_settings

    if connection.introspection.table_names():
        raise SystemExit("La base debe estar vacía.")
    with override_settings(
        DEBUG=False,
        ALLOWED_HOSTS=["testserver"],
        SECURE_SSL_REDIRECT=False,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        PASSWORD_HASHERS=(
            settings.PASSWORD_HASHERS
            if args.solo_datos
            else ["django.contrib.auth.hashers.MD5PasswordHasher"]
        ),
        STATIC_ROOT=temporal,
        LIMPIEZA_DATOS_PRUEBA_HABILITADA=False,
    ):
        call_command("migrate", verbosity=0, interactive=False)
        datos, productos = sembrar(args)
        if args.solo_datos:
            return
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE")
            cursor.execute(
                "SELECT version()" if args.postgres else "SELECT sqlite_version()"
            )
            version = cursor.fetchone()[0]
        resultados = (
            concurrencia(args)
            if args.concurrencia
            else escenarios(args, datos, productos, connection)
        )
        print(
            json.dumps(
                {
                    "motor": version,
                    "muestras": args.muestras,
                    "calentamiento": 0 if args.concurrencia else 5,
                    "ventas_historicas": args.ventas,
                    "productos": args.productos,
                    "clientes_adicionales": args.clientes,
                    "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "operaciones": resultados,
                },
                indent=2,
            )
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arbol", type=Path, default=ROOT)
    parser.add_argument("--ventas", type=int, default=10_000)
    parser.add_argument("--productos", type=int, choices=[531, 5000], default=5000)
    parser.add_argument("--clientes", type=int, default=1000)
    parser.add_argument("--muestras", type=int, default=30)
    parser.add_argument("--operacion", action="append")
    base = parser.add_mutually_exclusive_group()
    base.add_argument("--sqlite", type=Path)
    base.add_argument("--postgres")
    parser.add_argument("--planes", type=Path)
    parser.add_argument("--solo-datos", action="store_true")
    parser.add_argument("--concurrencia", action="store_true")
    args = parser.parse_args()
    args.arbol = args.arbol.resolve()
    if args.sqlite:
        args.sqlite = args.sqlite.resolve()
    if args.postgres:
        url = urlsplit(args.postgres)
        if (
            url.scheme != "postgresql"
            or url.hostname != "127.0.0.1"
            or not url.path.startswith("/stk09c_")
            or url.query
        ):
            parser.error(
                "PostgreSQL requiere una base sintética stk09c_* en 127.0.0.1."
            )
    if args.concurrencia and not args.postgres:
        parser.error("--concurrencia requiere PostgreSQL.")
    if args.planes:
        if not args.postgres:
            parser.error("--planes requiere PostgreSQL.")
        args.planes = args.planes.resolve()
        args.planes.mkdir(parents=True, exist_ok=True)
    if args.muestras < 1 or args.ventas < 0 or args.clientes < 0:
        parser.error("Indica cantidades válidas.")
    if args.solo_datos and not (args.sqlite or args.postgres):
        parser.error(
            "--solo-datos requiere una base persistente indicada explícitamente."
        )
    with TemporaryDirectory(prefix="stk09c-") as temporal:
        ejecutar(args, temporal)


if __name__ == "__main__":
    main()
