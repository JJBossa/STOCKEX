const stockexConsultarOperacion = (() => {
    const dialogo = document.getElementById("stockex-consulta-operativa");
    const contenido = dialogo.querySelector("[data-consulta-contenido]");
    const estado = dialogo.querySelector("[data-consulta-estado]");
    const reintentarLectura = dialogo.querySelector("[data-consulta-reintentar-lectura]");
    const abrir = dialogo.querySelector("[data-consulta-abrir]");
    const etiquetas = new Set("article b blockquote br caption code dd div dl dt em h1 h2 h3 h4 h5 h6 hr li ol p pre section small span strong table tbody td th thead time tr ul".split(" "));
    const omitir = "audio, base, button, dialog, embed, form, iframe, input, link, math, meta, noscript, object, script, select, style, svg, template, textarea, video, [hidden]";
    // Estas son vistas GET de lectura. El resto de los enlaces sólo se muestra como texto.
    const rutas = [
        /^\/(?:dashboard\/|dashboard-usuario\/|notificaciones\/|caja\/|cotizaciones\/|fiados\/|cuentas-cobrar\/|compras\/|productos\/)?$/,
        /^\/notificaciones\/\d+\/ver\/$/,
        /^\/ayuda\/(?:(?:mesa|mis-reportes)\/(?:[0-9a-f-]{36}\/)?)?$/i,
        /^\/(?:ventas\/(?:\d+\/)?|productos?\/\d+\/|cuentas-cobrar\/\d+\/|compras\/\d+\/|fiados\/gestion\/cuentas\/\d+\/)$/,
    ];
    let origen, destino, peticion, lecturaPendiente;

    function destinoLectura(href, base) {
        if (!href) return null;
        try {
            const url = new URL(href, base);
            if (url.origin === location.origin && url.protocol === location.protocol
                && !url.username && !url.password && rutas.some(ruta => ruta.test(url.pathname))) return url;
        } catch {}
        return null;
    }

    function copiar(nodo, base) {
        if (nodo.nodeType === Node.TEXT_NODE) return document.createTextNode(nodo.data);
        if (nodo.nodeType !== Node.ELEMENT_NODE) return null;
        if (nodo.matches(omitir) || nodo.namespaceURI !== "http://www.w3.org/1999/xhtml") return null;
        const nombre = nodo.localName;
        const url = nombre === "a" && destinoLectura(nodo.getAttribute("href"), base);
        const copia = url ? document.createElement("button")
            : etiquetas.has(nombre) ? document.createElement(nombre) : document.createDocumentFragment();
        if (url) {
            copia.type = "button";
            copia.className = "btn btn-link p-0 text-start";
            copia.addEventListener("click", evento => {
                evento.stopPropagation();
                consultar(url);
            });
        } else if (nombre === "table") copia.className = "table table-sm";
        for (const hijo of nodo.childNodes) {
            const limpio = copiar(hijo, base);
            if (limpio) copia.append(limpio);
        }
        return copia;
    }

    async function confirmarLectura(actual) {
        if (!lecturaPendiente) return;
        const confirmada = await stockexNotificaciones.marcar(lecturaPendiente);
        if (actual !== peticion || actual.signal.aborted || !dialogo.open) return;
        reintentarLectura.hidden = confirmada;
        estado.textContent = confirmada ? "" : "No se pudo confirmar la lectura de la notificación.";
    }

    reintentarLectura.addEventListener("click", () => confirmarLectura(peticion));

    async function consultar(url) {
        peticion?.abort();
        const actual = new AbortController();
        peticion = actual;
        destino = url;
        contenido.replaceChildren();
        lecturaPendiente = null;
        reintentarLectura.hidden = true;
        estado.textContent = "Cargando consulta…";
        try {
            const respuesta = await fetch(url, {
                cache: "no-store", redirect: "error", signal: stockexSignal(8000, actual.signal),
            });
            if (respuesta.status === 403 || respuesta.status === 404) {
                estado.textContent = "El destino no está disponible o no tienes permiso para verlo.";
                return;
            }
            if (!respuesta.ok || !respuesta.headers.get("Content-Type")?.includes("text/html")) throw new Error();
            const pagina = document.createElement("template");
            pagina.innerHTML = await respuesta.text();
            const seccion = pagina.content.querySelector("#main-content");
            if (actual.signal.aborted || !dialogo.open) return;
            if (!seccion) throw new Error("Página sin contenido de consulta");
            const ancla = url.hash && pagina.content.getElementById(url.hash.slice(1));
            const vista = ancla && seccion.contains(ancla) ? ancla : seccion;
            estado.textContent = "";
            contenido.replaceChildren(copiar(vista, url));
            contenido.scrollTop = 0;
            lecturaPendiente = pagina.content.querySelector('meta[name="stockex-notificacion-abierta"]')?.content;
            confirmarLectura(actual);
        } catch {
            if (!actual.signal.aborted) estado.textContent = "No pudimos cargar la consulta. Cierra y vuelve a intentar.";
        }
    }

    abrir.addEventListener("click", () => {
        dialogo.close();
        confirmarSalidaStockex(destino, origen);
    });
    dialogo.addEventListener("close", () => {
        peticion?.abort();
        contenido.replaceChildren();
        origen?.focus({preventScroll: true});
    });

    return async (url, enlace) => {
        const lectura = destinoLectura(url, location.href);
        if (!lectura) {
            confirmarSalidaStockex(url, enlace);
            return;
        }
        const menu = enlace.closest(".dropdown-menu");
        const boton = menu?.parentElement.querySelector('[data-bs-toggle="dropdown"]');
        origen = boton || enlace;
        if (boton) window.bootstrap?.Dropdown.getInstance(boton)?.hide();
        const lateral = enlace.closest(".offcanvas-lg.show");
        const panel = lateral && window.bootstrap?.Offcanvas.getInstance(lateral);
        if (panel) {
            origen = document.querySelector("#stockex-nav-toggle") || origen;
            await new Promise(resolve => {
                lateral.addEventListener("hidden.bs.offcanvas", resolve, {once: true});
                panel.hide();
            });
        }
        if (!dialogo.open) dialogo.showModal();
        consultar(lectura);
    };
})();
