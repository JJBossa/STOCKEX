#!/usr/bin/env python3
"""Mide el panel con datos reproducibles en una base PostgreSQL local vacía."""

import argparse
import json
import os
import resource
import statistics
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier, Event
from time import perf_counter, sleep
from unittest.mock import patch
from uuid import uuid4

import django
from django.db import connection, connections

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "control_stock.settings")


def preparar():
    from django.contrib.auth.models import Group, User
    from django.core.management import call_command
    from django.utils import timezone

    from inventario import caja
    from inventario.historial_ventas import SANTIAGO, inicio_dia_chileno
    from inventario.models import Categoria, Cliente, Producto, Venta

    if Venta.objects.exists() or Producto.objects.exists() or User.objects.exists():
        raise SystemExit(
            "La base sintética debe estar vacía. Usa una base local nueva."
        )
    call_command("crear_grupos_permisos", verbosity=0)
    admin = User.objects.create_user("medicion-admin")
    admin.groups.add(Group.objects.get(name="Administrador"))
    vendedor = User.objects.create_user("medicion-operador")
    vendedor.groups.add(Group.objects.get(name="Vendedor"))
    categorias = Categoria.objects.bulk_create(
        [Categoria(nombre=f"Categoría sintética {i:02d}") for i in range(11)]
    )
    productos = Producto.objects.bulk_create(
        [
            Producto(
                nombre=f"Producto sintético {i:03d}",
                precio=400 + i * 7,
                precio_compra=i * 3 if i % 9 else None,
                categoria=categorias[i % len(categorias)] if i % 7 else None,
                stock=100,
            )
            for i in range(531)
        ]
    )
    clientes = Cliente.objects.bulk_create(
        [Cliente(nombre=f"Cliente sintético {i:02d}") for i in range(26)]
    )
    hoy = timezone.localdate(timezone=SANTIAGO)
    inicio = inicio_dia_chileno(hoy)
    sesion = caja.abrir_caja(
        vendedor, str(uuid4()), {"efectivo_inicial": 20000}
    ).registro
    return admin, vendedor, productos, categorias, clientes, inicio, sesion


def cargar(datos, desde, hasta):
    from django.utils import timezone

    from inventario.models import (
        AnulacionVenta,
        CuentaPorCobrar,
        ItemVenta,
        PagoCliente,
        SesionCaja,
        Venta,
    )

    admin, vendedor, productos, categorias, clientes, inicio, activa = datos
    nombres_categorias = {c.pk: c.nombre for c in categorias}
    metodos = ("efectivo", "tarjeta", "transferencia")
    tramo_hoy = timezone.now() - inicio
    for base in range(desde, hasta, 1000):
        ventas, detalles, fechas = [], [], []
        for i in range(base, min(base + 1000, hasta)):
            j = i % 409
            desplazamiento = j % 27 if j < 74 else 1 + j % 360
            fecha = (
                inicio + tramo_hoy * (1 + i % 19) / 22
                if j < 12
                else inicio - timedelta(days=desplazamiento, hours=1 + i % 14)
            )
            metodo = "credito" if i % 17 == 1 else metodos[(i // 7) % 3]
            modalidad = ("rapida" if i % 5 == 0 else "detallada") if i % 13 else None
            items = []
            if modalidad != "rapida" and i % 13:
                for k in range(1 + i % 5):
                    producto = productos[(i * 31 + k * 39) % 510]
                    unidades = 1 + (i + k) % 5
                    items.append((producto, unidades))
            total = sum(p.precio * u for p, u in items) if items else 500 + i % 1000
            ventas.append(
                Venta(
                    numero_venta=f"STK10F-{i:07d}",
                    modalidad=modalidad,
                    total=total,
                    subtotal=total,
                    metodo_pago=metodo,
                    es_credito=metodo == "credito",
                    usuario=vendedor,
                    sesion_caja=activa,
                    cliente=clientes[i % 26] if metodo == "credito" else None,
                    monto_recibido=total if metodo != "credito" else 0,
                    cancelada=i % 53 == 0 and metodo != "credito",
                )
            )
            detalles.append(items)
            fechas.append(fecha)
        Venta.objects.bulk_create(ventas)
        lineas, cuentas, anulaciones = [], [], []
        for venta, items, fecha in zip(ventas, detalles, fechas):
            venta.fecha = fecha
            for producto, cantidad in items:
                lineas.append(
                    ItemVenta(
                        venta=venta,
                        producto=producto,
                        nombre_producto=producto.nombre,
                        cantidad=cantidad,
                        precio_unitario=producto.precio,
                        subtotal=cantidad * producto.precio,
                        costo_unitario_historico=producto.precio_compra,
                        categoria_historica_id=producto.categoria_id,
                        categoria_historica_nombre=nombres_categorias.get(
                            producto.categoria_id, ""
                        ),
                    )
                )
            if venta.es_credito:
                cuentas.append(
                    CuentaPorCobrar(
                        venta=venta,
                        cliente_id=venta.cliente_id,
                        monto_total=venta.total,
                        fecha_emision=fecha.date(),
                        fecha_vencimiento=fecha.date() + timedelta(days=14),
                        monto_pagado=100,
                        estado="parcial",
                        fiado_seguro=True,
                    )
                )
            if venta.cancelada:
                anulaciones.append(
                    AnulacionVenta(venta=venta, usuario=admin, motivo="Sintético")
                )
        Venta.objects.bulk_update(ventas, ["fecha"], batch_size=1000)
        ItemVenta.objects.bulk_create(lineas)
        CuentaPorCobrar.objects.bulk_create(cuentas)
        PagoCliente.objects.bulk_create(
            [
                PagoCliente(
                    cuenta_por_cobrar=c,
                    monto=100,
                    fecha_pago=c.fecha_emision,
                    usuario=vendedor,
                    metodo_pago="efectivo",
                    sesion_caja=activa,
                    clave=uuid4(),
                )
                for c in cuentas
            ]
        )
        AnulacionVenta.objects.bulk_create(anulaciones)
        for a in anulaciones:
            a.fecha = a.venta.fecha + timedelta(hours=1)
        AnulacionVenta.objects.bulk_update(anulaciones, ["fecha"])
    if desde == 0:
        for i in range(320):
            momento = inicio - timedelta(days=i + 1)
            diferencia = (0, -150, 240)[i % 3]
            sesion = SesionCaja.objects.create(
                propietario=vendedor,
                abierta_por=vendedor,
                clave_apertura=uuid4(),
                efectivo_inicial=20000,
                cerrada_en=momento,
                cerrada_por=admin,
                clave_cierre=uuid4(),
                efectivo_contado=20000 + diferencia,
                resumen_cierre={
                    "clasificacion": ("cuadrada", "faltante", "sobrante")[i % 3],
                    "diferencia": diferencia,
                },
            )
            SesionCaja.objects.filter(pk=sesion.pk).update(
                abierta_en=momento - timedelta(hours=10)
            )
    with connection.cursor() as cursor:
        cursor.execute("ANALYZE")


def p95(valores):
    orden = sorted(valores)
    return orden[-1 - len(orden) // 20]


def medir(cliente, ruta, filtros, repeticiones):
    from inventario import views_administracion

    resultados = []
    tomas = []
    en_negocio = False
    contexto = views_administracion.contexto_estadisticas

    def servicio(*args):
        nonlocal en_negocio
        en_negocio = True
        try:
            return contexto(*args)
        finally:
            en_negocio = False

    def medir_sql(execute, sql, params, many, context):
        ini = perf_counter()
        respuesta = execute(sql, params, many, context)
        tomas[-1].append(
            (
                sql,
                params,
                perf_counter() - ini,
                max(0, context["cursor"].rowcount),
                en_negocio and sql.lstrip().startswith(("SELECT", "WITH")),
            )
        )
        return respuesta

    cliente.get(ruta, filtros)
    with patch.object(views_administracion, "contexto_estadisticas", servicio):
        for _ in range(repeticiones):
            tomas.append([])
            inicio = perf_counter()
            with connection.execute_wrapper(medir_sql):
                respuesta = cliente.get(ruta, filtros)
            total = perf_counter() - inicio
            if respuesta.status_code != 200:
                raise RuntimeError(f"{ruta}: HTTP {respuesta.status_code}")
            contenido = respuesta.content
            principal = contenido.partition(b"<main")[2].partition(b"</main>")[0]
            resultados.append((total, len(contenido), len(principal)))
    selectores = [
        (s, p)
        for s, p, _, _, _ in tomas[-1]
        if s.lstrip().startswith(("SELECT", "WITH"))
    ]
    negocio = [fila for fila in tomas[-1] if fila[4]]
    return {
        "ms_p95_total": round(1000 * p95([x[0] for x in resultados]), 1),
        "ms_p95_sql": round(1000 * p95([sum(q[2] for q in t) for t in tomas]), 1),
        "consultas_negocio": len(negocio),
        "consultas_compartidas": len(tomas[-1]) - len(negocio),
        "filas_sql": sum(q[3] for q in tomas[-1]),
        "http_bytes": max(x[1] for x in resultados),
        "html_panel_bytes": max(x[2] for x in resultados),
        "sql_bytes_estimados": explicar(selectores),
        "sql_negocio_bytes_estimados": explicar([(f[0], f[1]) for f in negocio]),
        "rss_max_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }, negocio


def explicar(selectores):
    volumen = 0
    with connection.cursor() as cursor:
        for sql, params in selectores:
            cursor.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, params)
            plan = cursor.fetchone()[0][0]["Plan"]
            volumen += plan["Actual Rows"] * plan["Plan Width"]
    return volumen


def inventario_indices():
    nombres = [
        "inventario_venta",
        "inventario_itemventa",
        "inventario_pagocliente",
        "inventario_sesioncaja",
        "inventario_anulacionventa",
        "inventario_cuentaporcobrar",
        "inventario_producto",
    ]
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT table_name, pg_table_size(table_name::regclass),
                pg_indexes_size(table_name::regclass)
                FROM unnest(%s::text[]) AS n(table_name)""",
            [nombres],
        )
        tamanos = cursor.fetchall()
        cursor.execute(
            """SELECT tablename, indexname, indexdef, pg_relation_size(indexname::regclass)
                FROM pg_indexes WHERE tablename = ANY(%s) ORDER BY tablename, indexname""",
            [nombres],
        )
        indices = cursor.fetchall()
    return {"tablas_bytes": tamanos, "indices_bytes": indices}


def plan_principal(negocio):
    sql, params, *_ = max(negocio, key=lambda q: q[2])
    with connection.cursor() as cursor:
        cursor.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params)
        return [f[0] for f in cursor.fetchall()]


def concurrencia(datos, con_panel):
    from inventario import caja, fiados
    from inventario.models import MovimientoStock, PagoCliente, RegistroVenta, Venta
    from inventario.registro_ventas import registrar_venta
    from tests.cliente_web import ClienteWeb

    admin, vendedor, productos, _, clientes, _, activa = datos
    producto = productos[3]
    solicitud = {
        "modalidad": "detallada",
        "metodo_pago": "efectivo",
        "sesion_caja_id": activa.pk,
        "items": [
            {
                "producto_id": producto.pk,
                "cantidad": 1,
                "precio_visto": int(producto.precio),
            }
        ],
    }
    cuenta = registrar_venta(
        vendedor,
        str(uuid4()),
        {
            **solicitud,
            "metodo_pago": "credito",
            "cliente_id": clientes[0].pk,
            "items": [{**solicitud["items"][0], "cantidad": 100}],
        },
    ).cuenta_id
    anterior = caja.resumir_caja(activa)
    antes = (
        Venta.objects.count(),
        PagoCliente.objects.count(),
        RegistroVenta.objects.count(),
    )
    deten = Event()
    barrera = Barrier(3 if con_panel else 2)
    bloqueadores = defaultdict(int)

    def escritura(tipo):
        usuario = type(vendedor).objects.get(pk=vendedor.pk)
        tiempos, claves = [], []
        barrera.wait(timeout=10)
        try:
            for _ in range(30):
                clave = str(uuid4())
                ini = perf_counter()
                if tipo == "ventas":
                    registrar_venta(usuario, clave, solicitud)
                else:
                    fiados.registrar_abono(
                        usuario,
                        cuenta,
                        clave,
                        {
                            "importe": 125,
                            "metodo_pago": "efectivo",
                            "sesion_caja_id": activa.pk,
                        },
                    )
                tiempos.append(perf_counter() - ini)
                claves.append(clave)
                sleep(0.012)
            if tipo == "ventas":
                assert registrar_venta(usuario, claves[-1], solicitud).repetida
            else:
                assert fiados.registrar_abono(
                    usuario,
                    cuenta,
                    claves[-1],
                    {
                        "importe": 125,
                        "metodo_pago": "efectivo",
                        "sesion_caja_id": activa.pk,
                    },
                ).repetida
            return {
                "p50_ms": round(1000 * statistics.median(tiempos), 1),
                "p95_ms": round(1000 * p95(tiempos), 1),
            }
        finally:
            connections.close_all()

    def lector():
        cliente = ClienteWeb(HTTP_HOST="localhost")
        cliente.force_login(admin)
        connection.ensure_connection()
        pid = connection.connection.get_backend_pid()
        barrera.wait(timeout=10)
        n = 0
        try:
            while not deten.is_set():
                assert (
                    cliente.get("/estadisticas/", {"periodo": "anio"}).status_code
                    == 200
                )
                n += 1
            return n, pid
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=3) as pool:
        lector_futuro = pool.submit(lector) if con_panel else None
        operaciones = {k: pool.submit(escritura, k) for k in ("ventas", "abonos")}
        while not all(x.done() for x in operaciones.values()):
            with connection.cursor() as cursor:
                cursor.execute("""SELECT bloqueo
                    FROM pg_stat_activity a CROSS JOIN LATERAL unnest(pg_blocking_pids(a.pid)) bloqueo
                    WHERE a.datname = current_database()""")
                for (pid,) in cursor:
                    bloqueadores[pid] += 1
            sleep(0.01)
        deten.set()
        tiempos = {k: v.result() for k, v in operaciones.items()}
        consultas, pid = lector_futuro.result() if lector_futuro else (0, None)
    final = caja.resumir_caja(activa)
    assert (
        Venta.objects.count(),
        PagoCliente.objects.count(),
        RegistroVenta.objects.count(),
    ) == (
        antes[0] + 30,
        antes[1] + 30,
        antes[2] + 30,
    )
    assert final["efectivo_esperado"] - anterior["efectivo_esperado"] == 30 * (
        producto.precio + 125
    )
    producto.refresh_from_db()
    assert producto.stock == 100 and not MovimientoStock.objects.exists()
    assert not bloqueadores[pid]
    return {
        **tiempos,
        "lecturas_panel": consultas,
        "muestras_bloqueadas_por_panel": bloqueadores[pid],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--escalas", type=int, nargs="+", default=[3000, 30000, 100000])
    parser.add_argument("--repeticiones", type=int, default=20)
    parser.add_argument("--concurrencia", action="store_true")
    args = parser.parse_args()
    if args.repeticiones < 1 or min(args.escalas) < 1:
        parser.error("Las escalas y repeticiones deben ser positivas.")
    django.setup()
    base = connection.settings_dict
    if (
        connection.vendor != "postgresql"
        or base["HOST"] not in {"127.0.0.1", "::1", "localhost"}
        or not base["NAME"].startswith("stk10f_")
    ):
        raise SystemExit(
            "Usa PostgreSQL local y una base sintética con nombre stk10f_…"
        )
    from django.utils import timezone

    from tests.cliente_web import ClienteWeb

    datos = preparar()
    cliente = ClienteWeb(HTTP_HOST="localhost")
    cliente.force_login(datos[0])
    hoy = timezone.localdate()
    desde = 0
    for hasta in sorted(set(args.escalas)):
        cargar(datos, desde, hasta)
        desde = hasta
        for escenario, ruta, filtros in (
            ("hoy", "/estadisticas/", {"periodo": "hoy"}),
            ("mes", "/estadisticas/", {"periodo": "mes", "comparar": "1"}),
            ("año", "/estadisticas/", {"periodo": "anio"}),
            (
                "personalizado_anual",
                "/estadisticas/",
                {
                    "periodo": "personalizado",
                    "fecha_desde": hoy - timedelta(days=350),
                    "fecha_hasta": hoy,
                    "comparar": "1",
                },
            ),
            ("xlsx", "/estadisticas/exportar/xlsx/", {"periodo": "anio"}),
            ("pdf", "/estadisticas/exportar/pdf/", {"periodo": "anio"}),
        ):
            resultado, negocio = medir(cliente, ruta, filtros, args.repeticiones)
            print(
                json.dumps({"ventas": hasta, "escenario": escenario, **resultado}),
                flush=True,
            )
            if escenario == "año":
                print(
                    json.dumps(
                        {"ventas": hasta, "plan_mas_costoso": plan_principal(negocio)}
                    ),
                    flush=True,
                )
        print(json.dumps({"ventas": hasta, **inventario_indices()}), flush=True)
    if args.concurrencia:
        for con_panel in (False, True):
            print(
                json.dumps(
                    {
                        "concurrencia": "panel" if con_panel else "base",
                        **concurrencia(datos, con_panel),
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
