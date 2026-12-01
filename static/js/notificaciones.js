(() => {
    const centro = document.querySelector("#stockex-notificaciones");
    const contador = centro.querySelector("[data-notificacion-contador]");
    const estado = centro.querySelector("[data-notificacion-estado]");
    const error = centro.querySelector("[data-notificacion-error]");
    const todas = centro.querySelector("[data-notificacion-todas]");
    const csrf = document.querySelector('meta[name="csrf-token"]').content;
    let procesando = false;

    function actualizar(total, botones) {
        contador.querySelector("strong").textContent = total;
        contador.querySelector("span").textContent = total === 1 ? "notificación sin leer." : "notificaciones sin leer.";
        contador.hidden = total === 0;
        document.dispatchEvent(new CustomEvent("stockex:notificaciones-actualizadas", {detail: total}));
        if (todas && total === 0) botones.push(todas);
        for (const boton of botones) {
            const titulo = boton.closest(".list-group-item")?.querySelector("h2");
            if (boton === document.activeElement) (titulo ?? centro.querySelector("h1")).focus();
            titulo?.querySelector("[data-notificacion-nueva]")?.remove();
            boton.remove();
        }
    }

    centro.addEventListener("click", async evento => {
        const boton = evento.target.closest("[data-notificacion-marcar]");
        if (!boton || procesando) return;
        const acciones = [...centro.querySelectorAll("[data-notificacion-marcar]")];
        const contenido = [...boton.childNodes];
        procesando = true;
        error.hidden = true;
        estado.textContent = "Marcando como leída…";
        boton.textContent = "Marcando…";
        boton.setAttribute("aria-busy", "true");
        for (const accion of acciones) accion.setAttribute("aria-disabled", "true");
        try {
            const respuesta = await fetch(boton.dataset.notificacionMarcar, {
                method: "POST", redirect: "error", cache: "no-store",
                headers: {"X-CSRFToken": csrf, "Accept": "application/json"},
                signal: AbortSignal.timeout(12000),
            });
            const datos = await respuesta.json();
            if (!respuesta.ok || datos.success !== true || !Number.isSafeInteger(datos.total) || datos.total < 0) {
                throw new Error("Marcado sin confirmación");
            }
            const confirmados = boton === todas || datos.total === 0
                ? acciones.filter(accion => accion !== todas) : [boton];
            actualizar(datos.total, confirmados);
            estado.textContent = boton === todas ? "Notificaciones marcadas como leídas." : "Notificación marcada como leída.";
        } catch {
            estado.textContent = "";
            document.dispatchEvent(new Event("stockex:notificaciones-inciertas"));
            error.textContent = "No pudimos confirmar el cambio. Revisa la conexión y vuelve a usar el mismo botón.";
            error.hidden = false;
        } finally {
            boton.replaceChildren(...contenido);
            boton.removeAttribute("aria-busy");
            for (const accion of acciones) accion.removeAttribute("aria-disabled");
            procesando = false;
        }
    });
})();
