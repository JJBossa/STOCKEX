const LIMITE = 12;
const LIMITE_SIMILARES = 6;
const INTERVALO = 60_000;
export const PRECIO = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});

function normalizar(texto) {
    return texto.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim().replace(/\s+/g, " ");
}

function indexarNombre(nombre) {
    return Array.from(nombre.matchAll(/[\p{L}\p{M}\p{N}]+/gu), coincidencia => ({
        texto: normalizar(coincidencia[0]),
        inicio: coincidencia.index,
        fin: coincidencia.index + coincidencia[0].length,
    }));
}

export function indexarProductos(productos) {
    return productos.map(producto => {
        const palabras = indexarNombre(producto.nombre);
        const nombreSeparado = palabras.map(({texto}) => texto).join(" ");
        return {
            producto, palabras, nombreSeparado, nombreCompacto: nombreSeparado.replaceAll(" ", ""),
            sku: normalizar(producto.sku ?? ""),
            codigo: normalizar(producto.codigo_barras ?? ""),
            nombre: normalizar(producto.nombre),
            categoria: normalizar(producto.categoria ?? ""),
        };
    }).sort((a, b) => {
        for (const campo of ["nombre", "sku"]) {
            if (a[campo] !== b[campo]) return a[campo] < b[campo] ? -1 : 1;
        }
        return a.producto.id - b.producto.id;
    });
}

export function buscarProductos(indice, consulta, limite = LIMITE) {
    const texto = normalizar(consulta);
    if (!texto) return [];
    const palabras = texto.split(" ");
    const separado = texto.replace(/[^\p{L}\p{N}]+/gu, " ").trim();
    const compacto = separado.replaceAll(" ", "");
    const grupos = [[], [], [], [], []];
    for (const {producto, sku, codigo, nombre, categoria, nombreSeparado, nombreCompacto} of indice) {
        const campos = [sku, codigo, nombre, categoria];
        let rango;
        if (sku === texto || codigo === texto) rango = 0;
        else if (nombre === texto || (compacto && nombreCompacto === compacto)) rango = 1;
        else if (campos.some(campo => campo.startsWith(texto))
            || (compacto && nombreCompacto.startsWith(compacto))) rango = 2;
        else if (separado && nombreSeparado.includes(` ${separado}`)) rango = 3;
        else if ((compacto.length >= 4 && nombreCompacto.includes(compacto))
            || palabras.every(palabra => campos.some(campo => campo.includes(palabra)))) rango = 4;
        else continue;
        if (grupos[rango].length < limite) grupos[rango].push(producto);
    }
    return grupos.flat().slice(0, limite);
}

// Distancia Damerau-Levenshtein restringida (Optimal String Alignment).
function distanciaAcotada(consulta, palabra, limite, filas) {
    let [previa, anterior, actual] = filas;
    for (let j = 0; j <= palabra.length; j++) anterior[j] = j;
    for (let i = 1; i <= consulta.length; i++) {
        actual[0] = i;
        let menor = i;
        for (let j = 1; j <= palabra.length; j++) {
            actual[j] = Math.min(
                anterior[j] + 1,
                actual[j - 1] + 1,
                anterior[j - 1] + Number(consulta[i - 1] !== palabra[j - 1]),
            );
            if (i > 1 && j > 1 && consulta[i - 1] === palabra[j - 2] && consulta[i - 2] === palabra[j - 1]) {
                actual[j] = Math.min(actual[j], previa[j - 2] + 1);
            }
            menor = Math.min(menor, actual[j]);
        }
        if (menor > limite) return limite + 1;
        [previa, anterior, actual] = [anterior, actual, previa];
    }
    return anterior[palabra.length];
}

function mejorFragmento(palabras, consulta, limite, medir) {
    let mejor = null;
    for (let i = 0; i < palabras.length; i++) {
        let fragmento = "";
        for (let j = i; j < palabras.length; j++) {
            const palabra = palabras[j];
            if (!/^\p{L}+$/u.test(palabra.texto)) break;
            fragmento += palabra.texto;
            const diferencia = fragmento.length - consulta.length;
            if (diferencia > limite) break;
            if (diferencia < -limite) continue;
            const distancia = medir(fragmento);
            if (distancia <= limite && (!mejor || distancia < mejor.distancia)) {
                mejor = {distancia, posicion: i, inicio: palabras[i].inicio, fin: palabra.fin};
            }
        }
    }
    return mejor;
}

export function buscarConSugerencia(indice, consulta, limite = LIMITE) {
    const resultados = buscarProductos(indice, consulta, limite);
    if (resultados.length) return {resultados, sugerencia: ""};
    const texto = normalizar(consulta);
    if (!/^\p{L}+(?:[\s\p{Pd}]+\p{L}+)*$/u.test(texto)) return {resultados, sugerencia: ""};
    const compacto = texto.replace(/[\s\p{Pd}]/gu, "");
    if (compacto.length < 4 || compacto.length > 40) return {resultados, sugerencia: ""};

    const maxEdiciones = compacto.length < 7 ? 1 : 2;
    const filas = Array.from({length: 3}, () => new Uint8Array(compacto.length + maxEdiciones + 1));
    const distancias = new Map();
    function medir(fragmento) {
        if (!distancias.has(fragmento)) distancias.set(fragmento, distanciaAcotada(compacto, fragmento, maxEdiciones, filas));
        return distancias.get(fragmento);
    }

    const similares = [];
    let mejorDistancia = maxEdiciones;
    for (const {palabras, producto} of indice) {
        const fragmento = mejorFragmento(palabras, compacto, mejorDistancia, medir);
        if (!fragmento) continue;
        if (fragmento.distancia < mejorDistancia) {
            similares.length = 0;
            mejorDistancia = fragmento.distancia;
        }
        similares.push({producto, ...fragmento});
    }
    similares.sort((a, b) => a.posicion - b.posicion);
    const mejor = similares[0];
    return {
        resultados: similares.slice(0, Math.min(limite, LIMITE_SIMILARES)).map(({producto}) => producto),
        sugerencia: mejor ? mejor.producto.nombre.slice(mejor.inicio, mejor.fin).toLowerCase() : "",
    };
}

export function mostrarSugerencia(boton, sugerencia) {
    boton.hidden = !sugerencia;
    boton.textContent = sugerencia ? `¿Quizás quisiste decir ${sugerencia}?` : "";
}

export function mensajeSinProductos(consulta) {
    return `No encontramos productos con “${consulta.trim()}”`;
}

export async function obtenerCatalogo(url, {etag, signal} = {}) {
    const respuesta = await fetch(url, {
        cache: "no-store",
        credentials: "same-origin",
        redirect: "error",
        headers: etag ? {"If-None-Match": etag} : {},
        signal,
    });
    if (respuesta.status === 304 && etag) return null;
    if (!respuesta.ok) throw new Error("Catálogo no disponible");
    const datos = await respuesta.json();
    return {indice: indexarProductos(datos.productos), etag: respuesta.headers.get("ETag")};
}

export function montarBuscador(raiz, {enlaceDetalle = true, limpiarTrasElegir = false} = {}) {
    const entrada = raiz.querySelector("[data-consulta]");
    const lista = raiz.querySelector("[data-resultados]");
    const estado = raiz.querySelector("[data-estado]");
    const reintentar = raiz.querySelector("[data-reintentar]");
    const botonSugerencia = raiz.querySelector("[data-sugerencia-productos]");
    const similares = raiz.querySelector("[data-productos-similares]");
    const seleccion = enlaceDetalle ? raiz.querySelector("[data-seleccion]") : null;
    const rutaDetalle = raiz.closest("[data-detalle-consulta]")?.dataset.detalleConsulta || raiz.dataset.detalle;
    let indice = null, etag = null, pendiente = null, solicitud, ultimoIntento = 0;
    let resultados = [], activo = -1;
    let sugerencia = "", seleccionExplicita = false;
    let abierto = entrada === document.activeElement && Boolean(entrada.value.trim());

    function mostrarLista() {
        lista.hidden = !abierto || resultados.length === 0;
        if (similares) {
            similares.hidden = lista.hidden || !sugerencia;
            lista.setAttribute("aria-label", sugerencia ? "Productos similares" : "Productos encontrados");
        }
        entrada.setAttribute("aria-expanded", String(!lista.hidden));
    }

    function cerrar() {
        abierto = false;
        marcar(-1);
        mostrarLista();
    }

    function marcar(posicion) {
        if (activo >= 0) {
            lista.children[activo].classList.remove("active");
            lista.children[activo].setAttribute("aria-selected", "false");
        }
        activo = posicion;
        if (activo < 0) {
            entrada.removeAttribute("aria-activedescendant");
            return;
        }
        const opcion = lista.children[activo];
        opcion.classList.add("active");
        opcion.setAttribute("aria-selected", "true");
        entrada.setAttribute("aria-activedescendant", opcion.id);
        opcion.scrollIntoView({block: "nearest"});
    }

    function renderizar() {
        if (!indice) return;
        if (botonSugerencia) {
            ({resultados, sugerencia} = buscarConSugerencia(indice, entrada.value));
            mostrarSugerencia(botonSugerencia, sugerencia);
        } else {
            resultados = buscarProductos(indice, entrada.value);
        }
        activo = -1;
        entrada.removeAttribute("aria-activedescendant");
        lista.replaceChildren(...resultados.map((producto, i) => {
            const opcion = document.createElement("li");
            opcion.id = `${lista.id}-${i}`;
            opcion.setAttribute("role", "option");
            opcion.setAttribute("aria-selected", "false");
            opcion.className = "list-group-item list-group-item-action py-1";
            opcion.dataset.posicion = i;
            const nombre = document.createElement("strong");
            nombre.textContent = producto.nombre;
            const detalles = document.createElement("small");
            detalles.className = "d-block";
            detalles.textContent = [
                producto.sku || "Sin SKU", producto.categoria || "Sin categoría", PRECIO.format(producto.precio),
                producto.codigo_barras,
            ].filter(Boolean).join(" · ");
            opcion.append(nombre, detalles);
            return opcion;
        }));
        mostrarLista();
        estado.textContent = !indice.length ? "No hay productos activos."
            : !entrada.value.trim() ? `Catálogo listo · ${indice.length} productos`
                : botonSugerencia && (sugerencia || !resultados.length) ? mensajeSinProductos(entrada.value)
                    : resultados.length === 1 ? "1 resultado visible"
                        : resultados.length ? `${resultados.length} resultados visibles` : "Sin resultados";
    }

    function elegir(producto, codigoObservado) {
        cerrar();
        sugerencia = "";
        seleccionExplicita = false;
        if (botonSugerencia) mostrarSugerencia(botonSugerencia, "");
        if (limpiarTrasElegir) {
            entrada.value = "";
            resultados = [];
            lista.replaceChildren();
        }
        if (seleccion && rutaDetalle) {
            seleccion.href = rutaDetalle.replace(/0\/$/, `${producto.id}/`);
            seleccion.textContent = `Ver ${producto.nombre}`;
            seleccion.hidden = false;
        }
        estado.textContent = `Seleccionado: ${producto.nombre}`;
        const detalle = codigoObservado ? {...producto, codigoObservado} : producto;
        return raiz.dispatchEvent(new CustomEvent("producto-seleccionado", {bubbles: true, cancelable: true, detail: detalle}));
    }

    function limpiarCatalogo() {
        indice = etag = null;
        resultados = [];
        sugerencia = "";
        seleccionExplicita = false;
        if (botonSugerencia) mostrarSugerencia(botonSugerencia, "");
        cerrar();
        lista.replaceChildren();
        if (seleccion) {
            seleccion.hidden = true;
            seleccion.textContent = "";
            seleccion.removeAttribute("href");
        }
    }

    function actualizar() {
        if (pendiente) return solicitud;
        ultimoIntento = Date.now();
        const control = new AbortController();
        pendiente = control;
        reintentar.hidden = true;
        raiz.setAttribute("aria-busy", "true");
        if (!indice) estado.textContent = "Cargando catálogo…";
        solicitud = cargar(control);
        return solicitud;
    }

    async function cargar(control) {
        try {
            const catalogo = await obtenerCatalogo(raiz.dataset.catalogo, {etag, signal: control.signal});
            if (control.signal.aborted || !catalogo) return;
            ({indice, etag} = catalogo);
            if (seleccion) seleccion.hidden = true;
            renderizar();
            raiz.dispatchEvent(new Event("catalogo-actualizado"));
        } catch (error) {
            if (!control.signal.aborted) {
                limpiarCatalogo();
                estado.textContent = "No se pudo cargar el catálogo. Comprueba la conexión o la sesión.";
                reintentar.hidden = false;
            }
        } finally {
            if (pendiente === control) {
                pendiente = null;
                raiz.removeAttribute("aria-busy");
            }
        }
    }

    entrada.addEventListener("input", () => {
        abierto = true;
        seleccionExplicita = false;
        if (seleccion) seleccion.hidden = true;
        renderizar();
    });
    botonSugerencia?.addEventListener("click", () => {
        entrada.value = sugerencia;
        abierto = true;
        seleccionExplicita = true;
        entrada.focus();
        renderizar();
    });
    entrada.addEventListener("blur", cerrar);
    entrada.addEventListener("keydown", evento => {
        if (evento.isComposing) return;
        if (evento.key === "Escape") {
            evento.preventDefault();
            cerrar();
        } else if (evento.key === "Enter") {
            evento.preventDefault();
            // Una sugerencia modifica la consulta; la elección del producto es otra acción.
            if (!evento.ctrlKey && !evento.altKey && !evento.shiftKey && !evento.metaKey
                && abierto && resultados.length && (activo >= 0 || !(sugerencia || seleccionExplicita))) {
                elegir(resultados[activo < 0 ? 0 : activo]);
            }
        } else if (["ArrowDown", "ArrowUp"].includes(evento.key) && resultados.length) {
            evento.preventDefault();
            abierto = true;
            mostrarLista();
            const siguiente = evento.key === "ArrowDown" ? activo + 1 : (activo < 0 ? -1 : activo - 1);
            marcar((siguiente + resultados.length) % resultados.length);
        }
    });
    lista.addEventListener("pointerdown", evento => evento.preventDefault());
    lista.addEventListener("click", evento => {
        const opcion = evento.target.closest("[data-posicion]");
        if (opcion) elegir(resultados[Number(opcion.dataset.posicion)]);
    });
    reintentar.addEventListener("click", () => {
        entrada.focus();
        abierto = true;
        actualizar();
    });
    const revalidar = () => {
        if (!document.hidden && Date.now() - ultimoIntento >= 10_000) actualizar();
    };
    window.addEventListener("focus", revalidar);
    document.addEventListener("visibilitychange", revalidar);
    window.addEventListener("pageshow", revalidar);
    window.addEventListener("pagehide", () => {
        pendiente?.abort();
        pendiente = null;
        raiz.removeAttribute("aria-busy");
        ultimoIntento = 0;
        entrada.value = "";
        limpiarCatalogo();
    });
    if (!raiz.closest("[data-revalidar-al-volver]")) window.setInterval(revalidar, INTERVALO);
    actualizar();
    return {
        actualizar,
        seleccionar: elegir,
        productoPorId: id => indice?.find(({producto}) => producto.id === id)?.producto,
    };
}

document.querySelectorAll("[data-buscador-productos]").forEach(raiz => {
    if (!raiz.closest("[data-buscador-manual]")) montarBuscador(raiz);
});
