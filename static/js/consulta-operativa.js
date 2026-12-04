const stockexConsultarOperacion = (() => {
    const dialogo = document.getElementById("stockex-consulta-operativa");
    const contenido = dialogo.querySelector("[data-consulta-contenido]");
    const estado = dialogo.querySelector("[data-consulta-estado]");
    const abrir = dialogo.querySelector("[data-consulta-abrir]");
    let origen, destino, peticion;

    async function consultar(url) {
        peticion?.abort();
        const actual = new AbortController();
        peticion = actual;
        destino = url;
        contenido.replaceChildren();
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
            const pagina = new DOMParser().parseFromString(await respuesta.text(), "text/html");
            const seccion = pagina.querySelector("#main-content");
            if (!seccion || actual.signal.aborted) return;
            const ancla = url.hash && pagina.getElementById(url.hash.slice(1));
            const vista = ancla && seccion.contains(ancla) ? ancla : seccion;
            vista.querySelectorAll("script, style, link, meta, base, iframe, object, embed, svg, form, button, input, video, audio, dialog, template")
                .forEach(nodo => nodo.remove());
            for (const nodo of vista.querySelectorAll("*")) {
                for (const {name} of [...nodo.attributes]) {
                    if (name.startsWith("on") || ["id", "style", "src", "srcset", "target", "ping"].includes(name)) {
                        nodo.removeAttribute(name);
                    }
                }
                if (nodo.matches("a[href]")) {
                    const enlace = new URL(nodo.getAttribute("href"), url);
                    if (enlace.origin === location.origin) nodo.href = enlace.href;
                    else nodo.removeAttribute("href");
                }
            }
            estado.textContent = "";
            contenido.replaceChildren(...vista.childNodes);
            contenido.scrollTop = 0;
        } catch {
            if (!actual.signal.aborted) estado.textContent = "No pudimos cargar la consulta. Cierra y vuelve a intentar.";
        }
    }

    contenido.addEventListener("click", evento => {
        const enlace = evento.target.closest("a[href]");
        if (!enlace) return;
        evento.preventDefault();
        consultar(new URL(enlace.href));
    });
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
        dialogo.showModal();
        consultar(url);
    };
})();
