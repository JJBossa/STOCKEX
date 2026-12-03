"""Presentación común de los indicadores y exportaciones privadas."""

from dataclasses import dataclass
from io import BytesIO
from xml.sax.saxutils import escape

from django.conf import settings
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from .inteligencia_comercial import REGLAS, tasa
from .historial_ventas import SANTIAGO
from .templatetags.ventas_tags import clp

NO_DISPONIBLE = "No disponible"


@dataclass(frozen=True)
class Tabla:
    titulo: str
    columnas: tuple
    filas: tuple
    formatos: tuple
    nota: str = ""
    barras: tuple[int, ...] = ()

    @property
    def escala(self):
        return max(
            (abs(fila[columna] or 0) for fila in self.filas for columna in self.barras),
            default=0,
        )

    def formato_fila(self, fila):
        if self.columnas == ("Indicador", "Valor", "Unidad"):
            return ("", {"CLP": "clp", "%": "%"}.get(fila[-1], "n"), "")
        return self.formatos

    @property
    def filas_html(self):
        return [
            [
                (
                    formatear(valor, formato),
                    abs(valor) if i in self.barras and valor is not None else None,
                )
                for i, (valor, formato) in enumerate(zip(fila, self.formato_fila(fila)))
            ]
            for fila in self.filas
        ]


def formatear(valor, formato=""):
    if valor is None:
        return NO_DISPONIBLE
    if formato == "clp":
        return clp(valor)
    if formato == "%":
        return f"{valor:.1f} %".replace(".", ",")
    if formato == "n":
        return f"{valor:,}".replace(",", ".")
    return str(valor)


def tabla(titulo, columnas, filas, formatos, *, nota="", barra=None):
    barras = () if barra is None else (barra,) if isinstance(barra, int) else barra
    return Tabla(titulo, tuple(columnas), tuple(filas), tuple(formatos), nota, barras)


def tabla_indicadores(titulo, filas, *, nota=""):
    return tabla(
        titulo, ("Indicador", "Valor", "Unidad"), filas, ("", "n", ""), nota=nota
    )


def fecha_hora(instante):
    return instante.astimezone(SANTIAGO).strftime("%d/%m/%Y %H:%M:%S %Z")


def etiqueta_rango(rango):
    inicio = rango.desde.strftime("%d/%m/%Y")
    fin = rango.hasta.strftime("%d/%m/%Y")
    fechas = inicio if inicio == fin else f"{inicio} al {fin}"
    if rango.corte == rango.inicio:
        return f"{fechas} · período aún sin transcurrir"
    if rango.parcial:
        return f"{fechas} · parcial hasta {fecha_hora(rango.corte)}"
    return f"{fechas} · completo"


def tablas_rentabilidad(ctx, filtrada):
    p = ctx["productos"]
    vigente = ctx["resultados"]["vigentes"]
    importe, costo = p["importe_analizable"], p["costo"]
    utilidad = importe - costo if costo is not None else None
    cobertura = tasa(importe, vigente.total) if vigente.total > 0 else None
    if utilidad is None:
        etiqueta_utilidad = "Utilidad bruta estimada"
        nota = (
            "No hay ventas con detalle, costos e importes completamente conciliables."
        )
    elif p["cantidad_analizable"] != vigente.cantidad:
        etiqueta_utilidad = "Utilidad bruta parcial estimada"
        nota = "El margen se calcula sobre el segmento analizable."
    else:
        etiqueta_utilidad = "Utilidad bruta estimada"
        nota = "El margen se calcula sobre los ingresos analizables."
    nota += " La base tributaria común de los precios y costos registrados no está verificada."
    rentabilidad = tabla_indicadores(
        "Rentabilidad y cobertura",
        [
            ("Importe analizable", importe, "CLP"),
            ("Importe no analizable", p["importe_no_analizable"], "CLP"),
            ("Costo histórico del segmento analizable", costo, "CLP"),
            (etiqueta_utilidad, utilidad, "CLP"),
            (
                "Margen comercial del segmento analizable",
                tasa(utilidad, importe) if utilidad is not None else None,
                "%",
            ),
            ("Cobertura de importes", cobertura, "%"),
            ("Ventas con costos completos", p["completas"], "ventas"),
            (
                "Ventas con costos desconocidos o incompletos",
                vigente.cantidad - p["completas"],
                "ventas",
            ),
            ("Ventas completamente analizables", p["cantidad_analizable"], "ventas"),
        ],
        nota=nota,
    )
    categories = list(p["categorias"])
    omitido = p["atribuido_categoria"] - sum(v for _, v in categories)
    if p["categorias_omitidas"]:
        categories.append(("Otras categorías históricas", omitido))
    if filtrada:
        categories.append(
            (
                "Importe atribuible en otras categorías",
                p["atribuido_total"] - p["atribuido_categoria"],
            )
        )
    categories.append(
        ("Ventas no atribuibles a productos", vigente.total - p["atribuido_total"])
    )
    productos = [
        tabla(
            "Ventas por categoría histórica",
            ("Categoría", "Importe CLP"),
            categories,
            ("", "clp"),
            barra=1,
        ),
        tabla(
            "Productos más vendidos",
            ("Producto", "Unidades"),
            ((nombre, unidades) for _, nombre, unidades, *_ in p["unidades"]),
            ("", "n"),
            barra=1,
        ),
        tabla(
            "Productos con mayores ingresos atribuibles",
            ("Producto", "Ingresos CLP"),
            ((nombre, ingresos) for _, nombre, _, ingresos, *_ in p["ingresos"]),
            ("", "clp"),
            barra=1,
        ),
        tabla(
            "Productos con mayor utilidad histórica conocida",
            (
                "Producto",
                "Ingreso analizable CLP",
                "Costo CLP",
                "Utilidad CLP",
                "Margen",
                "Cobertura",
            ),
            (
                (
                    nombre,
                    con_costo,
                    costo,
                    con_costo - costo,
                    tasa(con_costo - costo, con_costo),
                    tasa(con_costo, ingresos),
                )
                for _, nombre, _, ingresos, con_costo, costo in p["utilidad"]
            ),
            ("", "clp", "clp", "clp", "%", "%"),
            barra=3,
            nota="Los importes y el margen corresponden a las líneas atribuibles con costo conocido.",
        ),
    ]
    if p["sin_producto"]:
        _, nombre, unidades, ingresos, *_ = p["sin_producto"]
        productos.append(
            tabla(
                nombre,
                ("Unidades", "Importe atribuible CLP"),
                [(unidades, ingresos)],
                ("n", "clp"),
            )
        )
    if "sin_detalle" in p:
        productos.append(
            tabla(
                "Productos activos sin líneas de venta registradas",
                ("Producto",),
                ((nombre,) for _, nombre in p["sin_detalle"]),
                ("",),
                nota=f"{p['cantidad_sin_detalle']} productos en total. "
                "El filtro usa su categoría actual. Las ventas rápidas carecen de líneas.",
            )
        )
    return rentabilidad, productos


def desglose(titulo, filas, *, nota="", barra=1):
    return tabla(
        titulo,
        ("Grupo", "Importe CLP", "Ventas"),
        ((k, v.total, v.cantidad) for k, v in filas),
        ("", "clp", "n"),
        nota=nota,
        barra=barra,
    )


def cubre_periodo(ctx):
    resultados = ctx["resultados"]
    vigente = resultados["vigentes"]
    if ctx["estado"] == "anulada":
        filas = [
            ("Monto de ventas anuladas", resultados["anuladas"].total, "CLP"),
            ("Cantidad de ventas anuladas", resultados["anuladas"].cantidad, "ventas"),
        ]
    else:
        filas = [
            ("Ventas vigentes", vigente.total, "CLP"),
            ("Cantidad de ventas", vigente.cantidad, "ventas"),
            ("Ticket promedio", vigente.promedio if vigente.cantidad else None, "CLP"),
            ("Ventas fiadas", resultados["fiados"].total, "CLP"),
            ("Cobros directos", resultados["cobros_directos"].total, "CLP"),
            (
                "Ventas con medios históricos sin cobro atribuible",
                vigente.total
                - resultados["fiados"].total
                - resultados["cobros_directos"].total,
                "CLP",
            ),
        ]
        if "abonos" in ctx:
            abonos = ctx["abonos"]
            filas.extend(
                (
                    ("Abonos recibidos", abonos["importe"], "CLP"),
                    ("Cantidad de abonos", abonos["cantidad"], "abonos"),
                    (
                        "Abonos que requieren revisión",
                        abonos["requieren_revision"],
                        "abonos",
                    ),
                    ("Cobros comerciales", ctx["cobros_comerciales"], "CLP"),
                )
            )
    return tabla_indicadores("Rendimiento comercial", filas)


def controles(ctx):
    bloques = []
    if "eventos" in ctx:
        eventos, origen = ctx["eventos"], ctx["resultados"]["anuladas"]
        bloques.append(
            tabla_indicadores(
                "Anulaciones",
                (
                    (
                        "Ventas originadas en el período y hoy anuladas",
                        origen.cantidad,
                        "ventas",
                    ),
                    ("Importe original de esas ventas", origen.total, "CLP"),
                    (
                        "Ventas de ese grupo sin fecha de anulación",
                        eventos["sin_fecha"],
                        "ventas",
                    ),
                    (
                        "Eventos registrados en el período",
                        eventos["cantidad"],
                        "anulaciones",
                    ),
                    (
                        "Importe original de las ventas anuladas en esos eventos",
                        eventos["total"],
                        "CLP",
                    ),
                ),
            )
        )
    if "deuda" in ctx:
        d = ctx["deuda"]
        bloques.append(
            tabla_indicadores(
                "Cuentas por cobrar · saldo actual",
                (
                    ("Saldo pendiente actual", d["saldo"], "CLP"),
                    (
                        "Clientes con deuda",
                        d["clientes"] if not d["inconsistentes"] else None,
                        "clientes",
                    ),
                    ("Deuda vencida actual", d["vencido"], "CLP"),
                    (
                        "Cuentas que requieren conciliación",
                        d["inconsistentes"],
                        "cuentas",
                    ),
                ),
                nota="El saldo actual abarca todas las cuentas con independencia del período y los filtros.",
            )
        )
    if "cierres" in ctx:
        c = ctx["cierres"]
        bloques.extend(
            (
                tabla_indicadores(
                    "Diferencias de caja",
                    (
                        ("Cierres de caja", c["cierres"], "cierres"),
                        ("Total de faltantes", c["falta"], "CLP"),
                        ("Total de sobrantes", c["sobra"], "CLP"),
                        ("Diferencia neta de cierres verificables", c["neta"], "CLP"),
                    ),
                    nota="Importes de las instantáneas al cierre. El operador filtra por propietario de caja.",
                ),
                tabla(
                    "Distribución de cierres",
                    ("Resultado", "Cierres"),
                    (
                        ("Cuadrados", c["cuadrados"]),
                        ("Con faltantes", c["faltantes"]),
                        ("Con sobrantes", c["sobrantes"]),
                        ("Sin diferencia verificable", c["sin_dato"]),
                    ),
                    ("", "n"),
                    barra=1,
                ),
                tabla(
                    "Cierres recientes",
                    ("Fecha", "Propietario", "Realizó el cierre", "Diferencia CLP"),
                    (
                        (
                            fecha_hora(fecha),
                            propietario or "Caja histórica compartida",
                            cierre,
                            diferencia,
                        )
                        for fecha, propietario, cierre, diferencia in c["recientes"]
                    ),
                    ("", "", "", "clp"),
                ),
            )
        )
    return bloques


def hallazgos(ctx):
    a, b = ctx["resultados"], ctx.get("resultados_previos")
    vigente = a["vigentes"]
    mensajes = []
    if ctx.get("devoluciones"):
        dev = ctx["devoluciones"]
        mensajes.append(
            f"{dev['cantidad']} devoluciones históricas procesadas por {clp(dev['total'])}. "
            "Las ventas y cobros son importes registrados sin ajuste por estos reembolsos."
        )
    revisar_cuentas = ctx.get("deuda", {}).get("inconsistentes")
    revisar_abonos = ctx.get("abonos", {}).get("requieren_revision")
    if revisar_cuentas or revisar_abonos:
        evidencia = []
        if revisar_cuentas:
            evidencia.append(f"{revisar_cuentas} cuentas")
        if revisar_abonos:
            evidencia.append(f"{revisar_abonos} abonos")
        mensajes.append("Requieren conciliación " + " y ".join(evidencia) + ".")
    if b and ctx["estado"] != "anulada":
        actual = ctx.get("comparable", a)["vigentes"]
        previo = b["vigentes"]
        cambio_ticket = tasa(actual.promedio - previo.promedio, abs(previo.promedio))
        if min(actual.cantidad, previo.cantidad) >= 5:
            for nombre, valor in (
                ("Las ventas vigentes", ctx["variacion"]),
                ("El ticket promedio", cambio_ticket),
            ):
                if valor is not None and abs(valor) >= 15:
                    verbo = "aumentó" if nombre.startswith("El ") else "aumentaron"
                    if valor < 0:
                        verbo = (
                            "disminuyó" if nombre.startswith("El ") else "disminuyeron"
                        )
                    mensajes.append(
                        f"{nombre} {verbo} un {formatear(abs(valor), '%')} respecto del período comparable."
                    )
    if p := ctx.get("productos"):
        if vigente.total > 0 and p["importe_analizable"] * 5 < vigente.total * 4:
            mensajes.append(
                f"La rentabilidad cubre el {formatear(tasa(p['importe_analizable'], vigente.total), '%')} "
                f"de las ventas vigentes. Quedan {clp(p['importe_no_analizable'])} fuera del cálculo."
            )
    if actividad := ctx.get("actividad"):
        hora, importe = max(actividad["horas"], key=lambda x: x[1].cantidad)
        if vigente.cantidad >= 10 and importe.cantidad >= 3:
            mensajes.append(
                f"La franja de las {hora} registró {importe.cantidad} de {vigente.cantidad} ventas vigentes."
            )
    if ctx.get("deuda", {}).get("vencido"):
        mensajes.append(
            f"El saldo vencido actual asciende a {clp(ctx['deuda']['vencido'])}."
        )
    if ctx.get("cierres", {}).get("faltantes"):
        c = ctx["cierres"]
        mensajes.append(
            f"{c['faltantes']} cierres registraron faltantes por {clp(c['falta'])}."
        )
    return mensajes[:5]


def presentar_informe(ctx, datos):
    r = ctx["resultados"]
    analisis = "anuladas" if ctx["estado"] == "anulada" else "vigentes"
    serie = desglose(
        "Evolución de ventas " + analisis, r["serie_visible"], nota=r["agrupacion"]
    )
    tablas = [cubre_periodo(ctx), serie]
    grupos = []
    if ctx.get("resultados_previos"):
        b = ctx["resultados_previos"]
        a, previo = ctx.get("comparable", r)[analisis], b[analisis]
        ctx["tabla_comparacion"] = tabla(
            "Comparación con el período anterior",
            ("Período", "Importe CLP", "Ventas", "Ticket CLP"),
            (
                (
                    etiqueta_rango(ctx.get("rango_comparable", ctx["rango"])),
                    a.total,
                    a.cantidad,
                    a.promedio if a.cantidad else None,
                ),
                (
                    etiqueta_rango(ctx["periodo_previo"]),
                    previo.total,
                    previo.cantidad,
                    previo.promedio if previo.cantidad else None,
                ),
            ),
            ("", "clp", "n", "clp"),
            nota=(
                f"Variación del importe {formatear(ctx['variacion'], '%')}."
                if ctx["variacion"] is not None
                else "Sin base de comparación."
            )
            + ctx.get("nota_comparacion", ""),
        )
        ctx["tabla_previa"] = desglose(
            "Evolución del período anterior", b["serie_visible"], nota=b["agrupacion"]
        )
        tablas += [ctx["tabla_comparacion"], ctx["tabla_previa"]]
        if ctx.get("rango_comparable") != ctx["rango"]:
            ctx["tabla_tramo"] = desglose(
                "Evolución del tramo actual comparable",
                ctx["comparable"]["serie_visible"],
                nota=ctx["comparable"]["agrupacion"],
            )
            tablas.append(ctx["tabla_tramo"])
    if "actividad" in ctx:
        rentabilidad, productos = tablas_rentabilidad(ctx, datos["categoria"])
        grupos.extend(
            (
                ("rentabilidad", "Rentabilidad", [rentabilidad]),
                ("productos", "Productos y categorías", productos),
            )
        )
    desglose_operativo = [
        desglose("Ventas por medio de pago", [(p.etiqueta, p) for p in r["pagos"]])
    ]
    if "actividad" in ctx:
        a = ctx["actividad"]
        desglose_operativo.extend(
            (
                desglose("Ventas por modalidad", a["modalidad"]),
                desglose("Actividad por día de la semana", a["dias"], barra=2),
                desglose(
                    "Actividad por hora local",
                    a["horas"],
                    barra=2,
                    nota="Las horas civiles repetidas se reúnen en la misma franja.",
                ),
            )
        )
    desglose_operativo.append(
        tabla(
            "Resultados por operador",
            (
                "Operador",
                "Ventas vigentes CLP",
                "Ventas",
                "Ticket CLP",
                "Anuladas CLP",
                "Anulaciones",
            ),
            (
                (
                    f["nombre"],
                    f["vigentes"].total,
                    f["vigentes"].cantidad,
                    f["vigentes"].promedio if f["vigentes"].cantidad else None,
                    f["anuladas"].total,
                    f["anuladas"].cantidad,
                )
                for f in ctx["operadores"]
            ),
            ("", "clp", "n", "clp", "clp", "n"),
            barra=4 if analisis == "anuladas" else 1,
        )
    )
    grupos.append(
        ("actividad", "Medios de pago, actividad y operadores", desglose_operativo)
    )
    finanzas = controles(ctx)
    if "abonos" in ctx:
        finanzas.extend(
            (
                tabla(
                    "Abonos por medio de pago",
                    ("Medio", "Importe CLP", "Abonos"),
                    ctx["abonos_metodos"],
                    ("", "clp", "n"),
                    barra=1,
                ),
                tabla(
                    "Evolución de ventas fiadas y abonos",
                    ("Intervalo", "Ventas fiadas CLP", "Abonos CLP", "Abonos"),
                    evolucion_fiados(ctx),
                    ("", "clp", "clp", "n"),
                    barra=(1, 2),
                    nota="Los abonos se registran por fecha de pago. La vista diaria los muestra en un solo total.",
                ),
            )
        )
    if finanzas:
        grupos.append(("control", "Control operativo y conciliación", finanzas))
    if ctx["estado"] != "anulada":
        grupos.append(("cobros", "Cobros y ventas fiadas", [tablas[0]]))
    ctx["grupos_informe"] = grupos
    ctx["hallazgos"] = hallazgos(ctx)
    ctx["reglas"] = tuple(
        regla for i, regla in enumerate(REGLAS) if i != 3 or "abonos" in ctx
    )
    ctx["filtros_informe"] = [
        (campo.label, str(dict(campo.field.choices).get(datos[campo.name], "")))
        for campo in ctx["filtros"].visible_fields()
        if hasattr(campo.field, "choices") and datos[campo.name]
    ]
    ctx["periodo_texto"] = etiqueta_rango(ctx["rango"])
    ctx["tablas_informe"] = [
        *tablas,
        *(t for clave, _, grupo in grupos if clave != "cobros" for t in grupo),
    ]


def evolucion_fiados(ctx):
    series = ctx["resultados"]["serie_fiados"]
    abonos = ctx["abonos_serie"]
    if not series:
        return []
    if ctx["resultados"]["agrupacion"] == "Por hora":
        return [
            (nombre, sum(fila.total for _, fila in series), importe, cantidad)
            for nombre, importe, cantidad in abonos
        ]
    return [
        (nombre, fiadas.total, importe, cantidad)
        for (nombre, fiadas), (_, importe, cantidad) in zip(series, abonos)
    ]


def metadatos(ctx):
    return [
        ("STOCKEX · Inteligencia comercial", settings.CORREO_CIERRE.comercio),
        ("Período", ctx["periodo_texto"]),
        ("Generado (hora de Chile)", fecha_hora(ctx["generado"])),
        *ctx["filtros_informe"],
    ]


def exportar_excel(ctx, destino):
    libro = Workbook()
    resumen = libro.active
    resumen.title = "Informe"
    escribir_texto(resumen, metadatos(ctx))
    escribir_texto(
        resumen,
        [
            (),
            ("Hallazgos comerciales",),
            *((h,) for h in ctx["hallazgos"]),
            (),
            ("Criterios y limitaciones",),
            *((h,) for h in ctx["reglas"]),
        ],
    )
    resumen.column_dimensions["A"].width = 90
    resumen.column_dimensions["B"].width = 60
    for fila in resumen.iter_rows():
        for celda in fila:
            celda.alignment = Alignment(wrap_text=True, vertical="top")
    for i, tab in enumerate(ctx["tablas_informe"], 1):
        hoja = libro.create_sheet(f"{i:02d} {tab.titulo}"[:31])
        escribir_texto(hoja, [(tab.titulo,), (tab.nota,), tab.columnas, *tab.filas])
        hoja.freeze_panes = "B4"
        hoja.auto_filter.ref = (
            f"A3:{get_column_letter(len(tab.columnas))}{hoja.max_row}"
        )
        hoja.column_dimensions["A"].width = 57
        for j in range(2, len(tab.columnas) + 1):
            hoja.column_dimensions[get_column_letter(j)].width = 22
        for celda in hoja[3]:
            celda.font = Font(color="FFFFFF", bold=True)
            celda.fill = PatternFill("solid", fgColor="245169")
        for j, fila in enumerate(tab.filas, 4):
            for k, (valor, formato) in enumerate(zip(fila, tab.formato_fila(fila)), 1):
                if valor is None:
                    continue
                if formato in {"n", "clp", "%"}:
                    hoja.cell(j, k).number_format = (
                        '0.0" %"' if formato == "%" else "#,##0"
                    )
    libro.save(destino)


def escribir_texto(hoja, filas):
    for fila in filas:
        hoja.append(
            [
                (
                    ILLEGAL_CHARACTERS_RE.sub("", valor)
                    if isinstance(valor, str)
                    else valor
                )
                for valor in fila
            ]
        )
        for celda in hoja[hoja.max_row]:
            if isinstance(celda.value, str):
                celda.data_type = "s"


def exportar_pdf(ctx, destino):
    doc = SimpleDocTemplate(
        destino,
        pagesize=A4,
        topMargin=49,
        bottomMargin=44,
        title="STOCKEX · Inteligencia comercial",
    )
    estilos = getSampleStyleSheet()
    compacto = ParagraphStyle(
        "Dato comercial", parent=estilos["BodyText"], fontSize=8, leading=11
    )
    elementos = [Paragraph("Inteligencia comercial", estilos["Heading1"])]
    for nombre, valor in metadatos(ctx):
        elementos.append(
            Paragraph(f"<b>{escape(nombre)}</b> · {escape(valor)}", estilos["BodyText"])
        )
    for titulo, textos in (
        ("Hallazgos comerciales", ctx["hallazgos"]),
        ("Criterios y limitaciones", ctx["reglas"]),
    ):
        elementos.append(Paragraph(titulo, estilos["Heading2"]))
        elementos.extend(Paragraph(escape(t), estilos["BodyText"]) for t in textos)
    for tab in ctx["tablas_informe"]:
        elementos.append(Paragraph(escape(tab.titulo), estilos["Heading2"]))
        if tab.nota:
            elementos.append(Paragraph(escape(tab.nota), estilos["BodyText"]))
        if not tab.filas:
            elementos.append(Paragraph("Sin datos para estos filtros.", compacto))
            continue
        filas = [tab.columnas]
        for fila in tab.filas:
            filas.append(
                tuple(formatear(v, f) for v, f in zip(fila, tab.formato_fila(fila)))
            )
        anchos = (
            [doc.width]
            if len(tab.columnas) == 1
            else [
                doc.width * 0.34,
                *(
                    [doc.width * 0.66 / (len(tab.columnas) - 1)]
                    * (len(tab.columnas) - 1)
                ),
            ]
        )
        reporte = LongTable(
            [[Paragraph(escape(v), compacto) for v in fila] for fila in filas],
            colWidths=anchos,
            repeatRows=1,
        )
        reporte.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbe9ef")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#f4f7f8")],
                    ),
                ]
            )
        )
        elementos.extend((reporte, Spacer(1, 8)))

    def pagina(canvas, documento):
        canvas.setFont("Helvetica", 9)
        canvas.drawString(documento.leftMargin, A4[1] - 29, "STOCKEX")
        canvas.drawRightString(
            A4[0] - documento.rightMargin, 25, f"Página {documento.page}"
        )

    doc.build(elementos, onFirstPage=pagina, onLaterPages=pagina)


def exportar_informe(ctx, formato):
    destino = BytesIO()
    if formato == "xlsx":
        exportar_excel(ctx, destino)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        exportar_pdf(ctx, destino)
        mime = "application/pdf"
    respuesta = HttpResponse(destino.getvalue(), content_type=mime)
    respuesta["Content-Disposition"] = (
        f'attachment; filename="stockex-inteligencia-comercial.{formato}"'
    )
    return respuesta
