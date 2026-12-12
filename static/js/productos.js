import {buscarProductos, obtenerCatalogo, PRECIO} from "./buscador-productos.js";
import {resolverEnCatalogo} from "./codigos-productos.js";
import {montarLector, resultadoCatalogo} from "./lector-codigos.js";

const raiz = document.querySelector("[data-catalogo-tabla]");
const consulta = document.getElementById("productos-consulta");
const categoria = document.getElementById("productos-categoria");
const estado = document.getElementById("productos-estado");
const reintentar = document.getElementById("productos-reintentar");
const tabla = document.getElementById("productos-tabla");
const filas = document.getElementById("productos-filas");
const paginacion = document.getElementById("productos-paginacion");
const anterior = document.getElementById("productos-anterior");
const siguiente = document.getElementById("productos-siguiente");
const paginaVisible = document.getElementById("productos-pagina");
const porPagina = 30;
let indice = [], resultados = [], pagina = 1, codigos, etag, solicitud;

function filaProducto(producto) {
    const fila = document.createElement("tr");
    const nombre = document.createElement("th");
    nombre.scope = "row";
    const enlace = document.createElement("a");
    enlace.href = raiz.dataset.detalle.replace(/0\/$/, `${producto.id}/`);
    enlace.textContent = producto.nombre;
    nombre.append(enlace);
    fila.append(nombre, ...[producto.sku || "—", producto.categoria || "—", PRECIO.format(producto.precio)]
        .map((valor, i) => {
            const celda = document.createElement("td");
            celda.textContent = valor;
            if (i === 2) celda.className = "productos-precio";
            return celda;
        }));
    return fila;
}

function pintarTabla() {
    const paginas = Math.ceil(resultados.length / porPagina);
    const inicio = (pagina - 1) * porPagina;
    filas.replaceChildren(...resultados.slice(inicio, inicio + porPagina).map(filaProducto));
    tabla.hidden = !resultados.length;
    paginacion.hidden = paginas < 2;
    anterior.disabled = pagina <= 1;
    siguiente.disabled = pagina >= paginas;
    paginaVisible.textContent = `Página ${pagina} de ${paginas}`;
    estado.textContent = !indice.length ? "No hay productos activos."
        : !resultados.length ? "No hay coincidencias para esta búsqueda."
            : `${resultados.length} ${resultados.length === 1 ? "producto" : "productos"}`;
}

function filtrar() {
    const base = categoria.value ? indice.filter(({producto}) => producto.categoria === categoria.value) : indice;
    resultados = consulta.value.trim()
        ? buscarProductos(base, consulta.value, Infinity)
        : base.map(({producto}) => producto);
    pagina = 1;
    pintarTabla();
}

function cargar() {
    solicitud ??= cargarCatalogo().finally(() => { solicitud = null; });
    return solicitud;
}

async function cargarCatalogo() {
    raiz.setAttribute("aria-busy", "true");
    reintentar.hidden = true;
    estado.textContent = "Cargando catálogo…";
    try {
        const catalogo = await obtenerCatalogo(raiz.dataset.catalogo, {etag});
        if (!catalogo) {
            pintarTabla();
            return;
        }
        ({indice, codigos, etag} = catalogo);
        const categorias = new Set(indice.map(({producto}) => producto.categoria).filter(Boolean));
        const filtro = categoria.value;
        categoria.options.length = 1;
        [...categorias].sort((a, b) => a.localeCompare(b, "es")).forEach(nombre => {
            categoria.add(new Option(nombre, nombre));
        });
        categoria.value = categorias.has(filtro) ? filtro : "";
        consulta.disabled = categoria.disabled = false;
        filtrar();
    } catch {
        estado.textContent = "No se pudo cargar el catálogo. Comprueba la conexión o la sesión.";
        reintentar.hidden = false;
    } finally {
        raiz.removeAttribute("aria-busy");
    }
}

consulta.addEventListener("input", filtrar);
categoria.addEventListener("change", filtrar);
consulta.addEventListener("keydown", evento => {
    if (evento.isComposing || !consulta.value.trim() || !resultados.length) return;
    if (evento.key === "Enter" || evento.key === "ArrowDown") {
        evento.preventDefault();
        const primeraFila = filas.querySelector("a");
        if (evento.key === "Enter" &&
            (resultados.length === 1 || resultados[0].sku?.toLowerCase() === consulta.value.trim().toLowerCase())) {
            primeraFila?.click();
        } else {
            primeraFila?.focus();
        }
    }
});
for (const [boton, desplazamiento] of [[anterior, -1], [siguiente, 1]]) {
    boton.addEventListener("click", () => {
        pagina += desplazamiento;
        pintarTabla();
        filas.querySelector("a")?.focus();
    });
}
reintentar.addEventListener("click", cargar);
const resolverCodigo = resolverEnCatalogo(lectura => codigos?.(lectura) ?? {estado: "ausente"}, cargar);
montarLector(raiz.querySelector("[data-lector]"), {
    manual: consulta,
    async resolver(lectura, signal) {
        const resultado = await resolverCodigo(lectura);
        if (signal.aborted || resultado.estado !== "encontrado") return resultadoCatalogo(resultado, lectura);
        consulta.value = lectura.codigo;
        categoria.value = "";
        resultados = [resultado.producto];
        pagina = 1;
        pintarTabla();
        return {ok: true, mensaje: `Producto encontrado. ${resultado.producto.nombre}.`};
    },
});
cargar();
