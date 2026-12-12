from statistics import median
from time import perf_counter

import pytest
from django.contrib.auth.models import Permission
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inventario.codigos_barras import equivalencias
from inventario.forms import ProductoForm
from inventario.importacion_productos import importar, planificar
from inventario.models import Producto, Venta

from .test_importacion_productos_excel import archivo_excel, leer


@pytest.mark.django_db(transaction=True)
def test_migracion_deja_codigo_nulo_y_sku_intacto():
    anterior = [("inventario", "0037_evidencia_historica_item_venta")]
    ejecutor = MigrationExecutor(connection)
    destino = ejecutor.loader.graph.leaf_nodes()
    try:
        ejecutor.migrate(anterior)
        modelo = ejecutor.loader.project_state(anterior).apps.get_model(
            "inventario", "Producto"
        )
        modelo.objects.bulk_create(
            [
                modelo(nombre="Prueba sin SKU", sku=None, precio=1),
                modelo(nombre="Prueba SKU mixto", sku="a-0001", precio=2, stock=4),
                modelo(nombre="Prueba SKU numérico", sku="7801610001523", precio=3),
            ]
        )
        antes = list(modelo.objects.order_by("pk").values())
        MigrationExecutor(connection).migrate(destino)
        assert list(Producto.objects.order_by("pk").values()) == [
            {**fila, "codigo_barras": None} for fila in antes
        ]
    finally:
        MigrationExecutor(connection).migrate(destino)


def campos_producto(**extras):
    return {
        "nombre": "Producto de control",
        "sku": "SKU-0001",
        "precio": 1,
        "stock": 0,
        "stock_minimo": 0,
        "activo": True,
        **extras,
    }


@pytest.mark.django_db
def test_formulario_separa_campos_normaliza_y_rechaza_duplicados():
    sin_codigo = ProductoForm(campos_producto())
    assert sin_codigo.is_valid(), sin_codigo.errors
    producto = sin_codigo.save()
    assert producto.codigo_barras is None
    otro = Producto.objects.create(nombre="Otro control", precio=1)
    assert otro.codigo_barras is None
    edicion = ProductoForm(campos_producto(codigo_barras=" 000abc "), instance=producto)
    assert edicion.is_valid(), edicion.errors
    producto = edicion.save()
    assert (producto.sku, producto.codigo_barras) == ("SKU-0001", "000ABC")
    omitido = ProductoForm(campos_producto(), instance=producto)
    assert omitido.is_valid(), omitido.errors
    assert omitido.save().codigo_barras == "000ABC"
    for candidato in ["000abc", "0042100005264", "042100005264"]:
        otro.codigo_barras = "04252614"
        otro.activo = False
        otro.save(update_fields=["codigo_barras", "activo"])
        repetido = ProductoForm(campos_producto(sku="SKU-2", codigo_barras=candidato))
        assert not repetido.is_valid()
        assert "pertenece a otro producto" in str(repetido.errors["codigo_barras"])
    borrado = ProductoForm(campos_producto(codigo_barras=""), instance=producto)
    assert borrado.is_valid(), borrado.errors
    assert borrado.save().codigo_barras is None


@pytest.mark.django_db
def test_bd_rechaza_valor_vacio_y_duplicado_literal():
    Producto.objects.create(nombre="Uno", precio=1, codigo_barras="000AB")
    with pytest.raises(IntegrityError), transaction.atomic():
        Producto.objects.create(nombre="Dos", precio=1, codigo_barras=" 000ab ")
    with pytest.raises(IntegrityError), transaction.atomic():
        Producto.objects.bulk_create(
            [Producto(nombre="Dos", precio=1, codigo_barras="")]
        )


@pytest.mark.django_db
def test_formulario_desactualizado_conserva_el_codigo_vigente():
    producto = Producto.objects.create(
        nombre="Producto de control",
        sku="SKU-0001",
        precio=1,
        codigo_barras="STK-NUEVO",
    )
    sin_reemplazo = ProductoForm(
        campos_producto(
            codigo_barras_original="STK-ANTERIOR", codigo_barras="STK-ANTERIOR"
        ),
        instance=producto,
    )
    assert sin_reemplazo.is_valid(), sin_reemplazo.errors
    assert sin_reemplazo.save().codigo_barras == "STK-NUEVO"
    reemplazo = ProductoForm(
        campos_producto(
            codigo_barras_original="STK-ANTERIOR", codigo_barras="STK-OTRO"
        ),
        instance=producto,
    )
    assert not reemplazo.is_valid()
    assert "cambió mientras editabas" in str(reemplazo.errors["codigo_barras"])


@pytest.mark.django_db
def test_reimportar_excel_conserva_codigo_y_sku():
    excel = leer(archivo_excel([("000053", "Producto Excel", None, 1)]))
    importar(excel, version=planificar(excel).version)
    producto = Producto.objects.get(sku="000053")
    assert producto.codigo_barras is None
    producto.codigo_barras = "7804330005925"
    producto.save(update_fields=["codigo_barras"])
    segundo = leer(archivo_excel([("000053", "Producto Excel actualizado", None, 2)]))
    importar(segundo, version=planificar(segundo).version)
    producto.refresh_from_db()
    assert (producto.sku, producto.codigo_barras, producto.precio) == (
        "000053",
        "7804330005925",
        2,
    )
    assert Producto.objects.count() == 1


@pytest.mark.django_db
def test_resolver_consulta_vigente_y_gestion_privada(client, normal_user, admin_user):
    producto = Producto.objects.create(
        nombre="Prueba Coca-Cola",
        sku="SKU-COCA",
        precio=1,
        codigo_barras="7801610001523",
    )
    otro = Producto.objects.create(
        nombre="Prueba Pisco",
        sku="7801610001523",
        precio=1,
        codigo_barras="7802175455912",
    )
    Producto.objects.create(
        nombre="Prueba Santa Rita",
        sku="SKU-VINO",
        precio=1,
        activo=False,
        codigo_barras="7804330005925",
        precio_compra=1,
    )
    resolver = reverse("resolver_codigo_producto")
    consulta = {"codigo": "7801610001523"}
    assert client.get(resolver, consulta).status_code == 302
    client.force_login(normal_user)
    assert client.get(resolver, consulta).status_code == 403
    normal_user.user_permissions.add(Permission.objects.get(codename="view_producto"))
    exacto = client.get(resolver, consulta)
    assert exacto.json()["producto"]["id"] == producto.pk
    assert "no-store" in exacto["Cache-Control"]
    assert "private" in exacto["Cache-Control"]
    assert (
        client.get(resolver, {"codigo": "780161000152"}).json()["estado"] == "ausente"
    )
    assert (
        client.get(resolver, {"codigo": "7804330005925"}).json()["estado"] == "ausente"
    )
    producto.codigo_barras = None
    producto.save(update_fields=["codigo_barras"])
    assert client.get(resolver, consulta).json()["estado"] == "ausente"
    otro.codigo_barras = consulta["codigo"]
    otro.save(update_fields=["codigo_barras"])
    assert client.get(resolver, consulta).json()["producto"]["id"] == otro.pk
    assert client.get(resolver, {"codigo": "7801610001524"}).status_code == 400
    catalogo = reverse("catalogo_productos")
    assert len(client.get(catalogo, {"gestion": "codigos"}).json()["productos"]) == 2
    comprobar = reverse("comprobar_codigo_nuevo")
    assert client.get(comprobar, consulta).status_code == 403
    client.force_login(admin_user)
    filas = client.get(catalogo, {"gestion": "codigos"}).json()["productos"]
    assert len(filas) == 3
    assert sum(fila["activo"] for fila in filas) == 2
    assert sum(fila["codigo_barras"] is None for fila in filas) == 1
    assert all("precio_compra" not in fila for fila in filas)
    for entrada, formato, guardado in (
        ("96385074", "EAN8", "96385074"),
        ("036000291452", "UPCA", "0036000291452"),
        ("04252614", "UPCE", "0042100005264"),
        ("7801610001524", "Code128", "7801610001524"),
        ("000STK39", "Code39", "000STK39"),
    ):
        control = Producto.objects.create(
            nombre=f"Control {formato}", precio=1, codigo_barras=guardado
        )
        respuesta = client.get(resolver, {"codigo": entrada, "formato": formato})
        assert respuesta.json()["producto"]["id"] == control.pk


@pytest.mark.django_db
def test_preverificacion_no_registra_venta(client, admin_user):
    producto = Producto.objects.create(
        nombre="Producto fotografiado de prueba",
        precio=1,
        codigo_barras="7801610001523",
    )
    url = reverse("verificar_codigos_pos")
    datos = [{"producto_id": producto.pk, "codigo_barras": producto.codigo_barras}]
    client.force_login(admin_user)
    assert client.post(url, datos, content_type="application/json").json() == {
        "vigentes": True
    }
    producto.codigo_barras = None
    producto.save(update_fields=["codigo_barras"])
    respuesta = client.post(url, datos, content_type="application/json")
    assert respuesta.status_code == 409
    assert respuesta.json()["producto_ids"] == [producto.pk]
    assert not Venta.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("cantidad", [531, 5000])
def test_resolucion_indice_y_medicion(client, admin_user, cantidad):
    Producto.objects.bulk_create(
        [
            Producto(
                nombre=f"Prueba {i}", sku=f"SKU-{i}", codigo_barras=f"STK-{i}", precio=1
            )
            for i in range(cantidad)
        ]
    )
    upc = Producto.objects.create(
        nombre="Prueba UPC", codigo_barras="04252614", precio=1
    )
    formas = {"04252614", "042100005264", "0042100005264"}
    for forma in formas:
        assert formas <= equivalencias(forma)
    client.force_login(admin_user)
    tiempos = []
    for codigo in [*sorted(formas), "0042100005264", "042100005264"]:
        inicio = perf_counter()
        with CaptureQueriesContext(connection) as consultas:
            respuesta = client.get(
                reverse("resolver_codigo_producto"), {"codigo": codigo}
            )
        tiempos.append((perf_counter() - inicio) * 1000)
        sql = [q["sql"] for q in consultas if 'FROM "inventario_producto"' in q["sql"]]
        assert len(sql) == 1 and '"inventario_producto"."codigo_barras" IN' in sql[0]
        assert respuesta.json()["producto"]["id"] == upc.pk
    print(
        f"{connection.vendor} · {cantidad + 1} productos · 1 SQL · p50 {median(tiempos):.2f} ms"
    )
