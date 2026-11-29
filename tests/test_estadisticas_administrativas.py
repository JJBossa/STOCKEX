from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.db import OperationalError
from django.urls import reverse
from django.utils import timezone

from inventario.historial_ventas import inicio_dia_chileno
from inventario.models import Cliente, Venta

from .datos_estadisticas import jornada, venta_sintetica, vincular

pytestmark = pytest.mark.django_db
HOY = date(2026, 1, 2)
ESTADISTICAS = "/estadisticas/"


@pytest.fixture
def datos(monkeypatch, client):
    monkeypatch.setattr(timezone, "now", lambda: datetime(2026, 1, 2, 22, tzinfo=UTC))
    registros = jornada(consolidada=False)
    client.force_login(registros["admin"])
    return registros


def tupla(importe):
    return importe.total, importe.cantidad, importe.promedio


def consultar(client, **filtros):
    respuesta = client.get(ESTADISTICAS, filtros)
    assert respuesta.status_code == 200
    assert "no-store" in respuesta.headers["Cache-Control"]
    return respuesta.context


def test_consolidado_concilia_con_importes_individuales(client, datos):
    contexto = consultar(client, periodo="mes")
    total = contexto["resultados"]
    assert tupla(total["vigentes"]) == (23_270, 9, 2586)
    assert tupla(total["anuladas"]) == (911, 1, 911)
    assert tupla(total["fiados"]) == (7000, 2, 3500)
    assert tupla(total["cobros_directos"]) == (8520, 5, 1704)
    assert {p.metodo: (p.total, p.cantidad) for p in total["pagos"]} == {
        "efectivo": (2770, 3),
        "tarjeta": (2700, 1),
        "transferencia": (3050, 1),
        "credito": (7000, 2),
        "mixto": (6500, 1),
        "cheque": (1250, 1),
    }
    assert contexto["abonos"] == {
        "importe": 1300,
        "cantidad": 2,
        "requieren_revision": 0,
    }
    assert [fila["nombre"] for fila in contexto["operadores"]] == [
        "Bruno Vera",
        "Ana Rojas",
        "Luis Oyarzún (inactivo)",
        "Elena Soto",
        "Sin usuario asignado",
    ]
    importes = []
    for clave, esperado, abonos in (
        ("ana", (7480, 3, 2493), 200),
        ("bruno", (7550, 3, 2517), 1100),
        ("historico", (6500, 1, 6500), 0),
        ("admin", (990, 1, 990), 0),
        ("sin_usuario", (750, 1, 750), 0),
    ):
        operador = datos[clave].pk if clave in datos else clave
        individual = consultar(client, vendedor=operador, periodo="mes")
        resultado = individual["resultados"]
        assert tupla(resultado["vigentes"]) == esperado
        assert individual["abonos"]["importe"] == abonos
        assert len(individual["operadores"]) == 1
        importes.append(resultado["vigentes"])
    assert sum(i.total for i in importes) == total["vigentes"].total
    assert sum(i.cantidad for i in importes) == total["vigentes"].cantidad
    assert [(fecha, i.total, i.cantidad) for fecha, i in total["serie"][:3]] == [
        ("01/01", 8500, 3),
        ("02/01", 14770, 6),
        ("03/01", 0, 0),
    ]


def test_inicio_deuda_consolidada_y_cajas_conciliadas(client, datos):
    antes = client.get(reverse("inicio")).context
    assert antes["deuda"]["clientes"] == 2
    vincular(datos["admin"], datos["principal"], datos["duplicado"])
    inicio = client.get(reverse("inicio")).context
    assert inicio["deuda"] == {
        "saldo": 5700,
        "vencido": 4100,
        "clientes": 1,
        "pendientes": 2,
        "inconsistentes": 0,
    }
    assert inicio["abonos"]["importe"] == 1300
    assert tupla(inicio["ventas"]["vigentes"]) == (14770, 6, 2462)
    assert tupla(inicio["ventas"]["fiados"]) == (7000, 2, 3500)
    assert len(inicio["ventas"]["recientes"]) == 8
    assert datos["anulada"] in inicio["ventas"]["recientes"]
    cajas = {sesion.propietario_id: sesion for sesion in inicio["cajas"]}
    assert len(cajas) == 3 and datos["compartida"].pk not in {
        c.pk for c in cajas.values()
    }
    ana = cajas[datos["ana"].pk]
    assert (ana.efectivo_esperado, ana.abonos_recibidos, ana.vendido) == (
        11480,
        200,
        6230,
    )
    assert (ana.ingresos, ana.retiros) == (350, 100)
    assert cajas[datos["bruno"].pk].efectivo_esperado == 8100
    assert cajas[datos["admin"].pk].efectivo_esperado == 20990
    assert consultar(client, periodo="mes")["resultados"]["vigentes"].total == 23270
    assert (
        Cliente.objects.get(pk=datos["duplicado"].pk).principal_id
        == datos["principal"].pk
    )
    assert (
        Venta.objects.get(numero_venta="SINT-105").cliente_id == datos["duplicado"].pk
    )


@pytest.mark.parametrize(
    ("periodo", "desde", "hasta", "esperado", "agrupacion"),
    [
        ("hoy", HOY, HOY, 14770, "Por hora"),
        ("ayer", date(2026, 1, 1), date(2026, 1, 1), 8500, "Por hora"),
        ("semana_actual", date(2025, 12, 29), date(2026, 1, 4), 23730, "Por día"),
        ("mes", date(2026, 1, 1), date(2026, 1, 31), 23270, "Por día"),
        ("mes_anterior", date(2025, 12, 1), date(2025, 12, 31), 460, "Por día"),
        ("personalizado", date(2025, 12, 30), date(2026, 1, 1), 8960, "Por día"),
        ("personalizado", date(2025, 10, 1), HOY, 23730, "Por semana (desde el lunes)"),
        ("personalizado", date(2024, 11, 1), HOY, 23730, "Por mes"),
    ],
)
def test_periodos_y_ceros(client, datos, periodo, desde, hasta, esperado, agrupacion):
    filtros = {"periodo": periodo}
    if periodo == "personalizado":
        filtros.update(fecha_desde=desde.isoformat(), fecha_hasta=hasta.isoformat())
    contexto = consultar(client, **filtros)
    resultado = contexto["resultados"]
    assert (contexto["desde"], contexto["hasta"]) == (desde, hasta)
    assert (
        resultado["vigentes"].total
        == sum(i.total for _, i in resultado["serie"])
        == esperado
    )
    assert resultado["agrupacion"] == agrupacion
    assert any(i.total == 0 for _, i in resultado["serie"])


@pytest.mark.parametrize(
    ("dia", "horas"), [(date(2026, 4, 4), 25), (date(2026, 9, 6), 23)]
)
def test_medianoches_y_cambio_de_hora_de_chile(client, admin_user, dia, horas):
    client.force_login(admin_user)
    inicio = inicio_dia_chileno(dia)
    fin = inicio_dia_chileno(dia + timedelta(days=1))
    for i, (fecha, monto) in enumerate(
        (
            (inicio - timedelta(seconds=1), 1000),
            (inicio, 101),
            (fin - timedelta(seconds=1), 102),
            (fin, 2000),
        )
    ):
        venta_sintetica(f"LIM-{i}", fecha, total=monto)
    contexto = consultar(
        client, periodo="personalizado", fecha_desde=dia, fecha_hasta=dia
    )
    resultado = contexto["resultados"]
    serie = resultado["serie"]
    assert len(serie) == horas
    assert len({etiqueta for etiqueta, _ in serie}) == horas
    assert [i.total for _, i in serie if i.cantidad] == [101, 102]
    assert tupla(resultado["vigentes"]) == (203, 2, 102)
    assert serie[0][0] == ("00:00" if horas == 25 else "01:00")
    if horas == 25:
        assert [etiqueta for etiqueta, _ in serie[-2:]] == [
            "23:00 (-0300)",
            "23:00 (-0400)",
        ]


def test_combinaciones_y_enlace_con_regreso_persistente(client, datos):
    ana = datos["ana"]
    seleccion = {
        "periodo": "personalizado",
        "fecha_desde": "2026-01-01",
        "fecha_hasta": "2026-01-02",
        "vendedor": str(ana.pk),
        "metodo_pago": "cheque",
        "estado": "vigente",
    }
    contexto = consultar(client, **seleccion)
    assert tupla(contexto["resultados"]["vigentes"]) == (1250, 1, 1250)
    assert contexto["resultados"]["anuladas"].cantidad == 0
    url = contexto["historial"]
    assert all(parse_qs(urlsplit(url).query)[k] == [v] for k, v in seleccion.items())
    historial = client.get(url)
    assert historial.status_code == 200
    assert historial.context["resumen"].total_vigente == 1250
    assert [v.numero_venta for v in historial.context["ventas"]] == ["SINT-099"]
    regreso = historial.context["regreso_estadisticas"]
    assert parse_qs(urlsplit(regreso).query) == {k: [v] for k, v in seleccion.items()}
    assert client.get(regreso).context["resultados"]["vigentes"].total == 1250
    historial = client.get(
        url.replace("periodo=personalizado", "periodo=todas", 1) + "&page=1"
    )
    assert historial.context["regreso_estadisticas"] == regreso


def test_anuladas_solo_fiados_solo_abonos_y_periodo_vacio(client, datos):
    solo_anuladas = consultar(client, periodo="hoy", estado="anulada")
    resultado = solo_anuladas["resultados"]
    assert not resultado["vigentes"].cantidad and resultado["anuladas"].total == 911
    assert resultado["serie"][10][1].total == 911
    assert solo_anuladas.get("abonos") is None
    detalle = client.get(reverse("detalle_venta", args=[datos["anulada"].pk]))
    assert (
        detalle.context["venta"].fecha.hour != detalle.context["anulacion"].fecha.hour
    )
    assert b"Duplicada" in detalle.content
    solo_fiados = consultar(client, periodo="hoy", metodo_pago="credito")
    assert tupla(solo_fiados["resultados"]["vigentes"]) == (7000, 2, 3500)
    assert solo_fiados["resultados"]["cobros_directos"].total == 0
    assert solo_fiados["abonos"]["importe"] == 0
    solo_abonos = consultar(
        client, periodo="hoy", metodo_pago="efectivo", vendedor=datos["bruno"].pk
    )
    assert tupla(solo_abonos["resultados"]["vigentes"]) == (0, 0, 0)
    assert solo_abonos["abonos"]["importe"] == 1100
    vacio = consultar(
        client,
        periodo="personalizado",
        fecha_desde="2020-02-01",
        fecha_hasta="2020-02-03",
    )
    assert tupla(vacio["resultados"]["vigentes"]) == (0, 0, 0)
    assert len(vacio["operadores"]) == 0


@pytest.mark.parametrize(
    "filtros",
    [
        {"periodo": "anual"},
        {"periodo": "personalizado"},
        {
            "periodo": "personalizado",
            "fecha_desde": "2024-02-30",
            "fecha_hasta": "2024-03-01",
        },
        {
            "periodo": "personalizado",
            "fecha_desde": "2024-03-02",
            "fecha_hasta": "2024-03-01",
        },
        {
            "periodo": "personalizado",
            "fecha_desde": "2010-01-01",
            "fecha_hasta": "2026-01-01",
        },
        {
            "periodo": "personalizado",
            "fecha_desde": "9999-12-30",
            "fecha_hasta": "9999-12-31",
        },
        {"vendedor": "922337203685477580800"},
        {"metodo_pago": "desconocido"},
        {"estado": "eliminada"},
    ],
)
def test_rechaza_filtros_invalidos_sin_presentar_indicadores(
    client, admin_user, filtros
):
    client.force_login(admin_user)
    respuesta = client.get(ESTADISTICAS, filtros)
    assert respuesta.status_code == 400 and respuesta.context["filtros"].errors
    assert respuesta.context.get("resultados") is None


def test_cuentas_inconsistentes_no_se_muestran_como_verificadas(client, datos):
    cuenta = datos["cuenta_a"]
    cuenta.monto_pagado = 1150
    cuenta.save(update_fields=["monto_pagado"])
    inicio = client.get("/")
    assert inicio.context["deuda"]["inconsistentes"] == 1
    assert inicio.context["deuda"]["saldo"] is None
    assert inicio.context["deuda"]["vencido"] is None
    assert inicio.context["abonos"]["importe"] is None
    assert b"pendientes de verificaci" in inicio.content
    assert (
        consultar(client, periodo="hoy", vendedor=datos["bruno"].pk)["abonos"][
            "importe"
        ]
        is None
    )
    assert (
        consultar(client, periodo="hoy", vendedor=datos["ana"].pk)["abonos"]["importe"]
        == 200
    )


def test_permisos_por_dominio_y_aislamiento_del_vendedor(client, datos, normal_user):
    anonimo = client.__class__()
    assert anonimo.get(ESTADISTICAS).url.startswith("/login/?next=")
    client.force_login(normal_user)
    assert client.get(ESTADISTICAS).status_code == 403
    client.force_login(datos["ana"])
    assert client.get(ESTADISTICAS, {"vendedor": datos["bruno"].pk}).status_code == 403
    historial = client.get(reverse("listar_ventas"), {"vendedor": datos["bruno"].pk})
    assert all(v.usuario_id == datos["ana"].pk for v in historial.context["ventas"])
    assert "vendedor" not in historial.context["formulario"].fields
    assert b"SINT-104" not in historial.content
    for ruta in ("dashboard", "reportes_avanzados", "graficos_ventas"):
        assert client.get(reverse(ruta)).status_code == 403
    permiso = Permission.objects.get(codename="consultar_estadisticas")
    datos["ana"].user_permissions.add(permiso)
    assert client.get(ESTADISTICAS).status_code == 403
    grupo = Group.objects.get(name="Administrador")
    grupo.permissions.set([permiso])
    client.force_login(datos["admin"])
    assert client.get(ESTADISTICAS).status_code == 403
    assert b"Estad\xc3\xadsticas" not in client.get("/").content.split(b"</aside>")[0]
    grupo.permissions.add(Permission.objects.get(codename="view_venta"))
    assert consultar(client, periodo="hoy").get("abonos") is None
    inicio = client.get("/").context
    assert inicio["ventas"]["vigentes"].total == 14770
    assert not inicio.get("deuda") and not inicio.get("cajas")
    assert client.get(reverse("caja_supervision")).status_code == 403
    assert client.get(reverse("fiados_panel")).status_code == 403


def test_aliases_heredados_y_cuenta_sin_actividad(client, admin_user):
    client.force_login(admin_user)
    assert client.get(reverse("dashboard")).url == ESTADISTICAS
    assert (
        "periodo=personalizado"
        in client.get(reverse("reportes_avanzados"), {"dias": 7}).url
    )
    contexto = consultar(client)
    assert not contexto["operadores"]
    inicio = client.get("/")
    assert inicio.context["deuda"]["clientes"] == 0
    assert b"No hay cajas abiertas." in inicio.content
    assert b"Hoy no hay ventas vigentes." in inicio.content


def test_fallo_de_consulta_muestra_aviso_en_lugar_de_ceros(
    client, admin_user, monkeypatch
):
    def falla(*_args, **_kwargs):
        raise OperationalError("Sintético")

    client.force_login(admin_user)
    monkeypatch.setattr("inventario.views_administracion.resumir_estadisticas", falla)
    respuesta = client.get(ESTADISTICAS)
    assert respuesta.status_code == 503
    assert b"No se pudieron consultar las" in respuesta.content
    assert respuesta.context.get("resultados") is None


def test_permiso_aditivo_desde_instalacion_y_comando(db):
    administrador = Group.objects.get(name="Administrador")
    permiso = Permission.objects.get(
        content_type__model="venta", codename="consultar_estadisticas"
    )
    assert administrador.permissions.filter(pk=permiso.pk).exists()
    custom = Permission.objects.get(
        content_type__model="venta", codename="change_venta"
    )
    administrador.permissions.add(custom)
    call_command("crear_grupos_permisos", verbosity=0)
    assert administrador.permissions.filter(pk__in=[permiso.pk, custom.pk]).count() == 2
    assert (
        not Group.objects.get(name="Vendedor")
        .permissions.filter(pk=permiso.pk)
        .exists()
    )
