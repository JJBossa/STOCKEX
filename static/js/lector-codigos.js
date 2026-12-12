import {prepararLectura} from "./codigos-productos.js";

function errorCamara(error) {
    return {
        NotAllowedError: "Permiso de cámara denegado. Puedes buscar el producto manualmente.",
        NotFoundError: "No encontramos una cámara disponible.",
        NotReadableError: "No se pudo abrir la cámara. Comprueba si otra aplicación la está usando.",
        OverconstrainedError: "No encontramos la cámara seleccionada.",
    }[error.name] ?? "No se pudo iniciar el escáner. Puedes usar el lector o buscar manualmente.";
}

export function montarLector(raiz, {resolver, manual, disponible = () => true}) {
    if (!raiz || typeof HTMLDialogElement === "undefined") return null;
    const control = nombre => raiz.querySelector(`[data-lector-${nombre}]`);
    const acciones = control("acciones"), dialogo = control("dialogo");
    const estado = control("estado"), resultado = control("resultado");
    const teclado = control("entrada-panel"), vista = control("video-panel");
    const entrada = teclado.querySelector("input"), video = vista.querySelector("video");
    const linterna = control("linterna"), cambiar = control("cambiar");
    const otra = control("otra"), buscar = control("manual"), aceptar = control("aceptar");
    const lienzo = document.createElement("canvas");
    const contexto = lienzo.getContext("2d", {willReadFrequently: true});
    let origen, modo, flujo, temporizador, intento, confirmar, motor;
    let camaras = [], camaraActual, cola = Promise.resolve();
    const habilitado = () => disponible() && !document.hidden && !document.body.hasAttribute("data-stockex-sesion-pendiente");
    const vigente = tarea => intento === tarea && !tarea?.signal.aborted && dialogo.open && habilitado();

    function detenerVideo() {
        clearTimeout(temporizador);
        flujo?.getTracks().forEach(pista => pista.stop());
        flujo = null;
        video.srcObject = null;
        linterna.hidden = cambiar.hidden = true;
        linterna.setAttribute("aria-pressed", "false");
    }

    function limpiar() {
        detenerVideo();
        intento?.abort();
        intento = null;
        confirmar = null;
        cola = Promise.resolve();
        aceptar.hidden = otra.hidden = buscar.hidden = true;
        entrada.value = "";
    }

    function cerrar(destino = origen) {
        limpiar();
        if (dialogo.open) dialogo.close();
        if (habilitado() && destino?.isConnected) destino.focus({preventScroll: true});
    }

    function fallo(mensaje) {
        estado.textContent = mensaje;
        otra.hidden = buscar.hidden = false;
        if (modo === "camara") estado.focus({preventScroll: true});
    }

    function completar(mensaje) {
        resultado.textContent = estado.textContent = mensaje;
        if (modo === "hid") entrada.focus({preventScroll: true});
        else cerrar();
    }

    async function procesar(texto, formato, tarea) {
        if (!vigente(tarea)) return;
        confirmar = null;
        aceptar.hidden = otra.hidden = buscar.hidden = true;
        const lectura = prepararLectura(texto, formato);
        if (!lectura) {
            fallo("Código inválido. Comprueba su longitud y el dígito verificador.");
            return;
        }
        try {
            const respuesta = await resolver(lectura, tarea.signal);
            if (!vigente(tarea)) return;
            if (respuesta.confirmar) {
                confirmar = respuesta.confirmar;
                estado.textContent = respuesta.mensaje;
                teclado.hidden = true;
                aceptar.hidden = otra.hidden = false;
                estado.focus({preventScroll: true});
            } else if (respuesta.ok) {
                completar(respuesta.mensaje);
            } else {
                fallo(respuesta.mensaje);
            }
        } catch {
            if (vigente(tarea)) fallo("No se pudo comprobar el código. Intenta nuevamente.");
        }
    }

    function recibirHID() {
        const texto = entrada.value;
        entrada.value = "";
        if (!texto.trim() || confirmar) return;
        const tarea = intento;
        cola = cola.then(() => procesar(texto, "", tarea));
        entrada.focus({preventScroll: true});
    }

    async function leerFotograma(tarea, decodificar, recortar = false) {
        if (!vigente(tarea)) return;
        try {
            if (video.readyState >= 2 && video.videoWidth) {
                const anchoFuente = video.videoWidth * (recortar ? 0.76 : 1);
                const altoFuente = video.videoHeight * (recortar ? 0.56 : 1);
                const escala = Math.min(1, 1440 / Math.max(anchoFuente, altoFuente));
                const ancho = Math.round(anchoFuente * escala), alto = Math.round(altoFuente * escala);
                if (lienzo.width !== ancho || lienzo.height !== alto) {
                    lienzo.width = ancho;
                    lienzo.height = alto;
                }
                contexto.drawImage(video, (video.videoWidth - anchoFuente) / 2, (video.videoHeight - altoFuente) / 2,
                    anchoFuente, altoFuente, 0, 0, ancho, alto);
                const lectura = await decodificar(contexto.getImageData(0, 0, ancho, alto));
                if (!vigente(tarea)) return;
                if (lectura) {
                    detenerVideo();
                    vista.hidden = true;
                    await procesar(lectura.texto, lectura.formato, tarea);
                    return;
                }
            }
            temporizador = setTimeout(leerFotograma, 140, tarea, decodificar, !recortar);
        } catch {
            if (vigente(tarea)) {
                detenerVideo();
                fallo("No se pudo leer la imagen de la cámara. Intenta nuevamente.");
            }
        }
    }

    async function abrirCamara(tarea, dispositivo) {
        try {
            if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !contexto) {
                throw new Error("Cámara no disponible");
            }
            estado.textContent = "Preparando cámara…";
            motor ??= import("./lector-zxing.js").then(async modulo => {
                await modulo.prepararMotor();
                return modulo;
            }).catch(error => {
                motor = null;
                throw error;
            });
            const {decodificar} = await motor;
            if (!vigente(tarea)) return;
            const videoPreferido = dispositivo ? {deviceId: {exact: dispositivo}} : {facingMode: {ideal: "environment"}};
            const nuevoFlujo = await navigator.mediaDevices.getUserMedia({
                audio: false, video: {...videoPreferido, width: {ideal: 1280}, height: {ideal: 720}},
            });
            if (!vigente(tarea)) {
                nuevoFlujo.getTracks().forEach(pista => pista.stop());
                return;
            }
            flujo = nuevoFlujo;
            const pista = flujo.getVideoTracks()[0];
            pista.addEventListener("ended", () => {
                if (!vigente(tarea)) return;
                detenerVideo();
                fallo("La cámara se desconectó. Intenta nuevamente.");
            }, {once: true});
            camaraActual = pista.getSettings().deviceId ?? dispositivo;
            video.srcObject = flujo;
            await video.play();
            if (!vigente(tarea)) return;
            linterna.hidden = !pista.getCapabilities?.().torch;
            estado.textContent = "Listo para escanear";
            navigator.mediaDevices.enumerateDevices?.().then(dispositivos => {
                if (!vigente(tarea) || flujo !== nuevoFlujo) return;
                camaras = [...new Set(dispositivos
                    .filter(item => item.kind === "videoinput" && item.deviceId).map(item => item.deviceId))];
                cambiar.hidden = camaras.length < 2;
            }).catch(() => {});
            leerFotograma(tarea, decodificar);
        } catch (error) {
            if (!vigente(tarea)) return;
            detenerVideo();
            vista.hidden = true;
            fallo(errorCamara(error));
        }
    }

    function preparar(dispositivo) {
        limpiar();
        intento = new AbortController();
        teclado.hidden = modo !== "hid";
        vista.hidden = modo !== "camara";
        if (modo === "camara") abrirCamara(intento, dispositivo);
        else {
            estado.textContent = "Listo para escanear";
            entrada.focus({preventScroll: true});
        }
    }

    function abrir(evento, tipo) {
        if (!habilitado() || dialogo.open) return;
        origen = evento.currentTarget;
        modo = tipo;
        resultado.textContent = "";
        dialogo.showModal();
        preparar();
        if (modo === "camara") estado.focus({preventScroll: true});
    }

    for (const tipo of ["hid", "camara"]) control(tipo).addEventListener("click", evento => abrir(evento, tipo));
    control("leer").addEventListener("click", recibirHID);
    control("cancelar").addEventListener("click", () => cerrar());
    otra.addEventListener("click", () => preparar(camaraActual));
    buscar.addEventListener("click", () => cerrar(manual));
    aceptar.addEventListener("click", () => {
        if (!vigente(intento) || !confirmar) return;
        const mensaje = confirmar();
        cerrar(manual);
        resultado.textContent = mensaje;
    });
    cambiar.addEventListener("click", () => preparar(camaras[(camaras.indexOf(camaraActual) + 1) % camaras.length]));
    linterna.addEventListener("click", async () => {
        const pista = flujo?.getVideoTracks()[0];
        if (!pista) return;
        const activar = linterna.getAttribute("aria-pressed") !== "true";
        try {
            await pista.applyConstraints({advanced: [{torch: activar}]});
            if (flujo?.getVideoTracks()[0] === pista) linterna.setAttribute("aria-pressed", String(activar));
        } catch {
            if (flujo?.getVideoTracks()[0] === pista) estado.textContent = "No se pudo cambiar el estado de la linterna.";
        }
    });
    dialogo.addEventListener("keydown", evento => {
        evento.stopPropagation();
        if (evento.key !== "Enter") return;
        if (evento.target === entrada || evento.repeat || evento.target === estado) evento.preventDefault();
        if (evento.target === entrada && !evento.repeat && !evento.isComposing && !evento.ctrlKey
            && !evento.altKey && !evento.shiftKey && !evento.metaKey) recibirHID();
    });
    dialogo.addEventListener("cancel", evento => {
        evento.preventDefault();
        cerrar();
    });
    dialogo.addEventListener("close", () => {
        if (!dialogo.open) limpiar();
    });
    function sincronizar() {
        const activo = habilitado();
        for (const boton of acciones.querySelectorAll("button")) boton.disabled = !activo;
        if (!activo && dialogo.open) cerrar();
    }
    new MutationObserver(sincronizar).observe(document.body, {
        attributes: true, attributeFilter: ["data-stockex-sesion-pendiente"],
    });
    document.addEventListener("visibilitychange", sincronizar);
    window.addEventListener("pagehide", () => cerrar(null));
    acciones.hidden = false;
    sincronizar();
    return {sincronizar, cerrar, abierto: () => dialogo.open};
}

export function resultadoCatalogo({estado}, {codigo}) {
    if (estado === "ambiguo") return {mensaje: `Código ambiguo. Más de un producto coincide con «${codigo}».`};
    if (estado === "sin_verificar") return {mensaje: "No se pudo verificar el código. Comprueba la conexión o la sesión."};
    if (estado === "invalido") return {mensaje: "Código inválido. Comprueba el formato y el dígito verificador."};
    return {mensaje: `Producto no encontrado. El código «${codigo}» no está registrado en STOCKEX.`};
}
