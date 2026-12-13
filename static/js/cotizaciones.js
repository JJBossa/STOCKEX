import {recuperacion as intentos} from "./recuperacion-web.js";
import {montarBuscador, PRECIO} from "./buscador-productos.js?v=stk10i1-busqueda";
import {uuidV4} from "./solicitud-financiera.js";
import {mostrarErrorCampo, validarNumero, validarVencimiento} from "./validacion-formularios.js";

const formulario = document.getElementById("cotizacion-formulario");
const campos = document.getElementById("cotizacion-campos");
const error = document.getElementById("cotizacion-error");
const confirmacion = document.getElementById("cotizacion-confirmacion");
const recuperacion = document.getElementById("cotizacion-recuperacion");
const recuperar = document.getElementById("cotizacion-recuperar");
const lista = document.getElementById("cotizacion-items");
const cliente = document.getElementById("cotizacion-cliente");
const vencimiento = document.getElementById("cotizacion-vencimiento");
const botonGuardar = formulario.querySelector('button[type="submit"]');
const estadoCliente = document.getElementById("cotizacion-estado-cliente");
const resultadosCliente = document.getElementById("cotizacion-resultados-cliente");
const buscarCliente = document.getElementById("cotizacion-buscar-cliente");
const descuento = document.getElementById("cotizacion-descuento");
const buscador = formulario.querySelector("[data-buscador-productos]");
const maxCantidad = Number(formulario.dataset.maxCantidad);
const maxLineas = Number(formulario.dataset.maxLineas);
const maxSubtotalLinea = Number(formulario.dataset.maxSubtotalLinea);
const cuenta = formulario.dataset.cuenta;
const almacen = `stockex:cotizacion:${cuenta}`;
const lineas = new Map();
const borradorInicial = datosBorradorStockex(formulario);
protegerBorradorStockex(formulario, () => lineas.size > 0 || datosBorradorStockex(formulario) !== borradorInicial);

let clienteId = null;
let pendiente = null;
let enviando = false;
let busquedaCliente = null;

function informar(mensaje = "") {
    error.textContent = mensaje;
    error.hidden = !mensaje;
    if (mensaje) error.focus();
}

function actualizarEstado() {
    campos.disabled = Boolean(pendiente) || enviando;
    recuperacion.hidden = !pendiente;
    recuperar.disabled = enviando;
    botonGuardar.textContent = enviando ? "Guardando cotización…" : "Guardar cotización";
    recuperar.textContent = enviando ? "Verificando cotización…" : "Recuperar cotización";
    formulario.setAttribute("aria-busy", String(enviando));
}

function actualizarTotales() {
    let subtotal = 0;
    let cantidadesValidas = true;
    for (const linea of lineas.values()) {
        if (!linea.cantidad.validity.valid) {
            linea.importe.textContent = "—";
            cantidadesValidas = false;
            continue;
        }
        const importe = (Number(linea.cantidad.value) || 0) * linea.producto.precio;
        linea.importe.textContent = PRECIO.format(importe);
        subtotal += importe;
    }
    if (descuento) {
        if (cantidadesValidas) descuento.max = String(subtotal);
        else descuento.removeAttribute("max");
        validarNumero(descuento);
    }
    document.getElementById("cotizacion-subtotal").textContent = cantidadesValidas ? PRECIO.format(subtotal) : "—";
    document.getElementById("cotizacion-total").textContent = cantidadesValidas && (!descuento || descuento.validity.valid)
        ? PRECIO.format(subtotal - (Number(descuento?.value) || 0)) : "—";
    document.getElementById("cotizacion-sin-productos").hidden = lineas.size > 0;
}

montarBuscador(buscador, {enlaceDetalle: false, limpiarTrasElegir: true});
buscador.addEventListener("producto-seleccionado", ({detail: producto}) => {
    informar();
    if (!(producto.precio > 0 && producto.precio <= maxSubtotalLinea)) {
        informar("Este producto requiere un precio válido en el catálogo. Elige otro producto o pide que corrijan el precio.");
        return;
    }
    if (lineas.has(producto.id)) {
        const {cantidad} = lineas.get(producto.id);
        if (cantidad.validity.valid && Number(cantidad.value) < Number(cantidad.max)) cantidad.value = Number(cantidad.value) + 1;
        else {
            if (cantidad.validity.valid) mostrarErrorCampo(cantidad, `Puedes agregar hasta ${cantidad.max} unidades.`);
            else validarNumero(cantidad, true);
            cantidad.focus();
            return;
        }
        validarNumero(cantidad);
        actualizarTotales();
        return;
    }
    if (lineas.size >= maxLineas) {
        informar(`Puedes agregar hasta ${maxLineas} productos.`);
        return;
    }
    const fila = document.createElement("li");
    fila.className = "cotizacion-linea";
    const detalle = document.createElement("div");
    const nombre = document.createElement("strong");
    nombre.textContent = producto.nombre;
    const precio = document.createElement("small");
    precio.className = "text-body-secondary";
    precio.textContent = `${PRECIO.format(producto.precio)} c/u`;
    detalle.append(nombre, precio);
    const cantidad = document.createElement("input");
    cantidad.id = `cotizacion-cantidad-${producto.id}`;
    cantidad.dataset.validarNumero = "";
    cantidad.type = "number";
    cantidad.className = "form-control form-control-sm";
    cantidad.min = "1";
    cantidad.max = String(Math.min(maxCantidad, Math.floor(maxSubtotalLinea / producto.precio)));
    cantidad.step = "1";
    cantidad.required = true;
    cantidad.value = "1";
    cantidad.setAttribute("aria-label", `Cantidad de ${producto.nombre}`);
    const importe = document.createElement("span");
    importe.className = "cotizacion-importe";
    const subtotal = document.createElement("div");
    const etiquetaSubtotal = document.createElement("small");
    etiquetaSubtotal.textContent = "Subtotal";
    subtotal.append(etiquetaSubtotal, importe);
    const controles = document.createElement("div");
    const etiquetaCantidad = document.createElement("label");
    etiquetaCantidad.htmlFor = cantidad.id;
    etiquetaCantidad.className = "small";
    etiquetaCantidad.textContent = "Cantidad";
    const quitar = document.createElement("button");
    quitar.type = "button";
    quitar.className = "btn btn-outline-secondary btn-sm";
    quitar.textContent = "Quitar";
    quitar.setAttribute("aria-label", `Quitar ${producto.nombre}`);
    quitar.addEventListener("click", () => {
        lineas.delete(producto.id);
        fila.remove();
        actualizarTotales();
        buscador.querySelector("[data-consulta]").focus();
    });
    cantidad.addEventListener("input", actualizarTotales);
    controles.append(etiquetaCantidad, cantidad);
    fila.append(detalle, controles, subtotal, quitar);
    lista.append(fila);
    lineas.set(producto.id, {producto, cantidad, importe});
    actualizarTotales();
});
descuento?.addEventListener("input", actualizarTotales);

cliente.addEventListener("input", () => {
    mostrarErrorCampo(cliente, cliente.value && !cliente.value.trim() ? "Escribe el nombre del cliente." : "");
    clienteId = null;
    resultadosCliente.replaceChildren();
    resultadosCliente.hidden = true;
    estadoCliente.textContent = "";
    busquedaCliente?.abort();
});

buscarCliente.addEventListener("click", async () => {
    const consulta = cliente.value.trim();
    if (consulta.length < 2 || consulta.length > 100) {
        estadoCliente.textContent = "Escribe entre 2 y 100 caracteres para buscar.";
        return;
    }
    busquedaCliente?.abort();
    const peticion = new AbortController();
    busquedaCliente = peticion;
    const destino = new URL(formulario.dataset.clienteUrl, location.origin);
    destino.searchParams.set("q", consulta);
    resultadosCliente.hidden = true;
    estadoCliente.textContent = "Buscando clientes…";
    try {
        const respuesta = await fetch(destino, {
            headers: {"X-Stockex-Account": cuenta}, signal: peticion.signal,
            cache: "no-store", redirect: "error",
        });
        if (!respuesta.ok) throw new Error();
        const datos = await respuesta.json();
        if (peticion.signal.aborted) return;
        resultadosCliente.replaceChildren(...datos.clientes.map(ficha => {
            const elemento = document.createElement("li");
            const opcion = document.createElement("button");
            opcion.type = "button";
            opcion.className = "btn btn-sm btn-outline-secondary mt-1 text-break";
            opcion.textContent = ficha.rut ? `${ficha.nombre} · ${ficha.rut}` : ficha.nombre;
            opcion.addEventListener("click", () => {
                clienteId = ficha.id;
                cliente.value = ficha.nombre;
                resultadosCliente.hidden = true;
                estadoCliente.textContent = `Cliente seleccionado: ${ficha.nombre}`;
                cliente.focus();
            });
            elemento.append(opcion);
            return elemento;
        }));
        resultadosCliente.hidden = datos.clientes.length === 0;
        estadoCliente.textContent = datos.clientes.length ? "Selecciona la ficha del cliente." : "Sin coincidencias. Puedes usar el nombre escrito.";
    } catch {
        if (!peticion.signal.aborted) estadoCliente.textContent = "No se pudo completar la búsqueda. Vuelve a intentarlo.";
    }
});

async function retirarIntento() {
    await intentos.removeItem(almacen);
    pendiente = null;
}

async function guardar() {
    if (!pendiente || enviando) return;
    informar();
    enviando = true;
    actualizarEstado();
    try {
        await intentos.respaldar(almacen);
        const respuesta = await fetch(formulario.action, {
            method: "POST", redirect: "error", cache: "no-store",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": formulario.elements.csrfmiddlewaretoken.value,
                "X-Stockex-Account": cuenta,
                "X-Stockex-Cotizacion-Listado": "1",
                "Idempotency-Key": pendiente.clave,
            },
            body: pendiente.cuerpo,
        });
        const datos = await respuesta.json();
        if (datos.codigo === "sesion_web" || respuesta.status === 401) throw new Error("Sesión web vencida");
        if (respuesta.ok && datos.success === true && Number.isSafeInteger(datos.cotizacion_id)
            && datos.cotizacion_id > 0 && typeof datos.numero_cotizacion === "string"
            && Number.isSafeInteger(datos.total) && datos.total >= 0) {
            await retirarIntento();
            formulario.reset();
            cliente.dispatchEvent(new Event("input"));
            lineas.clear();
            lista.replaceChildren();
            actualizarTotales();
            if (datos.listado) {
                location.assign(datos.listado);
                return;
            }
            confirmacion.textContent = `Cotización ${datos.numero_cotizacion} guardada por ${PRECIO.format(datos.total)}.`;
            confirmacion.hidden = false;
            confirmacion.focus();
        } else if ([400, 403, 409, 413, 415].includes(respuesta.status) && typeof datos.error === "string") {
            await retirarIntento();
            informar(lineas.size ? datos.error : `${datos.error} Vuelve a ingresar la cotización.`);
        } else {
            informar("El resultado está por verificar. Usa Recuperar cotización para consultar el mismo envío.");
        }
    } catch {
        informar("No se recibió confirmación. Usa Recuperar cotización para continuar.");
    } finally {
        enviando = false;
        actualizarEstado();
    }
}

recuperar.addEventListener("click", guardar);
formulario.addEventListener("submit", event => {
    event.preventDefault();
    if (pendiente || enviando) return;
    if (!validarVencimiento(vencimiento, true)) {
        vencimiento.focus();
        return;
    }
    if (!cliente.value.trim() || cliente.value.includes("\0")) {
        mostrarErrorCampo(cliente, "Escribe el nombre del cliente.");
        cliente.focus();
        return;
    }
    confirmacion.hidden = true;
    if (!lineas.size) {
        informar("Agrega al menos un producto.");
        return;
    }
    const datos = Object.fromEntries(new FormData(formulario));
    delete datos.csrfmiddlewaretoken;
    datos.cliente_id = clienteId;
    datos.items = [...lineas].map(([producto_id, {cantidad}]) => ({producto_id, cantidad: Number(cantidad.value)}));
    try {
        const intento = {clave: uuidV4(), cuerpo: JSON.stringify(datos)};
        intentos.setItem(almacen, JSON.stringify(intento));
        pendiente = intento;
    } catch {
        informar("El navegador no pudo guardar la clave de recuperación.");
        return;
    }
    guardar();
});
formulario.addEventListener("invalid", evento => {
    const seccion = evento.target.closest("details");
    if (seccion) seccion.open = true;
}, true);
cliente.addEventListener("invalid", () => mostrarErrorCampo(cliente, "Escribe el nombre del cliente."));

enviando = true;
actualizarEstado();
try {
    await intentos.cargar(almacen);
    pendiente = JSON.parse(intentos.getItem(almacen));
} catch {
    informar("No se pudo recuperar el último intento de esta pestaña.");
}
enviando = false;
actualizarEstado();
