(() => {
    const campana = document.getElementById("stockex-campana");
    const boton = document.getElementById("stockex-notificaciones-toggle");
    const panel = document.getElementById("stockex-notificaciones-panel");
    const contador = boton.querySelector(".stockex-bell-count");
    const estado = panel.querySelector("[data-notificaciones-estado]");
    const reintentar = panel.querySelector("[data-notificaciones-reintentar]");
    const lista = panel.querySelector("[data-notificaciones-lista]");
    const todas = panel.querySelector("[data-notificaciones-todas]");
    const fecha = new Intl.DateTimeFormat("es-CL", {
        dateStyle: "short", timeStyle: "short", timeZone: "America/Santiago",
    });
    const canal = typeof BroadcastChannel === "function" ? new BroadcastChannel("stockex-notificaciones") : null;
    let contadorPendiente = campana.dataset.totalInicial === undefined;
    let panelPendiente = false;
    let centroPendiente = false;
    const centro = document.querySelector("#stockex-notificaciones");
    let solicitud;
    const sesionPendiente = "data-stockex-sesion-pendiente";

    const abierto = () => boton.getAttribute("aria-expanded") === "true";

    function mostrarTotal(total) {
        const conocido = Number.isSafeInteger(total) && total >= 0;
        let etiqueta = "Notificaciones, cantidad sin confirmar";
        if (conocido) {
            etiqueta = total === 1 ? "Notificaciones, 1 aviso sin leer" : `Notificaciones, ${total} avisos sin leer`;
        }
        contador.textContent = !conocido ? "?" : (total > 99 ? "99+" : String(total));
        contador.hidden = conocido && total === 0;
        contador.classList.toggle("stockex-bell-unknown", !conocido);
        boton.title = etiqueta;
        boton.setAttribute("aria-label", etiqueta);
    }

    function mostrarRecientes(notificaciones) {
        const entradas = notificaciones.map(notificacion => {
            const item = document.createElement("li");
            const enlace = document.createElement("a");
            const destino = new URL(notificacion.enlace || todas.href, location.origin);
            enlace.href = destino.origin === location.origin ? destino.href : todas.href;
            enlace.className = "dropdown-item stockex-notification-item";
            enlace.setAttribute("data-consulta-operativa", "");
            const titulo = document.createElement("span");
            titulo.className = "d-block fw-semibold";
            titulo.textContent = notificacion.titulo;
            const detalle = document.createElement("span");
            detalle.className = "stockex-notification-meta";
            const lectura = document.createElement("span");
            lectura.textContent = notificacion.leida ? "Leída" : "Sin leer";
            if (!notificacion.leida) lectura.className = "fw-semibold";
            const momento = document.createElement("time");
            momento.dateTime = notificacion.fecha;
            momento.textContent = fecha.format(new Date(notificacion.fecha));
            detalle.append(lectura, momento);
            enlace.append(titulo, detalle);
            item.append(enlace);
            return item;
        });
        lista.replaceChildren(...entradas);
        estado.textContent = entradas.length ? "" : "No tienes notificaciones.";
    }

    async function cargar() {
        if (solicitud || document.hidden || document.body.hasAttribute(sesionPendiente)) return;
        const vista = abierto() && panelPendiente ? "panel"
            : centroPendiente ? "centro" : contadorPendiente ? "contador" : "";
        if (!vista) return;
        const control = new AbortController();
        solicitud = {control, vista};
        contadorPendiente = false;
        if (vista === "centro") centroPendiente = false;
        if (vista === "panel") {
            panelPendiente = false;
            estado.textContent = "Cargando notificaciones…";
            if (document.activeElement === reintentar) estado.focus();
            reintentar.hidden = true;
            lista.replaceChildren();
        }
        try {
            const url = new URL(campana.dataset.api, location.origin);
            url.searchParams.set("vista", vista);
            const respuesta = await fetch(url, {
                headers: {Accept: "application/json"}, cache: "no-store", redirect: "error",
                signal: stockexSignal(8000, control.signal),
            });
            if (!respuesta.ok) throw new Error("Notificaciones sin confirmar");
            const datos = await respuesta.json();
            if (control.signal.aborted) return;
            if (!Number.isSafeInteger(datos.total) || datos.total < 0) throw new Error("Contador inválido");
            if (vista === "panel") mostrarRecientes(datos.notificaciones);
            if (vista === "centro") {
                document.dispatchEvent(new CustomEvent("stockex:notificaciones-centro", {detail: datos}));
            }
            mostrarTotal(datos.total);
        } catch {
            if (control.signal.aborted) return;
            mostrarTotal(null);
            if (vista === "panel") {
                estado.textContent = "No pudimos cargar las notificaciones.";
                reintentar.hidden = false;
            }
        } finally {
            solicitud = null;
            cargar();
        }
    }

    function actualizarPanel() {
        panelPendiente = true;
        cargar();
    }

    boton.addEventListener("shown.bs.dropdown", actualizarPanel);
    reintentar.addEventListener("click", actualizarPanel);
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
            if (solicitud) {
                contadorPendiente = true;
                if (solicitud.vista === "centro") centroPendiente = true;
                solicitud.control.abort();
            }
            if (abierto()) {
                panelPendiente = true;
                lista.replaceChildren();
            }
        } else {
            cargar();
        }
    });

    function invalidarContador() {
        solicitud?.control.abort();
        contadorPendiente = true;
        centroPendiente = Boolean(centro);
        if (abierto()) panelPendiente = true;
        cargar();
    }

    document.addEventListener("stockex:notificaciones-actualizadas", evento => {
        if (evento.detail.total !== null) mostrarTotal(evento.detail.total);
        invalidarContador();
        // Cada pestaña consulta el estado bajo su propia sesión.
        canal?.postMessage("actualizar");
    });
    document.addEventListener("stockex:notificaciones-inciertas", invalidarContador);
    canal?.addEventListener("message", evento => {
        if (evento.data === "actualizar") {
            document.dispatchEvent(new Event("stockex:notificaciones-invalidacion"));
            invalidarContador();
        }
    });
    window.addEventListener("pageshow", evento => {
        if (evento.persisted) invalidarContador();
    });

    // Reanuda la lectura cuando el control de sesión existente vuelve a mostrar la página.
    const observarSesion = new MutationObserver(cargar);
    observarSesion.observe(document.body, {attributeFilter: [sesionPendiente]});
    if (!contadorPendiente) mostrarTotal(Number(campana.dataset.totalInicial));
    cargar();
})();
