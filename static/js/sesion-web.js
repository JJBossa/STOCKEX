(() => {
    const sesion = document.querySelector('meta[name="stockex-session"]');
    const panel = document.querySelector("#stockex-verificacion-sesion");
    if (!sesion || !panel) return;

    const comprobando = document.querySelector("#stockex-sesion-comprobando");
    const sinConexion = document.querySelector("#stockex-sesion-sin-conexion");
    const cambio = document.querySelector("#stockex-sesion-cambio");
    const reintentar = panel.querySelector("button");
    const cuerpo = document.body;
    const bloqueo = "data-stockex-sesion-pendiente";
    const nombreReferencia = "stockex_referencia_web=";
    const referenciaActual = () => document.cookie.split(/;\s*/)
        .find(cookie => cookie.startsWith(nombreReferencia))?.slice(nombreReferencia.length);
    const inertes = new Set();
    let control, foco;
    let referenciaObservada = referenciaActual();
    let huboReferencia = referenciaObservada === sesion.content;
    const cambioIdentidad = referencia => huboReferencia && referencia !== sesion.content;

    function bloquear(ocultar) {
        if (!cuerpo.hasAttribute(bloqueo)) foco = document.activeElement;
        if (ocultar || !cuerpo.hasAttribute(bloqueo)) {
            cuerpo.setAttribute(bloqueo, ocultar ? "oculta" : "visible");
        }
        for (const nodo of [...cuerpo.children, ...cuerpo.querySelectorAll("dialog[open]")]) {
            if (nodo === panel || nodo.inert || nodo.matches("script, style, template")) continue;
            nodo.inert = true;
            inertes.add(nodo);
        }
    }

    function suspender() {
        bloquear(true);
        control?.abort();
        control = null;
        panel.close();
    }

    function reanudar() {
        for (const nodo of inertes) nodo.inert = false;
        inertes.clear();
        cuerpo.removeAttribute(bloqueo);
        panel.close();

        const destino = foco;
        foco = null;
        const focoSuspendido = () => document.activeElement === cuerpo || panel.contains(document.activeElement);
        function restaurarFoco(repetir) {
            if (cuerpo.hasAttribute(bloqueo) || !focoSuspendido()) return;
            const objetivo = destino?.isConnected && destino !== cuerpo ? destino
                : cuerpo.querySelector("dialog[open] [autofocus]");
            if (!objetivo) return;
            if (getComputedStyle(objetivo).visibility === "visible") objetivo.focus({preventScroll: true});
            // Al cerrar un modal nativo, Chromium puede liberar el foco tras actualizar la vista.
            if (repetir && focoSuspendido()) setTimeout(restaurarFoco, 100, false);
        }
        setTimeout(restaurarFoco, 0, true);
        window.dispatchEvent(new Event("stockex:sesion-validada"));
    }

    async function comprobar() {
        if (control || document.hidden || cuerpo.getAttribute(bloqueo) === "invalida") return;
        referenciaObservada = referenciaActual();
        huboReferencia ||= referenciaObservada === sesion.content;
        bloquear(cambioIdentidad(referenciaObservada));
        comprobando.hidden = false;
        cambio.hidden = sinConexion.hidden = reintentar.hidden = true;
        const actual = new AbortController();
        control = actual;
        const demora = setTimeout(() => {
            if (control === actual && !panel.open) panel.show();
        }, 800);
        try {
            const respuesta = await fetch(sesion.dataset.verificar, {
                headers: {"X-Stockex-Session": sesion.content},
                cache: "no-store",
                redirect: "error",
                signal: stockexSignal(5000, actual.signal),
            });
            if (control !== actual || document.hidden) return;
            const revocada = respuesta.status === 403
                && respuesta.headers.get("X-Stockex-Session-State") === "invalida";
            if (revocada || (respuesta.status === 204 && cambioIdentidad(referenciaActual()))) {
                bloquear(true);
                cuerpo.setAttribute(bloqueo, "invalida");
                location.replace(sesion.dataset.entrada);
                return;
            }
            if (respuesta.status !== 204) throw new Error("No se pudo verificar la sesión.");
            reanudar();
        } catch {
            if (control !== actual || document.hidden) return;
            bloquear(true);
            comprobando.hidden = true;
            sinConexion.hidden = reintentar.hidden = false;
            panel.close();
            panel.showModal();
            reintentar.focus({preventScroll: true});
        } finally {
            clearTimeout(demora);
            if (control === actual) control = null;
        }
    }

    function detectarCambio() {
        const referencia = referenciaActual();
        if (referencia === referenciaObservada) return false;
        referenciaObservada = referencia;
        huboReferencia ||= referencia === sesion.content;
        if (!cambioIdentidad(referencia)) return false;
        suspender();
        return true;
    }

    for (const tipo of ["click", "keydown", "submit"]) {
        window.addEventListener(tipo, evento => {
            if (detectarCambio()) comprobar();
            if (!cuerpo.hasAttribute(bloqueo) || (evento.target instanceof Node && panel.contains(evento.target))) return;
            evento.preventDefault();
            evento.stopImmediatePropagation();
        }, true);
    }

    reintentar.addEventListener("click", comprobar);
    window.addEventListener("stockex:verificar-sesion", () => {
        suspender();
        comprobar();
    });
    panel.addEventListener("cancel", evento => evento.preventDefault());
    window.addEventListener("online", () => {
        if (cuerpo.hasAttribute(bloqueo)) comprobar();
    });
    window.cookieStore?.addEventListener("change", () => {
        if (!detectarCambio() || document.hidden) return;
        // Oculta el documento desde el cambio de cookie. Una navegación nativa
        // que ya está en curso conserva su propia redirección de Django.
        comprobando.hidden = sinConexion.hidden = true;
        cambio.hidden = reintentar.hidden = false;
        panel.showModal();
    });
    window.addEventListener("focus", () => {
        if (detectarCambio() || cuerpo.hasAttribute(bloqueo)) comprobar();
    });
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) suspender();
        else comprobar();
    });
    window.addEventListener("pagehide", evento => {
        if (evento.persisted) suspender();
    });
    window.addEventListener("pageshow", evento => {
        if (!evento.persisted) return;
        suspender();
        comprobar();
    });
    if (document.hidden) suspender();
    else if (referenciaObservada !== sesion.content) {
        suspender();
        comprobar();
    }
})();
