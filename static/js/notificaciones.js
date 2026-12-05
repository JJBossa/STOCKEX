const stockexNotificaciones = (() => {
    const centro = document.querySelector("#stockex-notificaciones");
    const aviso = document.querySelector("#stockex-aviso-lectura");
    const csrf = document.querySelector('meta[name="csrf-token"]').content;
    const pendientes = new Map();
    const valido = total => Number.isSafeInteger(total) && total >= 0;
    let cola = Promise.resolve();
    let revision = 0;
    document.addEventListener("stockex:notificaciones-invalidacion", () => revision++);
    let rutaApertura = document.querySelector('meta[name="stockex-notificacion-abierta"]').content;

    function marcar(ruta) {
        if (pendientes.has(ruta)) return pendientes.get(ruta);
        const envio = cola.then(async () => {
            try {
                if (document.body.hasAttribute("data-stockex-sesion-pendiente")) return false;
                const actual = revision;
                const respuesta = await fetch(ruta, {
                    method: "POST", redirect: "error", cache: "no-store", keepalive: true,
                    headers: {"X-CSRFToken": csrf, Accept: "application/json"},
                    signal: stockexSignal(12000),
                });
                const datos = await respuesta.json();
                if (!respuesta.ok || datos.success !== true || !valido(datos.total)) throw new Error();
                document.dispatchEvent(new CustomEvent("stockex:notificaciones-actualizadas", {
                    detail: {total: actual === revision ? datos.total : null, ruta},
                }));
                return true;
            } catch {
                document.dispatchEvent(new Event("stockex:notificaciones-inciertas"));
                return false;
            }
        }).finally(() => pendientes.delete(ruta));
        pendientes.set(ruta, envio);
        cola = envio;
        return envio;
    }

    async function marcarApertura() {
        if (!rutaApertura || document.hidden || document.body.hasAttribute("data-stockex-sesion-pendiente")) return;
        aviso.hidden = true;
        if (await marcar(rutaApertura)) {
            rutaApertura = "";
        } else {
            aviso.hidden = false;
        }
    }

    aviso.querySelector("button").addEventListener("click", marcarApertura);
    window.addEventListener("pageshow", marcarApertura);
    window.addEventListener("stockex:sesion-validada", marcarApertura);

    if (centro) {
        const contador = centro.querySelector("[data-notificacion-contador]");
        const estado = centro.querySelector("[data-notificacion-estado]");
        const error = centro.querySelector("[data-notificacion-error]");
        const todas = centro.querySelector("[data-notificacion-todas]");
        const acciones = [...centro.querySelectorAll("[data-notificacion-marcar]")];
        let procesando = false;

        function mostrarLectura(boton, leida) {
            const titulo = boton.closest(".list-group-item")?.querySelector("h2");
            if (leida && boton === document.activeElement) (titulo ?? centro.querySelector("h1")).focus();
            boton.hidden = leida;
            const insignia = titulo?.querySelector("[data-notificacion-nueva]");
            if (insignia) insignia.hidden = leida;
        }

        function mostrarTotal(total) {
            contador.querySelector("strong").textContent = total;
            contador.querySelector("span").textContent = total === 1 ? "notificación sin leer." : "notificaciones sin leer.";
            contador.hidden = total === 0;
            mostrarLectura(todas, total === 0);
        }

        document.addEventListener("stockex:notificaciones-actualizadas", ({detail: {total, ruta}}) => {
            if (valido(total)) mostrarTotal(total);
            for (const boton of acciones) {
                if (boton !== todas && (total === 0 || ruta === boton.dataset.notificacionMarcar)) {
                    mostrarLectura(boton, true);
                }
            }
        });
        document.addEventListener("stockex:notificaciones-centro", ({detail: {total, lecturas}}) => {
            mostrarTotal(total);
            for (const boton of acciones) {
                const id = boton.closest("[data-notificacion-id]")?.dataset.notificacionId;
                if (Object.hasOwn(lecturas, id)) mostrarLectura(boton, lecturas[id]);
                else if (boton !== todas && total === 0) mostrarLectura(boton, true);
            }
        });

        centro.addEventListener("click", async evento => {
            const boton = evento.target.closest("[data-notificacion-marcar]");
            if (!boton || procesando) return;
            procesando = true;
            error.hidden = true;
            estado.textContent = "Marcando como leída…";
            boton.setAttribute("aria-busy", "true");
            for (const accion of acciones) accion.setAttribute("aria-disabled", "true");
            const confirmada = await marcar(boton.dataset.notificacionMarcar);
            estado.textContent = confirmada ? "Lectura actualizada." : "";
            error.hidden = confirmada;
            if (!confirmada) error.textContent = "No pudimos confirmar la lectura. Revisa tu conexión y vuelve a intentar.";
            boton.removeAttribute("aria-busy");
            for (const accion of acciones) accion.removeAttribute("aria-disabled");
            procesando = false;
        });
    }

    return {marcar};
})();
