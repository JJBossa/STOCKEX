(() => {
    const sesion = document.querySelector('meta[name="stockex-session"]');
    const panel = document.querySelector("#stockex-verificacion-sesion");
    const comprobando = document.querySelector("#stockex-sesion-comprobando");
    const sinConexion = document.querySelector("#stockex-sesion-sin-conexion");
    const reintentar = panel.querySelector("button");
    let consulta;
    let pendiente = document.hidden;

    function proteger() {
        document.body.setAttribute("data-stockex-sesion-pendiente", "");
        panel.hidden = false;
        comprobando.hidden = false;
        sinConexion.hidden = reintentar.hidden = true;
    }

    function suspender() {
        pendiente = true;
        consulta?.abort();
        consulta = null;
        proteger();
    }

    async function comprobar() {
        if (consulta || document.hidden) return;
        const control = new AbortController();
        consulta = control;
        proteger();
        try {
            const respuesta = await fetch(sesion.dataset.verificar, {
                headers: {"X-Stockex-Session": sesion.content},
                cache: "no-store",
                redirect: "error",
                signal: AbortSignal.any([control.signal, AbortSignal.timeout(5000)]),
            });
            if (consulta !== control || document.hidden) return;
            if (respuesta.status === 403) {
                location.replace(sesion.dataset.entrada);
                return;
            }
            if (respuesta.status !== 204) throw new Error("No se pudo verificar la sesión.");
            pendiente = false;
            panel.hidden = true;
            document.body.removeAttribute("data-stockex-sesion-pendiente");
        } catch {
            if (consulta !== control || document.hidden) return;
            comprobando.hidden = true;
            sinConexion.hidden = reintentar.hidden = false;
            reintentar.focus();
        } finally {
            if (consulta === control) consulta = null;
        }
    }

    reintentar.addEventListener("click", comprobar);
    window.addEventListener("online", () => {
        if (pendiente) comprobar();
    });
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) suspender();
        else if (pendiente) comprobar();
    });
    window.addEventListener("pagehide", evento => {
        if (evento.persisted) suspender();
    });
    window.addEventListener("pageshow", evento => {
        if (evento.persisted) {
            pendiente = true;
            comprobar();
        }
    });
})();
