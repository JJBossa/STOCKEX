(() => {
    const sesion = document.querySelector('meta[name="stockex-session"]');
    let consulta;
    let oculta = false;

    function ocultar() {
        document.body.style.visibility = "hidden";
    }

    function comprobar() {
        if (consulta || document.hidden) return;
        consulta = fetch(sesion.dataset.verificar, {
            headers: {"X-Stockex-Session": sesion.content},
            cache: "no-store",
            redirect: "error",
            signal: AbortSignal.timeout(5000),
        }).then(respuesta => {
            if (respuesta.status === 403) {
                ocultar();
                location.replace(sesion.dataset.entrada);
            } else if (respuesta.status === 204) {
                document.body.style.visibility = "";
            }
        }).catch(() => {
            // La conexión puede recuperarse al volver a la pestaña o recargar.
        }).finally(() => { consulta = null; });
    }

    document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
            oculta = true;
        } else if (oculta) {
            oculta = false;
            ocultar();
            comprobar();
        }
    });
    window.addEventListener("pagehide", evento => {
        if (evento.persisted) ocultar();
    });
    window.addEventListener("pageshow", evento => {
        if (evento.persisted) comprobar();
    });
})();
