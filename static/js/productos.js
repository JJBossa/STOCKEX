import {
    buscarConSugerencia, mensajeSinProductos, mostrarSugerencia, obtenerCatalogo, PRECIO,
} from "./buscador-productos.js?v=stk10i1-busqueda";
import {resolverCodigo} from "./codigos-productos.js";
import {montarLector, resultadoCatalogo} from "./lector-codigos.js";

const raiz = document.querySelector("[data-catalogo-tabla]");
const consulta = document.getElementById("productos-consulta");
const categoria = document.getElementById("productos-categoria");
const estado = document.getElementById("productos-estado");
const reintentar = document.getElementById("productos-reintentar");
const tabla = document.getElementById("productos-tabla");
const filas = document.getElementById("productos-filas");
const botonSugerencia = document.getElementById("productos-sugerencia");
const similares = document.getElementById("productos-similares");
const paginacion = document.getElementById("productos-paginacion");
const anterior = document.getElementById("productos-anterior");
const siguiente = document.getElementById("productos-siguiente");
const paginaVisible = document.getElementById("productos-pagina");
const filtroCodigo = document.getElementById("productos-filtro-codigo");
const conteoCodigo = document.getElementById("productos-conteo-codigos");
const agregar = raiz.querySelector("[data-agregar-producto]");
const listado = new URL(raiz.dataset.listado, location.href);
const porPagina = 30;
let indice = [], resultados = [], sugerencia = "", etag, solicitud, demoraUrl;
let pagina = Number(listado.searchParams.get("pagina")) || 1;
let contextoInicial = listado.searchParams;

function parametrosListado() {
    const parametros = new URLSearchParams();
    if (consulta.value.trim()) parametros.set("q", consulta.value);
    if (categoria.value) parametros.set("categoria", categoria.value);
    if (filtroCodigo?.value) parametros.set("codigo", filtroCodigo.value);
    if (pagina > 1) parametros.set("pagina", pagina);
    return parametros;
}

function guardarUrl() {
    clearTimeout(demoraUrl);
    const url = new URL(listado.pathname, location.href);
    url.search = parametrosListado();
    if (url.search !== location.search) history.replaceState(history.state, "", url);
}

function filaProducto(producto, parametros) {
    const fila = document.createElement("tr");
    fila.id = `productos-fila-${producto.id}`;
    const nombre = document.createElement("th");
    nombre.scope = "row";
    const ruta = producto.activo === false ? raiz.dataset.edicion : raiz.dataset.detalle;
    if (ruta) {
        const enlace = document.createElement("a");
        const contexto = new URLSearchParams(parametros);
        contexto.set("fila", producto.id);
        enlace.href = `${ruta.replace(/0\/$/, `${producto.id}/`)}?${contexto}`;
        enlace.textContent = producto.nombre;
        nombre.append(enlace);
    } else nombre.textContent = producto.nombre;
    if (producto.activo === false) {
        const inactivo = document.createElement("small");
        inactivo.className = "d-block text-body-secondary";
        inactivo.textContent = "Inactivo";
        nombre.append(inactivo);
    }
    const codigo = producto.codigo_barras || (filtroCodigo ? "Pendiente" : "—");
    fila.append(nombre, ...[producto.sku || "—", codigo, producto.categoria || "—", PRECIO.format(producto.precio)]
        .map((valor, i) => {
            const celda = document.createElement("td");
            celda.textContent = valor;
            if (i === 3) celda.className = "productos-precio";
            if (i === 1 && !producto.codigo_barras) celda.className = "text-body-secondary";
            return celda;
        }));
    return fila;
}

function pintarTabla() {
    const paginas = Math.max(1, Math.ceil(resultados.length / porPagina));
    pagina = Math.min(pagina, paginas);
    const inicio = (pagina - 1) * porPagina;
    const parametros = parametrosListado();
    filas.replaceChildren(...resultados.slice(inicio, inicio + porPagina)
        .map(producto => filaProducto(producto, parametros)));
    if (agregar) {
        const url = new URL(agregar.href);
        url.search = parametros;
        agregar.href = url.pathname + url.search;
    }
    tabla.hidden = !resultados.length;
    paginacion.hidden = paginas < 2;
    anterior.disabled = pagina <= 1;
    siguiente.disabled = pagina >= paginas;
    paginaVisible.textContent = `Página ${pagina} de ${paginas}`;
    mostrarSugerencia(botonSugerencia, sugerencia);
    similares.hidden = !sugerencia;
    estado.textContent = !indice.length ? (filtroCodigo ? "No hay productos." : "No hay productos activos.")
        : consulta.value.trim() && (sugerencia || !resultados.length) ? mensajeSinProductos(consulta.value)
            : !resultados.length ? "No hay coincidencias para esta búsqueda."
                : `${resultados.length} ${resultados.length === 1 ? "producto" : "productos"}`;
}

function filtrar() {
    const registro = filtroCodigo?.value;
    const base = indice.filter(({producto}) => (!categoria.value || producto.categoria === categoria.value)
        && (!registro || Boolean(producto.codigo_barras) === (registro === "con")));
    if (consulta.value.trim()) {
        ({resultados, sugerencia} = buscarConSugerencia(base, consulta.value, Infinity));
    } else {
        resultados = base.map(({producto}) => producto);
        sugerencia = "";
    }
    pintarTabla();
}

function cambiarFiltros(evento) {
    pagina = 1;
    filtrar();
    if (evento.type === "input") {
        clearTimeout(demoraUrl);
        demoraUrl = setTimeout(guardarUrl, 350);
    } else {
        guardarUrl();
    }
}

function cargar() {
    solicitud ??= cargarCatalogo().finally(() => { solicitud = null; });
    return solicitud;
}

async function cargarCatalogo() {
    raiz.setAttribute("aria-busy", "true");
    reintentar.hidden = true;
    estado.textContent = "Cargando catálogo…";
    if (conteoCodigo) conteoCodigo.textContent = "";
    try {
        const catalogo = await obtenerCatalogo(raiz.dataset.catalogo, {etag});
        if (catalogo) ({indice, etag} = catalogo);
        const categorias = new Set(indice.map(({producto}) => producto.categoria).filter(Boolean));
        let filtro = categoria.value;
        let fila;
        if (contextoInicial) {
            filtro = contextoInicial.get("categoria") || "";
            consulta.value = contextoInicial.get("q") || "";
            if (filtroCodigo) filtroCodigo.value = contextoInicial.get("codigo") || "";
            fila = contextoInicial.get("fila");
            contextoInicial = null;
        }
        if (filtro) categorias.add(filtro);
        categoria.options.length = 1;
        [...categorias].sort((a, b) => a.localeCompare(b, "es")).forEach(nombre => {
            categoria.add(new Option(nombre, nombre));
        });
        categoria.value = filtro;
        consulta.disabled = categoria.disabled = false;
        if (filtroCodigo) {
            const conCodigo = indice.filter(({producto}) => producto.codigo_barras).length;
            conteoCodigo.textContent = `Total: ${indice.length} · Con código: ${conCodigo} · Sin código: ${indice.length - conCodigo}`;
            filtroCodigo.disabled = false;
        }
        if (catalogo) filtrar();
        else pintarTabla();
        guardarUrl();
        if (fila && !tabla.hidden) {
            (document.getElementById(`productos-fila-${fila}`) || tabla).scrollIntoView({block: "nearest"});
        }
    } catch {
        estado.textContent = "No se pudo cargar el catálogo. Comprueba la conexión o la sesión.";
        reintentar.hidden = false;
        mostrarSugerencia(botonSugerencia, "");
        similares.hidden = true;
        tabla.hidden = paginacion.hidden = true;
        consulta.disabled = categoria.disabled = true;
        if (filtroCodigo) filtroCodigo.disabled = true;
    } finally {
        raiz.removeAttribute("aria-busy");
    }
}

consulta.addEventListener("input", cambiarFiltros);
consulta.addEventListener("change", guardarUrl);
categoria.addEventListener("change", cambiarFiltros);
filtroCodigo?.addEventListener("change", cambiarFiltros);
botonSugerencia.addEventListener("click", evento => {
    consulta.value = sugerencia;
    consulta.focus();
    cambiarFiltros(evento);
});
raiz.addEventListener("click", evento => {
    const enlace = evento.target.closest("a");
    if (enlace && !consulta.disabled && (enlace === agregar || filas.contains(enlace))) guardarUrl();
});
consulta.addEventListener("keydown", evento => {
    if (evento.isComposing || !consulta.value.trim() || !resultados.length) return;
    if (evento.key === "Enter" || evento.key === "ArrowDown") {
        evento.preventDefault();
        const primeraFila = filas.querySelector("a");
        if (evento.key === "Enter" && !sugerencia &&
            (resultados.length === 1 || [resultados[0].sku, resultados[0].codigo_barras]
                .some(valor => valor?.toLowerCase() === consulta.value.trim().toLowerCase()))) {
            primeraFila?.click();
        } else if (evento.key === "ArrowDown" || !sugerencia) {
            primeraFila?.focus();
        }
    }
});
for (const [boton, desplazamiento] of [[anterior, -1], [siguiente, 1]]) {
    boton.addEventListener("click", () => {
        pagina += desplazamiento;
        pintarTabla();
        guardarUrl();
        filas.querySelector("a")?.focus();
    });
}
reintentar.addEventListener("click", cargar);
window.addEventListener("pageshow", evento => {
    if (evento.persisted) window.addEventListener("stockex:sesion-validada", cargar, {once: true});
});
montarLector(raiz.querySelector("[data-lector]"), {
    manual: consulta,
    async resolver(lectura, signal) {
        const resultado = await resolverCodigo(raiz.dataset.resolverCodigo, lectura, signal);
        if (signal.aborted || resultado.estado !== "encontrado") return resultadoCatalogo(resultado, lectura);
        consulta.value = lectura.codigo;
        categoria.value = "";
        if (filtroCodigo) filtroCodigo.value = "";
        resultados = [resultado.producto];
        sugerencia = "";
        pagina = 1;
        pintarTabla();
        guardarUrl();
        return {ok: true, mensaje: `Producto encontrado. ${resultado.producto.nombre}.`};
    },
});
cargar();
