import {montarBuscador, PRECIO} from "./buscador-productos.js";
import {uuidV4} from "./solicitud-financiera.js";

const formulario = document.getElementById("cotizacion-formulario");
const campos = document.getElementById("cotizacion-campos");
const error = document.getElementById("cotizacion-error");
const confirmacion = document.getElementById("cotizacion-confirmacion");
const recuperacion = document.getElementById("cotizacion-recuperacion");
const recuperar = document.getElementById("cotizacion-recuperar");
const lista = document.getElementById("cotizacion-items");
const cliente = document.getElementById("cotizacion-cliente");
const estadoCliente = document.getElementById("cotizacion-estado-cliente");
const resultadosCliente = document.getElementById("cotizacion-resultados-cliente");
const buscarCliente = document.getElementById("cotizacion-buscar-cliente");
const descuento = document.getElementById("cotizacion-descuento");
const buscador = formulario.querySelector("[data-buscador-productos]");
const maxCantidad = Number(formulario.dataset.maxCantidad);
const maxLineas = Number(formulario.dataset.maxLineas);
const cuenta = formulario.dataset.cuenta;
const almacen = `stockex:cotizacion:${cuenta}`;
const lineas = new Map();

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
}

function actualizarTotales() {
    let subtotal = 0;
    for (const linea of lineas.values()) {
        const importe = (Number(linea.cantidad.value) || 0) * linea.producto.precio;
        linea.importe.textContent = PRECIO.format(importe);
        subtotal += importe;
    }
    if (descuento) descuento.max = String(subtotal);
    document.getElementById("cotizacion-subtotal").textContent = PRECIO.format(subtotal);
    document.getElementById("cotizacion-total").textContent = PRECIO.format(subtotal - (Number(descuento?.value) || 0));
    document.getElementById("cotizacion-sin-productos").hidden = lineas.size > 0;
}

montarBuscador(buscador, {enlaceDetalle: false, limpiarTrasElegir: true});
buscador.addEventListener("producto-seleccionado", ({detail: producto}) => {
    informar();
    if (lineas.has(producto.id)) {
        const {cantidad} = lineas.get(producto.id);
        if (Number(cantidad.value) < maxCantidad) cantidad.value = Number(cantidad.value) + 1;
        actualizarTotales();
        return;
    }
    if (lineas.size >= maxLineas) {
        informar(`Puedes agregar hasta ${maxLineas} productos.`);
        return;
    }
    const fila = document.createElement("li");
    fila.className = "d-flex flex-wrap align-items-center gap-2 border-bottom py-2";
    const nombre = document.createElement("span");
    nombre.className = "flex-grow-1 text-break";
    nombre.textContent = `${producto.nombre} · ${PRECIO.format(producto.precio)} c/u`;
    const cantidad = document.createElement("input");
    cantidad.type = "number";
    cantidad.className = "form-control form-control-sm w-auto";
    cantidad.style.maxWidth = "6em";
    cantidad.min = "1";
    cantidad.max = String(maxCantidad);
    cantidad.step = "1";
    cantidad.required = true;
    cantidad.value = "1";
    cantidad.setAttribute("aria-label", `Cantidad de ${producto.nombre}`);
    const importe = document.createElement("span");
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
    fila.append(nombre, cantidad, importe, quitar);
    lista.append(fila);
    lineas.set(producto.id, {producto, cantidad, importe});
    actualizarTotales();
});
descuento?.addEventListener("input", actualizarTotales);

cliente.addEventListener("input", () => {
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

function retirarIntento() {
    sessionStorage.removeItem(almacen);
    pendiente = null;
}

async function guardar() {
    if (!pendiente || enviando) return;
    informar();
    enviando = true;
    actualizarEstado();
    try {
        const respuesta = await fetch(formulario.action, {
            method: "POST", redirect: "error", cache: "no-store",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": formulario.elements.csrfmiddlewaretoken.value,
                "X-Stockex-Account": cuenta,
                "Idempotency-Key": pendiente.clave,
            },
            body: pendiente.cuerpo,
        });
        const datos = await respuesta.json();
        if (respuesta.ok && datos.success === true && Number.isSafeInteger(datos.cotizacion_id)
            && datos.cotizacion_id > 0 && typeof datos.numero_cotizacion === "string"
            && Number.isSafeInteger(datos.total) && datos.total >= 0) {
            retirarIntento();
            if (datos.detalle) {
                location.assign(formulario.dataset.detalle.replace(/0\/$/, `${datos.cotizacion_id}/`));
                return;
            }
            formulario.reset();
            cliente.dispatchEvent(new Event("input"));
            lineas.clear();
            lista.replaceChildren();
            actualizarTotales();
            confirmacion.textContent = `Cotización ${datos.numero_cotizacion} guardada por ${PRECIO.format(datos.total)}.`;
            confirmacion.hidden = false;
            confirmacion.focus();
        } else if ([400, 403, 409, 413, 415].includes(respuesta.status) && typeof datos.error === "string") {
            retirarIntento();
            informar(lineas.size ? datos.error : `${datos.error} Vuelve a ingresar la cotización.`);
        } else {
            informar(datos.error || "No se confirmó la cotización. Usa Recuperar cotización.");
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
        sessionStorage.setItem(almacen, JSON.stringify(intento));
        pendiente = intento;
    } catch {
        informar("El navegador no pudo guardar la clave de recuperación.");
        return;
    }
    guardar();
});

try {
    pendiente = JSON.parse(sessionStorage.getItem(almacen));
} catch {
    informar("No se pudo recuperar el último intento de esta pestaña.");
}
actualizarEstado();
