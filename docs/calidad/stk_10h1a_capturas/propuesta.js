"use strict";

const parametros = new URLSearchParams(location.search);
const rol = parametros.get("rol") === "admin" ? "admin" : "vendedor";
const admin = rol === "admin";
const cajaCerrada = parametros.get("caja") === "cerrada";
const correoHabilitado = parametros.get("correo") === "habilitado";
const vista = parametros.get("vista") || "inicio";
const guardada = parametros.get("guardada") === "1";
const $ = selector => document.querySelector(selector);
const formato = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const monto = valor => formato.format(valor);
const icono = nombre => `<i class="bi bi-${nombre}" aria-hidden="true"></i>`;
const url = (destino, opciones = {}) => "?" + new URLSearchParams({vista: destino, rol, ...opciones});
const vinculo = (texto, destino, clase = "boton", opciones) =>
    `<a class="${clase}" href="${url(destino, opciones)}">${texto}</a>`;
const boton = (texto, clase = "", atributos = "") =>
    `<button type="button" class="boton ${clase}" ${atributos}>${texto}</button>`;
const abrir = (texto, dialogo, clase = "") => boton(texto, clase, `data-abrir="${dialogo}"`);
const estado = (texto, clase, simbolo) =>
    `<span class="estado ${clase}">${simbolo ? icono(simbolo) : ""}${texto}</span>`;
const plegable = (titulo, cuerpo) => `<details class="plegable"><summary>${titulo}</summary><div>${cuerpo}</div></details>`;
const cabecera = (titulo, descripcion, acciones) =>
    `<header class="encabezado"><div><h1>${titulo}</h1>${descripcion ? `<p>${descripcion}</p>` : ""}</div>
    ${acciones ? `<div class="acciones">${acciones}</div>` : ""}</header>`;
const regreso = (texto, destino) => vinculo("‹ " + texto, destino, "ubicacion");
const campo = (etiqueta, contenido, clase = "") => `<label class="campo ${clase}">${etiqueta}${contenido}</label>`;
const opciones = (etiqueta, valores) => campo(etiqueta, `<select>${valores.map(valor => `<option>${valor}</option>`).join("")}</select>`);
const datos = filas => `<dl class="detalle">${filas.map(([etiqueta, valor]) =>
    `<div><dt>${etiqueta}</dt><dd>${valor}</dd></div>`).join("")}</dl>`;
const resumen = filas => `<dl class="indicadores">${filas.map(([etiqueta, valor]) =>
    `<div><dt>${etiqueta}</dt><dd>${valor}</dd></div>`).join("")}</dl>`;
const avisar = texto => `<p class="aviso">${texto}</p>`;
const atajo = (texto, destino, nombre) => vinculo(icono(nombre) + texto, destino, "boton");
const enlaceMuestra = texto => boton(texto, "", 'data-muestra');
const accionesCaja = `${icono("cash-stack")}${cajaCerrada ? "Abrir caja" : "Mi caja"}`;
const masGestion = `
<div class="cuadricula">
    <section><h3>Gestión</h3><p class="secundario">Clientes, usuarios y proveedores</p></section>
    <section><h3>Inventario</h3><p class="secundario">Almacenes, movimientos y ajustes</p></section>
    <section><h3>Gestión comercial</h3><p class="secundario">Compras, facturas, devoluciones y reportes</p></section>
    <section><h3>Administración avanzada</h3><p class="secundario">Exportaciones, auditoría y mantenimiento</p></section>
</div>`;

const grupos = {
    inicio: ["inicio", "dashboard-usuario"],
    fiados: ["fiados", "cliente", "cuenta", "confirmar-abono"],
    cotizaciones: ["cotizaciones", "crear-cotizacion", "detalle-cotizacion"],
    ventas: ["ventas", "detalle-venta", "venta-anulada", "venta-caja-cerrada"],
};
const grupo = Object.keys(grupos).find(clave => grupos[clave].includes(vista)) || "inicio";
const ventasTitulo = admin ? "Historial de ventas" : "Mis ventas";
const cotizacionesTitulo = admin ? "Cotizaciones" : "Mis cotizaciones";
const fiadosTitulo = admin ? "Fiados y abonos" : "Fiados";

function menu() {
    const item = (destino, texto, simbolo) => `<a href="${url(destino)}" ${grupo === destino ? 'aria-current="page"' : ""}>${icono(simbolo)}${texto}</a>`;
    const muestra = (texto, simbolo) => `<a href="#contenido" data-muestra>${icono(simbolo)}${texto}</a>`;
    return `<img src="../../../static/branding/stk-brand-01/stockex-logo-dark.png" alt="STOCKEX">
    <nav aria-label="Navegación principal">
        <span class="grupo">${admin ? "General" : "Operaciones"}</span>
        ${item("inicio", "Inicio", "house-door")}
        ${admin ? muestra("Inteligencia comercial", "bar-chart") + muestra("Mesa de ayuda", "headset") + '<span class="grupo">Operaciones</span>' : ""}
        ${muestra("Punto de venta", "cart3")}
        ${item("ventas", ventasTitulo, "clock-history")}
        ${muestra("Caja", "cash-stack")}
        ${item("fiados", fiadosTitulo, "wallet2")}
        ${!admin ? muestra("Productos", "boxes") : ""}
        ${item("cotizaciones", "Cotizaciones", "file-earmark-text")}
        ${admin ? [
            ["Gestión", "Clientes · Usuarios · Proveedores"],
            ["Inventario", "Productos · Almacenes · Movimientos · Ajustes"],
            ["Gestión comercial", "Compras · Facturas · Devoluciones · Reportes"],
            ["Administración avanzada", "Exportaciones · Auditoría · Mantenimiento"],
        ].map(([titulo, texto]) => `<details><summary>${titulo}${icono("chevron-down")}</summary><div>${texto}</div></details>`).join("") : ""}
    </nav>`;
}

function inicio() {
    if (admin) {
        return cabecera("Inicio administrativo", "Domingo 13 de diciembre de 2026") + `
        <div class="secciones">
            <section class="panel">
                <h2 class="resultados-titulo">Operación de hoy</h2>
                ${resumen([["Ventas vigentes", "$32.700"], ["Cajas abiertas", "2"], ["Saldo por cobrar", "$14.700"]])}
            </section>
            <div class="acciones basicos" aria-label="Acciones habituales">
                ${boton(icono("cart3") + "Punto de venta", "primario", "data-muestra")}
                ${enlaceMuestra(accionesCaja)}
                ${atajo("Historial de ventas", "ventas", "clock-history")}
                ${atajo("Fiados y abonos", "fiados", "wallet2")}
                ${atajo("Cotizaciones", "cotizaciones", "file-earmark-text")}
                ${enlaceMuestra(icono("boxes") + "Productos")}
                ${enlaceMuestra(icono("bar-chart") + "Inteligencia comercial")}
            </div>
            ${plegable("Desglose de ventas y abonos", datos([["Cantidad de ventas", "5"], ["Promedio por venta", "$6.540"], ["Efectivo", "$4.900"], ["Tarjeta", "$9.600"], ["Transferencia", "$0"], ["Fiado", "$18.200"], ["Abonos recibidos", "$3.500"]]))}
            ${plegable("Cajas, deuda y ventas recientes", `<div class="secciones">
                ${datos([["Cajas abiertas", "Alex · Luz"], ["Saldo vencido", "$6.200"], ["Clientes con deuda", "2"]])}
                <div class="acciones">${enlaceMuestra("Supervisar cajas")} ${enlaceMuestra("Historial de cierres")} ${vinculo("Últimas ventas", "ventas")}</div>
            </div>`)}
            ${plegable("Más opciones de gestión", masGestion)}
        </div>`;
    }
    return cabecera(cajaCerrada ? "Hola, Pablo" : "Hola, Luz") + `
    <div class="secciones">
        <section class="franja color" aria-label="Estado de caja">
            <div>
                ${estado(cajaCerrada ? "Caja cerrada" : "Caja abierta", cajaCerrada ? "alerta" : "exito", cajaCerrada ? "lock" : "check-circle")}
                <p class="secundario">${cajaCerrada ? "Abre tu caja para registrar ventas y abonos." : "Puedes registrar ventas y abonos."}</p>
            </div>
            <div class="acciones">
                ${boton(cajaCerrada ? accionesCaja : icono("cart3") + "Punto de venta", "primario", "data-muestra")}
                ${boton(cajaCerrada ? "Punto de venta" : "Mi caja", "", "data-muestra")}
            </div>
        </section>
        <div class="acciones basicos" aria-label="Acciones del turno">
            ${enlaceMuestra(icono("boxes") + "Consultar productos")}
            ${atajo("Fiados", "fiados", "wallet2")}
            ${atajo("Nueva cotización", "crear-cotizacion", "file-earmark-text")}
            ${atajo("Mis ventas", "ventas", "clock-history")}
        </div>
        ${plegable("Mis ventas de hoy", `<div class="secciones">${resumen([["Ventas vigentes", "2"], ["Total de hoy", "$15.400"], ["Anuladas", "1"]])}${vinculo("Ver últimas ventas", "ventas", "enlace")}</div>`)}
        ${plegable("Consulta rápida y favoritos", `<div class="secciones">${campo("Buscar productos", '<input type="search" placeholder="Nombre, SKU o código de barras">')}${vinculo("Ver favoritos y productos recientes", "dashboard-usuario", "enlace")}</div>`)}
    </div>`;
}

function dashboard() {
    return regreso("Inicio", "inicio") + cabecera("Favoritos y productos recientes", "", enlaceMuestra("Consultar catálogo")) + `
    <div class="secciones">
        ${plegable("Resumen del catálogo", resumen([["Productos activos", "532"], ["Categorías", "1"]]))}
        <section class="panel"><h2 class="resultados-titulo">Mis favoritos</h2>
            <div class="links"><a data-muestra href="#contenido">${admin ? "Café en grano" : "Jugo de manzana"}</a>
            <a data-muestra href="#contenido">Ver todos mis favoritos</a></div>
        </section>
        ${plegable("Productos recientes", '<div class="links"><a data-muestra href="#contenido">Café en grano</a><a data-muestra href="#contenido">Jugo de manzana</a></div>')}
    </div>`;
}

const clientes = [
    ["Emilia Rojas", "$8.500", "Con deuda", "alerta", "1 cuenta pendiente", "emilia"],
    ["Martín Díaz", "$6.200", "Vencida", "error", "1 cuenta vencida", "martin"],
    ["Rocío Soto", "$0", "Sin saldo", "exito", "Sin cuentas pendientes", "rocio"],
];
function fiados() {
    return cabecera(fiadosTitulo, "", admin ? enlaceMuestra("Crear cliente") : "") + `
    <form class="filtros">
        ${campo("Buscar cliente", '<input type="search" name="q" placeholder="Nombre, RUT, teléfono o ID">', "crece")}
        <label class="boton"><input type="checkbox" name="deuda"> Con deuda</label>
        <button class="boton primario">Buscar</button>
        ${plegable("Más filtros", `<div class="linea-formulario">
            ${opciones("Estado del cliente", ["Todos", "Activos", "Inactivos"])}
            ${opciones("Orden", ["Nombre", "Mayor saldo"])}
            <label><input type="checkbox"> Solo cuentas vencidas</label>
            ${boton("Limpiar", "", 'data-limpiar="clientes"')}
        </div>`)}
    </form>
    <div class="secciones">
        <section class="panel"><h2 class="resultados-titulo">Clientes</h2>
            <ul class="filas" id="clientes">
                ${clientes.map(([nombre, saldo, situacion, clase, detalle, identificador]) =>
                `<li data-nombre="${nombre}" data-deuda="${saldo !== "$0"}">
                    <span class="fila-titulo">${nombre}<small>${detalle}</small></span>
                    <span class="ext">${estado(situacion, clase)}</span><strong class="importe">${saldo}</strong>
                    ${vinculo("Ver ficha", "cliente", "boton", {cliente: identificador})}
                </li>`).join("")}
            </ul>
            <p id="clientes-vacio" role="status" hidden>Sin clientes que coincidan con la búsqueda.</p>
        </section>
        ${plegable("Resumen de saldos y abonos", datos([["Saldo pendiente", "$14.700"], ["Saldo vencido", "$6.200"], ["Clientes con deuda", "2"], ["Abonos de hoy", "$3.500"]]))}
    </div>`;
}

const persona = clientes.find(fila => fila[5] === parametros.get("cliente")) || clientes[0];
function ficha(esCuenta = false) {
    const [nombre, saldo, situacion, clase, , id] = persona;
    const puedeAbonar = saldo !== "$0" && !cajaCerrada;
    const venta = id === "martin" ? "V-101" : "V-104";
    const detalleCuenta = esCuenta
        ? ["Monto original", id === "martin" ? "$6.200" : "$12.000"]
        : ["Crédito disponible", id === "emilia" ? "$41.500" : "$13.800"];
    return regreso(esCuenta ? "Volver a la ficha" : "Volver a Fiados", esCuenta ? "cliente" : "fiados")
        + cabecera(nombre, esCuenta ? "Cuenta de la venta " + venta : "Ficha del cliente") + `
    <div class="secciones">
        <div id="abono-resultado" class="franja mensaje" role="status" tabindex="-1" hidden></div>
        <section class="franja color" aria-label="Saldo de la cuenta">
            <div><p class="secundario">Saldo pendiente</p><strong class="importe-grande" id="saldo-ficha">${saldo}</strong></div>
            <div class="acciones">
                ${estado(id === "emilia" ? "Pago parcial" : situacion, clase)}
                ${puedeAbonar ? abrir("Registrar abono", "abono", "primario") : ""}
            </div>
        </section>
        ${cajaCerrada ? avisar("Tu caja está cerrada. Ábrela antes de registrar un abono.") + '<div>' + enlaceMuestra("Abrir caja") + '</div>' : ""}
        <section class="panel">
            <h2 class="resultados-titulo">Movimientos recientes</h2>
            ${id === "emilia" ? `<ul class="filas">
                <li><span class="fila-titulo">Venta fiada V-104<small>13/12/2026</small></span><span class="ext">Cuenta con pago parcial</span><strong class="importe">$12.000</strong>
                ${esCuenta ? "" : vinculo("Ver cuenta", "cuenta", "boton", {cliente: id, caja: cajaCerrada ? "cerrada" : "abierta"})}</li>
                <li><span class="fila-titulo">Abono<small>13/12/2026</small></span><span class="ext">Efectivo</span><strong class="importe">$3.500</strong></li>
            </ul>` : '<p class="secundario">Consulta las cuentas y los abonos de la ficha.</p>'}
        </section>
        ${plegable("Datos personales y condiciones de crédito", datos([["Estado del cliente", "Activo"], ["RUT", "Sin RUT"], detalleCuenta]))}
        ${plegable("Cuentas e historial completo de abonos", `<div class="linea-formulario">${opciones("Estado", ["Pendientes", "Pagadas", "Canceladas", "Todas"])}
            ${esCuenta || id === "rocio" ? "" : vinculo("Ver cuenta " + venta, "cuenta", "boton", {cliente: id})}${enlaceMuestra("Actualizar saldo e historial")}</div>`)}
    </div>
    ${puedeAbonar ? dialogoAbono(nombre, saldo, venta) : ""}`;
}

function dialogoAbono(nombre, saldo, venta) {
    return `<dialog id="abono" aria-labelledby="abono-titulo">
        <div class="secciones">
            <header><h2 id="abono-titulo">Registrar abono</h2><p class="secundario">${nombre} · Venta ${venta} · Mi caja</p></header>
            <form id="abono-editar" class="secciones">
                ${datos([["Saldo vigente", saldo]])}
                ${campo("Importe en CLP", '<input id="importe-abono" inputmode="numeric" value="3000" required>')}
                <div>${boton("Pagar saldo completo", "", 'id="abono-completo"')}</div>
                ${campo("Medio de pago", '<select id="medio-abono"><option>Efectivo</option><option>Tarjeta</option><option>Transferencia</option></select>')}
                ${plegable("Referencia y observaciones", `<div class="secciones">${campo("Referencia (opcional)", "<input>")}${campo("Observaciones (opcional)", '<textarea rows="2"></textarea>')}</div>`)}
                ${datos([["Saldo previsto", '<output id="saldo-previsto">$5.500</output>']])}
                <div class="acciones">${boton("Cancelar", "", "data-cerrar autofocus")}<button class="boton primario">Revisar abono</button></div>
            </form>
            <div id="abono-revisar" class="secciones" hidden>
                ${datos([["Saldo vigente", saldo], ["Importe y medio", '<span id="resumen-abono">$3.000 · Efectivo</span>'], ["Saldo previsto", '<span id="resumen-saldo">$5.500</span>']])}
                <div class="acciones">${boton("Volver", "", 'id="abono-volver"')}${boton("Confirmar abono", "primario", 'id="abono-confirmar"')}</div>
            </div>
        </div>
    </dialog>`;
}

const cotizaciones = [
    ["COT-026", "Emilia Rojas", "$13.500", "Pendiente", "neutro", "13/12/2026"],
    ["COT-025", "Rocío Soto", "$9.000", "Pendiente", "neutro", "13/12/2026"],
    ["COT-024", "Emilia Rojas", "$7.900", "Pendiente", "neutro", "13/12/2026"],
    ["COT-023", "Martín Díaz", "$1.700", "Vencida", "alerta", "13/12/2026"],
];
function listaCotizaciones() {
    return cabecera(cotizacionesTitulo, "", vinculo("Nueva cotización", "crear-cotizacion", "boton primario")) + `
    ${guardada ? `<div class="franja mensaje" role="status" tabindex="-1">
        <strong>Cotización COT-027 guardada correctamente.</strong>${vinculo("Ver cotización", "detalle-cotizacion", "enlace", {guardada: "1"})}
    </div>` : ""}
    <form class="filtros">
        ${campo("Cliente", '<input type="search" placeholder="Buscar por nombre">', "crece")}
        ${opciones("Estado", ["Todos los estados", "Pendiente", "Aprobada", "Rechazada", "Vencida"])}
        <button class="boton primario">Filtrar</button>
        ${plegable("Más filtros", `<div class="linea-formulario">
            ${campo("Número de cotización", '<input type="search" placeholder="COT-024">')}
            ${campo("Fecha desde", '<input type="date">')}${campo("Fecha hasta", '<input type="date">')}
            ${boton("Limpiar filtros", "", "data-muestra")}
        </div>`)}
    </form>
    <div class="secciones">
        <section class="panel"><h2 class="resultados-titulo">Resultados</h2><ul class="filas">
        ${[...(guardada ? [["COT-027", "Emilia Rojas", "$7.900", "Pendiente", "neutro", "13/12/2026"]] : []), ...cotizaciones]
            .filter(([numero]) => admin || ["COT-024", "COT-025", "COT-027"].includes(numero))
            .map(([numero, nombre, saldo, situacion, clase, fecha]) => `<li>
                <span class="fila-titulo">${nombre}<small>${numero} · ${fecha}</small></span>
                <span class="ext">${estado(situacion, clase)}</span><strong class="importe">${saldo}</strong>
                ${vinculo("Ver", "detalle-cotizacion", "boton", numero === "COT-027" ? {guardada: "1"} : {})}
            </li>`).join("")}
        </ul></section>
        ${plegable("Total cotizado", datos([["Total de los resultados", admin ? "$32.100" : "$16.900"]]))}
    </div>`;
}

function productosCotizacion(editable) {
    return `<ul class="filas" id="lineas-cotizacion">
        ${[["Jugo de manzana", 2, 1700], ["Café en grano", 1, 4500]].map(([nombre,cantidad,precio]) => `
        <li>
            <span class="fila-titulo">${nombre}<small>${monto(precio)} por unidad</small></span>
            ${editable ? campo("Cantidad", `<input inputmode="numeric" min="1" value="${cantidad}" data-precio="${precio}">`, "cantidad") : `<span class="ext">${cantidad} unidades</span>`}
            <strong class="importe">${monto(cantidad * precio)}</strong>
            ${editable ? boton("Quitar", "", `data-quitar aria-label="Quitar ${nombre}"`) : ""}
        </li>`).join("")}
    </ul>`;
}

function crearCotizacion() {
    return regreso("Volver a cotizaciones", "cotizaciones") + cabecera("Nueva cotización") + `
    <form id="cotizacion" class="secciones">
        <section class="panel">
            <div class="linea-formulario">
                ${campo("Cliente", '<input value="Emilia Rojas" placeholder="Nombre o ficha de cliente" required>', "crece")}
                ${enlaceMuestra("Buscar ficha")}
                ${campo("Válida hasta", '<input type="date" min="2026-12-13" value="2026-12-20" required>')}
            </div>
        </section>
        <section class="panel"><h2 class="resultados-titulo">Productos</h2>
            ${campo("Buscar productos", '<input type="search" id="buscar-productos" placeholder="Nombre, SKU o código de barras">')}
            <div class="acciones" id="sugerencia-producto" hidden>
                ${boton("¿Quizás quisiste decir «jugo de manzana»?", "", 'id="aceptar-sugerencia"')}
            </div>
            ${productosCotizacion(true)}
        </section>
        ${plegable("Contacto, descuentos y notas", `<div class="cuadricula">
            ${campo("Contacto", "<input>")}${campo("Teléfono", '<input type="tel">')}${campo("Correo", '<input type="email">')}
            ${admin ? campo("Descuento autorizado en CLP", '<input id="descuento" type="number" min="0" value="0">') : ""}
            ${campo("Notas", '<textarea rows="2"></textarea>')}
        </div>`)}
        <div class="resumen-guardar"><dl><dt>Total estimado</dt><dd><output id="cotizacion-total">$7.900</output></dd></dl>
            <div class="acciones">${vinculo("Cancelar", "cotizaciones", "boton plano")}<button class="boton primario">Guardar cotización</button></div></div>
    </form>`;
}

function documentosCotizacion() {
    return `<div class="cuadricula">
        <section><h3>Imprimir</h3><div class="acciones">${enlaceMuestra("Abrir A4")}${enlaceMuestra("Abrir térmica de 80 mm")}</div></section>
        <section><h3>Descargar</h3><div class="acciones">${enlaceMuestra("Descargar A4")}${enlaceMuestra("Descargar térmica")}</div></section>
        <section><h3>Correo</h3>${enlaceMuestra(correoHabilitado ? "Enviar por correo" : "Historial de correo")}</section>
    </div>`;
}

function detalleCotizacion() {
    return regreso("Volver a cotizaciones", "cotizaciones") + cabecera(guardada ? "Cotización COT-027" : "Cotización COT-024", "Emilia Rojas · Válida hasta el 20/12/2026") + `
    <div class="secciones">
        <div class="franja color"><div><p class="secundario">Total cotizado</p><strong class="importe-grande">$7.900</strong></div>${estado("Pendiente", "neutro")}</div>
        ${plegable("Imprimir, descargar o consultar correo", documentosCotizacion())}
        <section class="panel"><h2 class="resultados-titulo">Productos</h2>${productosCotizacion(false)}</section>
        ${plegable("Datos del cliente, vendedor y notas", datos([["Cliente", "Emilia Rojas"], ["Vendedora", "Luz"], ["Notas", "Entrega coordinada con el cliente."]]))}
    </div>`;
}

const ventas = [
    ["V-107", "13/12/2026", "Tarjeta", "$9.600", false, "detalle-venta", "Alex"],
    ["V-106", "13/12/2026", "Efectivo", "$3.400", false, "detalle-venta", "Luz"],
    ["V-105", "13/12/2026", "Efectivo", "$2.400", true, "venta-anulada", "Luz"],
    ["V-104", "13/12/2026", "Fiado", "$12.000", false, "detalle-venta", "Luz"],
    ["V-102", "13/12/2026", "Efectivo", "$1.500", false, "venta-caja-cerrada", "Pablo"],
    ["V-101", "13/12/2026", "Fiado", "$6.200", false, "venta-caja-cerrada", "Pablo"],
];
const etiquetaVenta = anulada => anulada ? estado("Anulada", "error", "x-circle") : estado("Vigente", "exito", "check-circle");

function listaVentas() {
    return cabecera(ventasTitulo, "", boton(icono("cart3") + "Punto de venta", "", "data-muestra")) + `
    <form class="filtros" id="form-ventas">
        ${campo("Número de venta", '<input type="search" name="numero" placeholder="Ej. V-106">', "crece")}
        ${opciones("Período", ["Hoy", "Ayer", "Últimos 7 días", "Este mes", "Todas", "Personalizado"])}
        ${campo("Desde", '<input type="date" aria-label="Desde" value="2026-12-13">')}
        ${campo("Hasta", '<input type="date" aria-label="Hasta" value="2026-12-13">')}
        <button class="boton primario">Filtrar</button>
        ${plegable("Filtros avanzados", `<div class="linea-formulario">
            ${opciones("Medio de pago", ["Todos", "Efectivo", "Tarjeta", "Transferencia", "Fiado", "Mixto"])}
            ${opciones("Estado", ["Todos", "Vigente", "Anulada"])}
            ${opciones("Modalidad", ["Todas", "Rápida", "Detallada", "Sin clasificar"])}
            ${admin ? opciones("Operador", ["Todos", "Alex", "Luz", "Pablo"]) : ""}
            ${boton("Limpiar filtros", "", "data-muestra")}
        </div>`)}
    </form>
    <div class="secciones">
        <section class="franja" aria-label="Resumen del período">
            <p class="secundario">Total vendido vigente <strong class="importe">${admin ? "$32.700" : "$15.400"}</strong></p>
            <p class="secundario">${admin ? "5" : "2"} ventas vigentes · 1 anulada</p>
        </section>
        <section class="panel">
            <div class="franja mb-1 p-0 border-0">
                <h2>Ventas del período</h2>
                <div class="acciones">${boton("Actualizar", "plano", "data-muestra")}</div>
            </div>
            <ul class="filas" id="ventas">
                ${ventas.filter(fila => admin || fila[6] === "Luz").map(([numero, fecha, medio, importe, anulada, destino, vendedor]) => `
                <li data-numero="${numero}">
                    <span class="fila-titulo">${numero}<small>${fecha} · ${medio}</small></span>
                    <span class="ext">${etiquetaVenta(anulada)}${admin ? " · " + vendedor : ""}</span><strong class="importe">${importe}</strong>
                    ${vinculo("Ver detalle", destino, "boton", {venta: numero})}
                </li>`).join("")}
            </ul>
            <p id="ventas-vacio" role="status" hidden>No hay ventas que coincidan con la búsqueda.</p>
        </section>
        ${plegable("Promedio, anulaciones y medios de pago", datos([["Promedio", admin ? "$6.540" : "$7.700"], ["Monto original anulado", "$2.400"], ["Efectivo", admin ? "$4.900" : "$3.400"], ["Tarjeta", admin ? "$9.600" : "$0"], ["Transferencia", "$0"], ["Fiado", admin ? "$18.200" : "$12.000"]]))}
        ${admin ? plegable("Administrar historial", '<p>Revisión de eliminaciones y motivos de bloqueo según permisos y configuración.</p>' + enlaceMuestra("Revisar seleccionadas")) : ""}
    </div>`;
}

function detalleVenta() {
    const numero = parametros.get("venta") || {"venta-anulada": "V-105", "venta-caja-cerrada": "V-102"}[vista] || "V-106";
    const fila = ventas.find(venta => venta[0] === numero) || ventas[1];
    const [ , fecha, medio, importe, anulada, , vendedor] = fila;
    const cerrada = vista === "venta-caja-cerrada";
    const motivo = anulada ? "La venta ya está anulada. Los tickets se emiten para ventas vigentes."
        : !admin ? "Solo una cuenta con permiso de anulación puede anular esta venta."
        : cerrada ? "La sesión de caja de esta venta ya cerró." : "";
    const acciones = anulada ? enlaceMuestra("Historial de correo") : abrir(icono("receipt") + "Comprobantes", "documentos-venta", "primario");
    return regreso("Volver al historial", "ventas") + cabecera("Venta " + numero, fecha + " · " + medio, acciones) + `
    <div class="secciones">
        <section class="franja color">
            <div><p class="secundario">${anulada ? "Monto original" : "Total de la venta"}</p><strong class="importe-grande">${importe}</strong></div>
            ${etiquetaVenta(anulada)}
        </section>
        ${motivo ? avisar(motivo) : ""}
        ${anulada ? `<section class="panel"><h2>Información de la anulación</h2>
            ${datos([["Motivo", "Importe ingresado dos veces"], ["Responsable", "Alex"]])}</section>` : ""}
        <section class="panel">
            <h2 class="resultados-titulo">Productos</h2>
            ${numero === "V-106" ? datos([["Jugo de manzana · 2 × $1.700", "$3.400"]]) : '<p class="secundario">Venta rápida sin detalle de productos.</p>'}
        </section>
        ${plegable("Datos de la venta", datos([["Operador", vendedor], ["Fecha", fecha], ["Método de pago", medio],
            ["Modalidad", numero === "V-106" ? "Detallada" : "Rápida"], ["Sesión de caja", cerrada ? "Cerrada" : "Abierta en el ejemplo"]]))}
        ${admin && (!motivo || anulada) ? plegable("Más acciones autorizadas", `<div class="acciones">
            ${!motivo ? abrir("Anular venta", "anular", "peligro") : ""}
            ${anulada ? enlaceMuestra("Revisar bloqueos de eliminación") : ""}
            </div>`) : ""}
    </div>
    ${!anulada ? `<dialog id="documentos-venta" aria-labelledby="documentos-venta-titulo">
        <div class="secciones"><h2 id="documentos-venta-titulo">Comprobantes de la venta</h2>
        <div class="acciones">${enlaceMuestra("Ticket térmico")}${enlaceMuestra("Ticket A4")}${enlaceMuestra(correoHabilitado ? "Enviar por correo" : "Historial de correo")}</div>
        <div>${boton("Cerrar", "", "data-cerrar autofocus")}</div></div>
    </dialog>` : ""}
    ${!motivo ? `<dialog id="anular" aria-labelledby="anular-titulo">
        <div class="secciones"><h2 id="anular-titulo">Revisar anulación</h2>
        ${avisar("Anular es irreversible. El ajuste interno no devuelve dinero.")}
        ${datos([["Venta", numero], ["Importe original", importe]])}
        ${campo("Motivo de la anulación", '<textarea rows="3" required></textarea>')}
        <div class="acciones">${boton("Volver", "", "data-cerrar autofocus")}${boton("Confirmar anulación", "peligro", "data-muestra")}</div></div>
    </dialog>` : ""}`;
}

const vistas = {
    inicio, "dashboard-usuario": dashboard, fiados, cliente: () => ficha(), cuenta: () => ficha(true),
    "confirmar-abono": () => ficha(true), cotizaciones: listaCotizaciones, "crear-cotizacion": crearCotizacion,
    "detalle-cotizacion": detalleCotizacion, ventas: listaVentas, "detalle-venta": detalleVenta,
    "venta-anulada": detalleVenta, "venta-caja-cerrada": detalleVenta,
};

$("#lateral").innerHTML = menu();
$("#menu-movil").innerHTML = menu();
$("#seccion").textContent = {inicio: "Inicio", fiados: fiadosTitulo, cotizaciones: "Cotizaciones", ventas: ventasTitulo}[grupo];
$("#perfil").textContent = admin ? "Alex" : cajaCerrada ? "Pablo" : "Luz";
$("#perfil").href = url(vista, {rol: admin ? "vendedor" : "admin"});
$("#contenido").innerHTML = (vistas[vista] || inicio)() + (parametros.get("captura") ? "" : `
<nav class="alternos" aria-label="Otras vistas de la propuesta">
    ${vinculo("Inicio con caja cerrada", "inicio", "enlace", {caja: "cerrada", rol: "vendedor"})}
    ${vinculo("Vista de cuenta", "cuenta", "enlace")}
    ${vinculo("Venta anulada", "venta-anulada", "enlace")}
    ${admin ? vinculo("Venta con caja cerrada", "venta-caja-cerrada", "enlace") : ""}
</nav>`);
if (guardada && vista === "cotizaciones") $(".mensaje").focus();

const aviso = document.createElement("dialog");
aviso.setAttribute("aria-label", "Acción de la propuesta");
aviso.innerHTML = `<div class="secciones"><p>Esta vista ilustra el acceso. El control conserva su destino y permisos en STOCKEX.</p>
<div>${boton("Cerrar", "", "data-cerrar autofocus")}</div></div>`;
document.body.append(aviso);

document.addEventListener("click", evento => {
    const control = evento.target.closest("button, a");
    if (!control) return;
    if (control.dataset.abrir) document.getElementById(control.dataset.abrir).showModal();
    if (control.hasAttribute("data-cerrar")) control.closest("dialog").close();
    if (control.hasAttribute("data-muestra")) {
        evento.preventDefault();
        aviso.showModal();
    }
});

$("#tema").addEventListener("click", evento => {
    const oscuro = document.documentElement.dataset.bsTheme !== "dark";
    document.documentElement.dataset.bsTheme = oscuro ? "dark" : "light";
    evento.currentTarget.setAttribute("aria-pressed", oscuro);
});

$("#texto").addEventListener("click", evento => {
    const grande = evento.currentTarget.getAttribute("aria-pressed") !== "true";
    document.documentElement.style.fontSize = grande ? "125%" : "100%";
    evento.currentTarget.setAttribute("aria-pressed", grande);
});

const dialogo = $("#abono");
if (dialogo) {
    const saldoVigente = persona[5] === "martin" ? 6200 : 8500;
    const entrada = $("#importe-abono");
    const edicion = $("#abono-editar");
    const revision = $("#abono-revisar");
    function calcularAbono() {
        const valor = Number(entrada.value.replaceAll(".", ""));
        const valido = /^\d+$/.test(entrada.value.replaceAll(".", "")) && valor > 0 && valor <= saldoVigente;
        entrada.setCustomValidity(valido ? "" : "Ingresa un importe mayor que cero y dentro del saldo vigente.");
        $("#saldo-previsto").textContent = valido ? monto(saldoVigente - valor) : "—";
        return valor;
    }
    entrada.addEventListener("input", calcularAbono);
    $("#abono-completo").addEventListener("click", () => {
        entrada.value = String(saldoVigente);
        calcularAbono();
        entrada.focus();
    });
    edicion.addEventListener("submit", evento => {
        evento.preventDefault();
        const valor = calcularAbono();
        if (!entrada.reportValidity()) return;
        $("#resumen-abono").textContent = monto(valor) + " · " + $("#medio-abono").selectedOptions[0].textContent;
        $("#resumen-saldo").textContent = monto(saldoVigente - valor);
        $("#abono-titulo").textContent = "Confirmar abono";
        edicion.hidden = true;
        revision.hidden = false;
        $("#abono-volver").focus();
    });
    $("#abono-volver").addEventListener("click", () => {
        $("#abono-titulo").textContent = "Registrar abono";
        revision.hidden = true;
        edicion.hidden = false;
        entrada.focus();
    });
    $("#abono-confirmar").addEventListener("click", () => {
        dialogo.close();
        const restante = $("#resumen-saldo").textContent;
        $("#saldo-ficha").textContent = restante;
        $("[data-abrir=abono]").disabled = true;
        const mensaje = $("#abono-resultado");
        mensaje.textContent = "Abono registrado. Saldo pendiente " + restante + ".";
        mensaje.hidden = false;
        mensaje.focus();
    });
    calcularAbono();
    if (vista === "confirmar-abono" || parametros.get("dialogo") === "abono") {
        dialogo.showModal();
        if (vista === "confirmar-abono") edicion.requestSubmit();
    }
}

const filtroClientes = $(".filtros:has([name=deuda])");
if (filtroClientes) {
    function filtrarClientes() {
        const consulta = filtroClientes.elements.q.value.toLocaleLowerCase("es-CL").trim();
        let visibles = 0;
        for (const fila of document.querySelectorAll("#clientes li")) {
            fila.hidden = !fila.dataset.nombre.toLocaleLowerCase("es-CL").includes(consulta)
                || (filtroClientes.elements.deuda.checked && fila.dataset.deuda !== "true");
            if (!fila.hidden) visibles += 1;
        }
        $("#clientes-vacio").hidden = visibles !== 0;
    }
    filtroClientes.addEventListener("submit", evento => {
        evento.preventDefault();
        filtrarClientes();
    });
    $("[data-limpiar=clientes]").addEventListener("click", () => {
        filtroClientes.reset();
        filtrarClientes();
    });
}

const cotizacion = $("#cotizacion");
if (cotizacion) {
    function calcularCotizacion() {
        let total = 0;
        for (const input of cotizacion.querySelectorAll("[data-precio]")) {
            const importe = Number(input.dataset.precio) * Math.max(0, Number.parseInt(input.value, 10) || 0);
            input.closest("li").querySelector(".importe").textContent = monto(importe);
            total += importe;
        }
        total -= Number($("#descuento")?.value || 0);
        $("#cotizacion-total").textContent = monto(Math.max(0, total));
    }
    cotizacion.addEventListener("submit", evento => {
        evento.preventDefault();
        const opciones = {guardada: "1"};
        if (parametros.has("captura")) opciones.captura = "1";
        location.assign(url("cotizaciones", opciones));
    });
    cotizacion.addEventListener("input", calcularCotizacion);
    for (const control of cotizacion.querySelectorAll("[data-quitar]")) {
        control.addEventListener("click", () => {
            control.closest("li").remove();
            calcularCotizacion();
        });
    }
    const buscar = $("#buscar-productos");
    buscar.addEventListener("input", () => {
        $("#sugerencia-producto").hidden = !buscar.value.toLowerCase().includes("juggo");
    });
    buscar.addEventListener("keydown", evento => {
        if (evento.key === "Enter") evento.preventDefault();
    });
    $("#aceptar-sugerencia").addEventListener("click", () => {
        buscar.value = "Jugo de manzana";
        $("#sugerencia-producto").hidden = true;
        buscar.focus();
    });
}

for (const filtro of document.querySelectorAll(".filtros:not(:has([name=deuda]))")) {
    filtro.addEventListener("submit", evento => {
        evento.preventDefault();
        if (filtro.id !== "form-ventas") return;
        const numero = filtro.elements.numero.value.toUpperCase().trim();
        const filas = [...document.querySelectorAll("#ventas li")];
        for (const fila of filas) fila.hidden = !fila.dataset.numero.includes(numero);
        $("#ventas-vacio").hidden = filas.some(fila => !fila.hidden);
    });
}
