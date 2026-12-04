(() => {
    const sesion = document.querySelector('meta[name="stockex-session"]');
    const panel = document.querySelector("#stockex-verificacion-sesion");
    const comprobando = document.querySelector("#stockex-sesion-comprobando");
    const sinConexion = document.querySelector("#stockex-sesion-sin-conexion");
    const pestana = document.querySelector("#stockex-sesion-pestana");
    const entrar = pestana.querySelector("a");
    const reintentar = panel.querySelector("button");
    const cuerpo = document.body;
    const bloqueo = "data-stockex-sesion-pendiente";
    const nombreReferencia = "stockex_referencia_web=";
    const referenciaActual = () => document.cookie.split(/;\s*/)
        .find(cookie => cookie.startsWith(nombreReferencia))?.slice(nombreReferencia.length);
    const inertes = new Set();
    let control, demora, foco;
    let modal = false;
    let restaurando = false;
    let referenciaObservada = referenciaActual();
    let identidadConocida = referenciaObservada === sesion.content;
    let ocultarHastaValidar = false;

    function bloquear(oculta) {
        if (!cuerpo.hasAttribute(bloqueo)) {
            foco = document.activeElement;
            navigator.serviceWorker.controller?.postMessage({sesionPendiente: true});
        }
        cuerpo.setAttribute(bloqueo, oculta ? "oculta" : "visible");
        for (const nodo of [...cuerpo.children, ...cuerpo.querySelectorAll("dialog[open]")]) {
            if (nodo === panel || nodo.inert || nodo.matches("script, style, template")) continue;
            nodo.inert = true;
            inertes.add(nodo);
        }
    }

    function detener() {
        control?.abort();
        control = null;
        clearTimeout(demora);
        panel.close();
        modal = false;
    }

    function suspender() {
        bloquear(true);
        detener();
    }

    function reanudar() {
        for (const nodo of inertes) nodo.inert = false;
        inertes.clear();
        navigator.serviceWorker.controller?.postMessage({sesionPendiente: false});
        cuerpo.removeAttribute(bloqueo);
        panel.close();
        modal = false;
        const destino = foco;
        foco = null;
        const focoSuspendido = () => document.activeElement === cuerpo || panel.contains(document.activeElement);
        function restaurarFoco(reintentar) {
            if (cuerpo.hasAttribute(bloqueo) || !focoSuspendido()) return;
            const objetivo = destino?.isConnected && destino !== cuerpo ? destino
                : cuerpo.querySelector("dialog[open] [autofocus]");
            if (!objetivo) return;
            if (getComputedStyle(objetivo).visibility === "visible") objetivo.focus({preventScroll: true});
            // Al cerrar un modal nativo, Chromium puede liberar el foco tras actualizar la vista.
            if (reintentar && focoSuspendido()) setTimeout(restaurarFoco, 100, false);
        }
        setTimeout(restaurarFoco, 0, true);
    }

    async function comprobar() {
        if (control || document.hidden) return;
        const referencia = referenciaActual();
        referenciaObservada = referencia;
        const conservada = referencia === sesion.content;
        identidadConocida ||= conservada;
        bloquear(restaurando || ocultarHastaValidar || !conservada);
        comprobando.hidden = false;
        sinConexion.hidden = reintentar.hidden = true;
        pestana.hidden = true;
        const actual = new AbortController();
        control = actual;
        demora = setTimeout(() => { if (!panel.open) panel.show(); }, 800);
        try {
            const respuesta = await fetch(sesion.dataset.verificar, {
                headers: {"X-Stockex-Session": sesion.content},
                cache: "no-store",
                redirect: "error",
                signal: stockexSignal(5000, actual.signal),
            });
            if (control !== actual || document.hidden) return;
            const cambioIdentidad = referenciaActual() !== referencia || (identidadConocida && !conservada);
            if (respuesta.status === 403 && respuesta.headers.get("X-Stockex-Session-State") === "pestana"
                && !cambioIdentidad) {
                bloquear(true);
                comprobando.hidden = true;
                pestana.hidden = false;
                panel.close();
                panel.showModal();
                modal = true;
                entrar.focus({preventScroll: true});
                return;
            }
            if (respuesta.status === 403 || (respuesta.status === 204 && cambioIdentidad)) {
                bloquear(true);
                cuerpo.setAttribute(bloqueo, "invalida");
                location.replace(sesion.dataset.entrada);
                return;
            }
            if (respuesta.status !== 204) throw new Error("No se pudo verificar la sesión.");
            restaurando = ocultarHastaValidar = false;
            reanudar();
        } catch {
            if (control !== actual || document.hidden) return;
            ocultarHastaValidar = true;
            bloquear(true);
            comprobando.hidden = true;
            sinConexion.hidden = reintentar.hidden = false;
            if (!modal) {
                panel.close();
                panel.showModal();
                modal = true;
            }
            reintentar.focus({preventScroll: true});
        } finally {
            if (control === actual) {
                control = null;
                clearTimeout(demora);
            }
        }
    }

    // También detiene envíos programáticos desde formularios suspendidos.
    for (const tipo of ["click", "keydown", "submit"]) {
        window.addEventListener(tipo, evento => {
            if (!cuerpo.hasAttribute(bloqueo) || (evento.target instanceof Node && panel.contains(evento.target))) return;
            if (tipo !== "keydown" || evento.key === "Escape") evento.preventDefault();
            evento.stopImmediatePropagation();
        }, true);
    }
    function detectarCambio() {
        const referencia = referenciaActual();
        if (referencia === referenciaObservada) return;
        referenciaObservada = referencia;
        if (referencia === sesion.content) {
            identidadConocida = true;
            return;
        }
        suspender();
        comprobar();
    }

    reintentar.addEventListener("click", comprobar);
    panel.addEventListener("cancel", evento => evento.preventDefault());
    window.addEventListener("online", () => {
        if (cuerpo.hasAttribute(bloqueo)) comprobar();
    });
    window.cookieStore?.addEventListener("change", detectarCambio);
    window.addEventListener("focus", detectarCambio);
    navigator.serviceWorker.addEventListener("controllerchange", () => {
        if (cuerpo.hasAttribute(bloqueo)) {
            navigator.serviceWorker.controller?.postMessage({sesionPendiente: true});
        }
    });
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) suspender();
        else if (cuerpo.hasAttribute(bloqueo)) comprobar();
    });
    window.addEventListener("pagehide", evento => {
        if (!evento.persisted) return;
        restaurando = true;
        suspender();
    });
    window.addEventListener("pageshow", evento => {
        if (!evento.persisted) return;
        restaurando = true;
        comprobar();
    });
    if (document.hidden) suspender();
})();
