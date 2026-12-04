// El comprobante viaja en el cuerpo de un único envío y sólo lo consume el trabajador.
const stockexNavegar = (() => {
    const worker = navigator.serviceWorker;
    const estado = document.querySelector("#stockex-error-navegacion");
    const bloqueo = "data-stockex-sesion-pendiente";
    let nativa = true;
    let navegando = false;

    function consultar(mensaje) {
        return new Promise((resolve, reject) => {
            const controlador = worker?.controller;
            if (!controlador) {
                reject(new Error("Trabajador sin control"));
                return;
            }
            const canal = new MessageChannel();
            const cerrar = () => {
                clearTimeout(limite);
                canal.port1.close();
            };
            const limite = setTimeout(() => {
                cerrar();
                reject(new Error("No responde el trabajador"));
            }, 2500);
            canal.port1.onmessage = evento => {
                cerrar();
                if (evento.data.error) reject(new Error("No se pudo preparar la navegación"));
                else resolve(evento.data);
            };
            controlador.postMessage(mensaje, [canal.port2]);
        });
    }

    function detectar() {
        consultar({consultarNavegacion: true}).then(respuesta => {
            nativa = respuesta.navegacionNativa;
        }).catch(() => {});
    }
    detectar();
    worker?.addEventListener("controllerchange", detectar);
    if (!sessionStorageActualizado()) worker?.getRegistration().then(registro => registro?.update()).catch(() => {});

    function sessionStorageActualizado() {
        try {
            const clave = "stockex.revision-trabajador.stk10e4d";
            if (sessionStorage.getItem(clave)) return true;
            sessionStorage.setItem(clave, "1");
        } catch {
            // La comprobación del navegador sigue disponible con el almacenamiento bloqueado.
            return true;
        }
        return false;
    }

    function informar() {
        estado.hidden = false;
        estado.focus();
    }

    async function preparar(destino, metodo, enviar, alFallar) {
        if (navegando || document.body.hasAttribute(bloqueo)) return;
        navegando = true;
        estado.hidden = true;
        try {
            const {ticket} = await consultar({prepararNavegacion: {destino: destino.href, metodo}});
            if (!ticket || document.body.hasAttribute(bloqueo)) throw new Error("Navegación no disponible");
            enviar(ticket);
        } catch {
            alFallar?.();
            informar();
        } finally {
            navegando = false;
        }
    }

    function campo(nombre, valor) {
        const entrada = document.createElement("input");
        entrada.type = "hidden";
        entrada.name = nombre;
        entrada.value = valor;
        return entrada;
    }

    function ir(ruta, {reemplazar = false} = {}) {
        const destino = new URL(ruta, location.href);
        if (nativa || destino.origin !== location.origin || destino.pathname === "/login/") {
            if (reemplazar) location.replace(destino);
            else location.assign(destino);
            return;
        }
        preparar(destino, "GET", ticket => {
            const formulario = document.createElement("form");
            formulario.hidden = true;
            formulario.action = estado.dataset.traspaso;
            formulario.method = "post";
            formulario.append(campo("_stockex_traspaso", ticket));
            document.body.append(formulario);
            formulario.submit();
            formulario.remove();
        });
    }

    document.addEventListener("click", evento => {
        const enlace = evento.target.closest("a[href]");
        if (nativa || evento.defaultPrevented || !enlace || evento.button !== 0
            || evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.altKey
            || enlace.matches("[download], [data-bs-toggle]")
            || (enlace.target && enlace.target !== "_self")) return;
        const destino = new URL(enlace.href);
        if (destino.origin !== location.origin
            || (destino.hash && destino.pathname === location.pathname && destino.search === location.search)) return;
        evento.preventDefault();
        ir(destino);
    });

    document.addEventListener("submit", evento => {
        const formulario = evento.target;
        if (nativa || evento.defaultPrevented) return;
        const boton = evento.submitter;
        const atributo = (nombre, alternativo) => boton?.getAttribute("form" + nombre) ?? formulario[alternativo];
        const destino = new URL(atributo("action", "action"), location.href);
        const metodo = atributo("method", "method").toUpperCase();
        const objetivo = atributo("target", "target");
        if (destino.origin !== location.origin || (objetivo && objetivo !== "_self")
            || !["GET", "POST"].includes(metodo)) return;
        evento.preventDefault();
        if (metodo === "GET") {
            const datos = new FormData(formulario, boton);
            destino.search = new URLSearchParams([...datos].map(([clave, valor]) =>
                [clave, valor instanceof File ? valor.name : valor]));
            ir(destino);
            return;
        }
        preparar(destino, metodo, ticket => {
            // El evento original ya validó el formulario y ejecutó las confirmaciones.
            const comprobante = campo("_stockex_traspaso", ticket);
            const submitter = boton?.name ? campo(boton.name, boton.value) : null;
            const anteriores = new Map();
            for (const nombre of ["action", "enctype", "method", "target"]) {
                const valor = boton?.getAttribute("form" + nombre);
                if (valor === null || valor === undefined) continue;
                anteriores.set(nombre, formulario.getAttribute(nombre));
                formulario.setAttribute(nombre, valor);
            }
            formulario.append(comprobante);
            if (submitter) formulario.append(submitter);
            try {
                HTMLFormElement.prototype.submit.call(formulario);
            } finally {
                comprobante.remove();
                submitter?.remove();
                for (const [nombre, valor] of anteriores) {
                    if (valor === null) formulario.removeAttribute(nombre);
                    else formulario.setAttribute(nombre, valor);
                }
            }
        }, () => {
            enviosStockex.get(formulario)?.();
            enviosStockex.delete(formulario);
        });
    });
    return ir;
})();
