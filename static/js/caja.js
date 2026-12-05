import {recuperacion} from "./recuperacion-web.js";
import {recortar, uuidV4} from "./solicitud-financiera.js";
import {mostrarErrorCampo} from "./validacion-formularios.js";
import {FORMATO_CLP, restringirEntradaNumerica} from "./entrada-numerica.js";
import {avisarCambioVentasCaja, escucharCambiosVentasCaja} from "./cambios-ventas-caja.js";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const idValido = valor => /^[1-9][0-9]{0,18}$/.test(String(valor));
const fechaValida = valor => typeof valor === "string" && Number.isFinite(Date.parse(valor));
const moneda = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const numero = new Intl.NumberFormat("es-CL");
const clasificaciones = {cuadrada: "Caja cuadrada", faltante: "Faltante", sobrante: "Sobrante"};
const conciliaciones = {cuadrada: "Tu caja está cuadrada", faltante: "Falta dinero en caja", sobrante: "Sobra dinero en caja"};
const accionesMovimiento = {
    ingreso: {titulo: "Ingresar dinero", consecuencia: "Este importe se sumará al efectivo de caja."},
    retiro: {titulo: "Retirar dinero", consecuencia: "Este importe se descontará del efectivo de caja."},
};
const mensajesConfirmacion = {
    apertura: "¡Caja abierta exitosamente!", ingreso: "Ingreso registrado correctamente",
    retiro: "Retiro registrado correctamente", cierre: "¡Caja cerrada exitosamente!",
};
const clasificar = diferencia => diferencia === 0n ? "cuadrada" : diferencia < 0n ? "faltante" : "sobrante";
const operaciones = {apertura: "Apertura", ingreso: "Ingreso", retiro: "Retiro", cierre: "Cierre"};
const mensajesProcesamiento = {
    apertura: "Abriendo caja…", ingreso: "Registrando ingreso…",
    retiro: "Registrando retiro…", cierre: "Cerrando caja…",
};
const rechazos = new Map([
    [410, new Set(["operacion_retirada"])],
    [400, new Set(["json_invalido", "campos_invalidos", "entero_invalido", "texto_invalido",
        "uuid_invalido", "tipo_invalido", "observaciones_requeridas"])],
    [404, new Set(["sesion_no_encontrada"])],
    [409, new Set(["caja_abierta", "caja_cerrada", "resumen_cambiado"])],
    [413, new Set(["payload_demasiado_grande"])],
    [415, new Set(["tipo_de_contenido_invalido"])],
]);

function leerImporte(campo, minimo) {
    const texto = campo.value.trim();
    if (!FORMATO_CLP.test(texto)) return null;
    const monto = Number(texto.replaceAll(".", ""));
    return Number.isSafeInteger(monto) && monto >= minimo && monto <= Number(campo.dataset.maximo)
        ? monto : null;
}

function esTexto(valor) {
    return typeof valor === "string";
}

function cuerpoValido(operacion, datos) {
    const entero = (valor, min) => Number.isSafeInteger(valor) && valor >= min;
    if (!datos) return false;
    if (operacion === "apertura") {
        return entero(datos.efectivo_inicial, 0) && esTexto(datos.observaciones);
    }
    if (operacion === "cierre") {
        return entero(datos.efectivo_contado, 0) && esTexto(datos.observaciones) && uuid.test(datos.huella);
    }
    return datos.tipo === operacion && entero(datos.importe, 1) && esTexto(datos.motivo);
}

function cobrosValidos(resumen) {
    const {fiados, ventas_directas, abonos, recibido_por_metodo} = resumen;
    if ([fiados, ventas_directas, abonos, recibido_por_metodo].every(item => item === undefined)) return true;
    const totalesValidos = item => Number.isInteger(item?.importe) && Number.isInteger(item.cantidad);
    return [fiados, ventas_directas, abonos].every(totalesValidos)
        && ["efectivo", "tarjeta", "transferencia"].every(metodo => {
            const cobro = recibido_por_metodo?.[metodo];
            return totalesValidos(abonos.por_metodo?.[metodo])
                && [cobro?.ventas_directas, cobro?.abonos, cobro?.total].every(Number.isInteger);
        });
}

function confirmacionValida(resultado, status, cuenta, pendiente) {
    const {operacion, sesion, cuerpo} = pendiente;
    const pedido = JSON.parse(cuerpo);
    if (!resultado || !idValido(resultado.id) || resultado.repetida !== (status === 200)) return false;
    if (operacion === "apertura") {
        return String(resultado.abierta_por_id) === cuenta && fechaValida(resultado.abierta_en)
            && resultado.efectivo_inicial === pedido.efectivo_inicial
            && resultado.observaciones_apertura === pedido.observaciones;
    }
    if (operacion === "cierre") {
        const r = resultado.resumen;
        return String(resultado.id) === sesion && String(resultado.cerrada_por_id) === cuenta
            && fechaValida(resultado.cerrada_en) && fechaValida(resultado.abierta_en)
            && idValido(resultado.abierta_por_id) && esTexto(resultado.observaciones_apertura)
            && resultado.efectivo_contado === pedido.efectivo_contado
            && resultado.observaciones_cierre === pedido.observaciones && resultado.huella === pedido.huella
            && Number.isInteger(r?.diferencia) && Number.isInteger(r.efectivo_esperado)
            && Number.isInteger(r.total_vigente) && Number.isInteger(r.cantidad_vigente)
            && Number.isInteger(r.efectivo_inicial) && Number.isInteger(r.ingresos) && Number.isInteger(r.retiros)
            && Number.isInteger(r.cantidad_ingresos) && Number.isInteger(r.cantidad_retiros)
            && Number.isInteger(r.cantidad_anulada) && Number.isInteger(r.monto_anulado)
            && ["efectivo", "tarjeta", "transferencia", "credito", "mixto"].every(metodo =>
                Number.isInteger(r.por_metodo?.[metodo]?.importe) && Number.isInteger(r.por_metodo[metodo].cantidad)
            )
            && cobrosValidos(r)
            && r.clasificacion === clasificar(BigInt(r.diferencia));
    }
    return String(resultado.sesion_id) === sesion && String(resultado.usuario_id) === cuenta
        && resultado.tipo === operacion && resultado.importe === pedido.importe
        && resultado.motivo === pedido.motivo && fechaValida(resultado.fecha);
}

async function montarCaja(raiz) {
    const elemento = nombre => raiz.querySelector("#caja-" + nombre);
    const cuenta = raiz.dataset.cuenta;
    const resumen = elemento("resumen");
    const formularios = [...raiz.querySelectorAll("form[data-operacion]")];
    const dialogo = elemento("confirmacion");
    const contado = elemento("contado");
    const aviso = elemento("error");
    const mensaje = elemento("mensaje");
    const pendientes = new Map();
    const claveLocal = operacion => `stockex.caja.pendiente.v1.${cuenta}.${operacion}`;
    const destino = (ruta, sesion) => ruta.replace("/0/", `/${sesion}/`);
    let estado = leerEstado(resumen);
    let ocupado = false;
    let requiereActualizar = false;
    let comparar = null;
    let propuesta = null;
    let almacenamientoDisponible = true;
    let movimientoTipo;
    let controlConsulta;
    let consultaPendiente = false;
    let demora;
    let focoTrasConsulta;
    const sesionPendiente = () => document.body.hasAttribute("data-stockex-sesion-pendiente");
    const accion = nombre => resumen.querySelector(`[data-caja-accion="${nombre}"]`);
    const tituloEstado = () => resumen.querySelector("#caja-titulo-estado");

    function leerEstado(contenedor) {
        const datos = JSON.parse(contenedor.querySelector("#caja-datos-estado").textContent);
        if (datos.cuenta !== cuenta || typeof datos.abierta !== "boolean"
            || (datos.id && (!datos.abierta || !idValido(datos.id) || !uuid.test(datos.huella)
                || !/^-?\d+$/.test(datos.esperado) || !Array.isArray(datos.metricas)))) {
            throw new Error("Estado de caja inválido");
        }
        return datos;
    }

    function avisar(texto, enfocar = true) {
        aviso.textContent = texto;
        if (texto && enfocar) aviso.focus();
    }

    function diferenciaActual() {
        if (!estado.id || !contado) return null;
        const importe = leerImporte(contado, 0);
        return importe === null ? null : BigInt(importe) - BigInt(estado.esperado);
    }

    function mostrarDiferencia() {
        if (!contado) return;
        const diferencia = diferenciaActual();
        elemento("esperado").textContent = estado.id ? moneda.format(BigInt(estado.esperado)) : "—";
        elemento("diferencia").textContent = diferencia === null ? "—"
            : `${conciliaciones[clasificar(diferencia)]} · ${moneda.format(diferencia)}`;
        elemento("observaciones-cierre").required = diferencia !== null && diferencia !== 0n;
    }

    function mostrarEstado() {
        const bloqueada = ocupado || requiereActualizar || sesionPendiente()
            || !almacenamientoDisponible || pendientes.size > 0;
        for (const boton of resumen.querySelectorAll("[data-caja-accion]")) {
            boton.disabled = bloqueada || (boton.dataset.cajaAccion === "cierre" && comparar !== null);
        }
        const pos = resumen.querySelector("[data-caja-pos]");
        if (pos) pos.hidden = requiereActualizar;
        for (const formulario of formularios) {
            const operacion = formulario.dataset.operacion;
            const deshabilitada = bloqueada || (operacion === "apertura" ? estado.abierta : !estado.id)
                || (operacion === "cierre" && comparar !== null);
            formulario.querySelector("fieldset").disabled = deshabilitada;
            formulario.querySelector("[type=submit]").disabled = deshabilitada;
        }
        if (dialogo?.open) elemento("confirmar").disabled = bloqueada;
        elemento("actualizar").setAttribute("aria-disabled", String(ocupado));
        elemento("reintentar-estado").disabled = ocupado;
        mostrarDiferencia();
    }

    function volverAlEstado(nombre) {
        const destino = accion(nombre);
        if (destino && !destino.disabled) destino.focus({preventScroll: true});
        else {
            const titulo = tituloEstado();
            titulo.tabIndex = -1;
            titulo.focus({preventScroll: true});
        }
    }

    function abrirFormulario(tipo) {
        const movimiento = accionesMovimiento[tipo];
        const panel = elemento(movimiento ? "movimiento" : tipo);
        if (movimiento) {
            if (movimientoTipo && movimientoTipo !== tipo) panel.querySelector("form").reset();
            movimientoTipo = tipo;
            elemento("titulo-movimiento").textContent = movimiento.titulo;
            elemento("consecuencia-movimiento").textContent = movimiento.consecuencia;
            panel.querySelector("[type=submit]").textContent = `Confirmar ${tipo}`;
        }
        if (!panel.open) panel.showModal();
    }

    resumen.addEventListener("click", evento => {
        const boton = evento.target.closest("[data-caja-accion]");
        if (boton && !boton.disabled) abrirFormulario(boton.dataset.cajaAccion);
    });
    for (const boton of raiz.querySelectorAll("[data-caja-cancelar]")) {
        const panel = boton.closest("dialog");
        boton.addEventListener("click", () => panel.close());
    }

    function boton(etiqueta, accion, estilo) {
        const control = document.createElement("button");
        control.type = "button";
        control.className = `btn btn-sm ${estilo}`;
        control.textContent = etiqueta;
        control.disabled = ocupado;
        control.addEventListener("click", accion);
        return control;
    }

    function mostrarPendientes() {
        elemento("pendientes").hidden = !pendientes.size;
        const lista = elemento("pendientes-lista");
        lista.replaceChildren();
        for (const [operacion, intento] of pendientes) {
            const fila = document.createElement("li");
            fila.className = "mb-2";
            const detalle = document.createElement("p");
            detalle.className = "mb-1";
            if (!intento) {
                detalle.textContent = `${operaciones[operacion]} · el intento guardado requiere revisión.`;
            } else {
                const pedido = JSON.parse(intento.cuerpo);
                const importe = pedido.efectivo_inicial ?? pedido.importe ?? pedido.efectivo_contado;
                const sesion = intento.sesion ? ` · Sesión #${intento.sesion}` : "";
                const resultado = intento.confirmada ? "Operación confirmada. Queda una copia guardada."
                    : intento.conflicto ? "Clave en conflicto. Revisa los registros." : "Resultado sin confirmar.";
                detalle.textContent = `${operaciones[operacion]}${sesion} · ${moneda.format(importe)} · ${resultado}`;
            }
            const acciones = document.createElement("div");
            acciones.className = "d-flex flex-wrap gap-2";
            if (intento && !intento.conflicto && !intento.confirmada) {
                acciones.append(boton("Reintentar", () => enviar(intento, true), "btn-primary"));
            }
            acciones.append(boton("Resolver tras revisar", () => reconciliar(operacion), "btn-outline-secondary"));
            fila.append(detalle, acciones);
            lista.append(fila);
        }
    }

    async function cargarPendientes() {
        for (const operacion of Object.keys(operaciones)) {
            let guardado;
            try {
                await recuperacion.cargar(claveLocal(operacion));
                guardado = recuperacion.getItem(claveLocal(operacion));
            } catch {
                almacenamientoDisponible = false;
                avisar("Habilita el almacenamiento de sesión para iniciar o recuperar operaciones de caja.", false);
                return;
            }
            if (guardado === null) continue;
            try {
                const intento = JSON.parse(guardado);
                if (intento.cuenta !== cuenta || intento.operacion !== operacion || !uuid.test(intento.clave)
                    || typeof intento.cuerpo !== "string" || !cuerpoValido(operacion, JSON.parse(intento.cuerpo))
                    || (operacion === "apertura" ? intento.sesion !== null : !idValido(intento.sesion))) {
                    throw new Error("Intento inválido");
                }
                if (!Array.isArray(intento.metricas) || !intento.metricas.every(fila =>
                    Array.isArray(fila) && esTexto(fila[0]) && /^-?\d+$/.test(fila[1]) && typeof fila[2] === "boolean"
                )) delete intento.metricas;
                pendientes.set(operacion, intento);
            } catch {
                pendientes.set(operacion, null);
            }
        }
    }

    async function retirar(operacion) {
        await recuperacion.removeItem(claveLocal(operacion));
        pendientes.delete(operacion);
    }

    async function reconciliar(operacion) {
        if (ocupado) return;
        const aceptada = await stockexConfirmar({
            titulo: "Resolver intento de caja",
            detalle: "Verifica el resultado en la caja, los movimientos o el historial. Al continuar, se quitará el intento guardado en esta pestaña.",
            accion: "Confirmar revisión",
        });
        if (!aceptada || ocupado || !pendientes.has(operacion)) return;
        try {
            await retirar(operacion);
        } catch {
            avisar("No se pudo actualizar el almacenamiento de esta pestaña.");
            return;
        }
        requiereActualizar = true;
        actualizar();
    }

    function guardar(operacion, datos, sesion, metricas) {
        if (ocupado || pendientes.size || !almacenamientoDisponible) return;
        let intento;
        try {
            intento = {cuenta, operacion, sesion, clave: uuidV4(), cuerpo: JSON.stringify(datos)};
            if (metricas) intento.metricas = metricas;
            recuperacion.setItem(claveLocal(operacion), JSON.stringify(intento));
        } catch {
            avisar("No se pudo guardar el intento en esta pestaña. Revisa el almacenamiento de sesión.");
            return;
        }
        pendientes.set(operacion, intento);
        enviar(intento);
    }

    function mostrarCambios(anterior) {
        const lista = elemento("diferencias");
        lista.replaceChildren();
        const nuevos = new Map(estado.metricas.map(([nombre, valor]) => [nombre, valor]));
        for (const [nombre, antes, importe] of anterior ?? []) {
            const ahora = nuevos.get(nombre);
            if (ahora === undefined || antes === ahora) continue;
            const formato = importe ? moneda : numero;
            const fila = document.createElement("li");
            fila.textContent = `${nombre} pasó de ${formato.format(BigInt(antes))} a ${formato.format(BigInt(ahora))}.`;
            lista.append(fila);
        }
        if (!lista.children.length) {
            const fila = document.createElement("li");
            fila.textContent = "Revisa los importes y cantidades del resumen actualizado.";
            lista.append(fila);
        }
        elemento("cambios").hidden = false;
        elemento("cambios").focus();
    }

    async function obtenerResumen(control) {
        const respuesta = await fetch(raiz.dataset.resumen, {
            credentials: "same-origin", cache: "no-store", redirect: "error",
            signal: stockexSignal(12_000, control.signal),
        });
        if (!respuesta.ok) throw new Error("Consulta rechazada");
        const documento = new DOMParser().parseFromString(await respuesta.text(), "text/html");
        if (control.signal.aborted) return;
        const fragmento = documento.querySelector("[data-estado-caja]");
        const nuevo = leerEstado(fragmento);
        const otraSesion = nuevo.id !== estado.id;
        const revisionCambiada = propuesta && (otraSesion || propuesta.datos.huella !== nuevo.huella);
        const detalleAbierto = [...resumen.querySelectorAll(".caja-detalles details")].map(detalle => detalle.open);
        focoTrasConsulta = document.activeElement?.dataset.cajaAccion ?? focoTrasConsulta;
        estado = nuevo;
        resumen.replaceChildren(fragmento);
        if (revisionCambiada) {
            if (!otraSesion) {
                comparar = {sesion: propuesta.sesion, cuerpo: JSON.stringify(propuesta.datos), metricas: propuesta.metricas};
            }
            propuesta = null;
            dialogo.close();
        }
        if (otraSesion) {
            for (const formulario of formularios) {
                if (formulario.dataset.operacion === "apertura") continue;
                formulario.closest("dialog").close();
                limpiarFormulario(formulario);
            }
            if (contado) elemento("cambios").hidden = true;
        } else {
            resumen.querySelectorAll(".caja-detalles details").forEach((detalle, indice) => {
                detalle.open = detalleAbierto[indice] ?? false;
            });
        }
        if (comparar) {
            if (estado.id === comparar.sesion) {
                const datos = JSON.parse(comparar.cuerpo);
                contado.value = numero.format(datos.efectivo_contado);
                elemento("observaciones-cierre").value = datos.observaciones;
                abrirFormulario("cierre");
                mostrarCambios(comparar.metricas);
            } else {
                avisar("Esta caja ya no está activa. Puedes consultar el resultado en el historial si tienes acceso.");
            }
            comparar = null;
        }
        requiereActualizar = false;
        elemento("recuperar-estado").hidden = true;
        if (contado) elemento("exito-estado").hidden = true;
    }

    function programarConsulta() {
        clearTimeout(demora);
        if (!consultaPendiente || ocupado || document.hidden || sesionPendiente()) return;
        demora = setTimeout(actualizar, 100);
    }

    function solicitarConsulta(tipo) {
        consultaPendiente = true;
        if (tipo === "caja") requiereActualizar = true;
        controlConsulta?.abort();
        mostrarEstado();
        programarConsulta();
    }

    async function refrescar() {
        consultaPendiente = false;
        const control = new AbortController();
        controlConsulta = control;
        try {
            await obtenerResumen(control);
        } catch {
            if (control.signal.aborted) return;
            const texto = "No se pudo verificar el estado de la caja. Reintenta la consulta.";
            elemento("estado-mensaje").textContent = texto;
            elemento("recuperar-estado").hidden = false;
            if (requiereActualizar) {
                const modal = raiz.querySelector("dialog[open]:not(#caja-exito)");
                if (modal) {
                    propuesta = null;
                    modal.close();
                    focoTrasConsulta = "reintentar-estado";
                }
            }
            if (elemento("exito")?.open) {
                elemento("exito-estado").textContent = "El cierre está confirmado. Queda por verificar el estado actual de la caja.";
                elemento("exito-estado").hidden = false;
            }
        } finally {
            controlConsulta = null;
        }
    }

    function establecerOcupado(valor) {
        ocupado = valor;
        mostrarEstado();
        mostrarPendientes();
        if (!ocupado) {
            if (focoTrasConsulta === "reintentar-estado") elemento("reintentar-estado").focus();
            else if (focoTrasConsulta && document.activeElement === document.body) volverAlEstado(focoTrasConsulta);
            focoTrasConsulta = null;
            programarConsulta();
        }
    }

    async function actualizar(evento) {
        evento?.preventDefault();
        if (ocupado || sesionPendiente()) return;
        establecerOcupado(true);
        await refrescar();
        establecerOcupado(false);
    }

    function presentarEstadoConfirmado(abierta) {
        estado = {abierta, cuenta};
        resumen.replaceChildren(elemento(abierta ? "estado-abierto" : "estado-cerrado").content.cloneNode(true));
        mostrarEstado();
    }

    function mostrarCierre(resultado, instantanea, diferenciaExacta, intento) {
        const {resumen: cierre} = resultado;
        if (instantanea) {
            elemento("confirmado-datos").replaceChildren(instantanea);
            elemento("confirmado").open = false;
            elemento("confirmado").hidden = false;
        }
        const comprobante = elemento("exito-comprobante");
        if (comprobante) comprobante.href = destino(raiz.dataset.detalle, resultado.id);
        elemento("exito-contado").textContent = moneda.format(resultado.efectivo_contado);
        const esperado = intento.metricas?.find(([etiqueta]) => etiqueta === "Efectivo esperado")?.[1];
        const diferencia = diferenciaExacta ?? (Number.isSafeInteger(cierre.diferencia) ? cierre.diferencia
            : esperado === undefined ? null : BigInt(resultado.efectivo_contado) - BigInt(esperado));
        elemento("exito-diferencia").textContent = diferencia === null
            ? "Consulta el comprobante o el detalle del cierre." : moneda.format(diferencia);
        elemento("exito-clasificacion").textContent = clasificaciones[cierre.clasificacion];
        elemento("exito-estado").hidden = true;
        elemento("exito").showModal();
    }

    function limpiarFormulario(formulario) {
        formulario.reset();
        for (const campo of formulario.querySelectorAll("input, textarea")) {
            campo.setCustomValidity("");
            mostrarErrorCampo(campo, "");
        }
    }

    async function enviar(intento, recuperando = false) {
        if (ocupado || pendientes.get(intento.operacion) !== intento || intento.conflicto) return;
        const {operacion, sesion} = intento;
        const ruta = operacion === "apertura" ? raiz.dataset.apertura
            : destino(operacion === "cierre" ? raiz.dataset.cierre : raiz.dataset.movimiento, sesion);
        avisar("");
        mensaje.classList.remove("text-success");
        mensaje.textContent = recuperando ? "Consultando el resultado…" : mensajesProcesamiento[operacion];
        establecerOcupado(true);
        try {
            await recuperacion.respaldar(claveLocal(operacion));
            const respuesta = await fetch(ruta, {
                method: "POST", credentials: "same-origin", redirect: "manual",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
                    "X-Stockex-Account": cuenta,
                    "Idempotency-Key": intento.clave,
                },
                body: intento.cuerpo,
                signal: stockexSignal(12_000),
            });
            mensaje.textContent = "";
            const {status} = respuesta;
            if (respuesta.type === "opaqueredirect" || status === 401 || status === 403) {
                avisar("Resultado sin confirmar. Vuelve a abrir Caja con la misma cuenta y reintenta.");
                return;
            }
            if (!respuesta.headers.get("Content-Type")?.includes("application/json")) throw new Error("Respuesta inesperada");
            let diferenciaExacta;
            const datos = JSON.parse(await respuesta.text(), (campo, valor, contexto) => {
                if (campo === "diferencia" && /^-?\d+$/.test(contexto?.source ?? "")) {
                    diferenciaExacta = BigInt(contexto.source);
                }
                return valor;
            });
            if ([200, 201].includes(status) && confirmacionValida(datos, status, cuenta, intento)) {
                let instantanea;
                if (operacion === "cierre" && !raiz.dataset.detalle) {
                    const documento = new DOMParser().parseFromString(datos.instantanea_html, "text/html");
                    instantanea = documento.querySelector("[data-instantanea-caja]");
                    if (!instantanea) throw new Error("Falta la instantánea confirmada");
                }
                requiereActualizar = true;
                try {
                    await retirar(operacion);
                } catch {
                    intento.confirmada = true;
                    avisar("La operación se confirmó. Quedó una copia guardada en esta pestaña.", false);
                }
                mostrarPendientes();
                mensaje.classList.add("text-success");
                mensaje.textContent = mensajesConfirmacion[operacion];
                const tipoFormulario = accionesMovimiento[operacion] ? "movimiento" : operacion;
                const formulario = formularios.find(f => f.dataset.operacion === tipoFormulario);
                if (formulario) limpiarFormulario(formulario);
                if (operacion === "cierre") {
                    if (estado.id === sesion || !estado.abierta) presentarEstadoConfirmado(false);
                    mostrarCierre(datos, instantanea, diferenciaExacta, intento);
                } else {
                    if (operacion === "apertura" && !datos.repetida && !estado.abierta) presentarEstadoConfirmado(true);
                    mensaje.focus();
                }
                avisarCambioVentasCaja(operacion === "apertura" || operacion === "cierre" ? "caja" : "ventas");
                await refrescar();
            } else if (status === 409 && datos.error === "clave_en_conflicto") {
                intento.conflicto = true;
                recuperacion.setItem(claveLocal(operacion), JSON.stringify(intento));
                await recuperacion.respaldar(claveLocal(operacion));
                avisar("La clave corresponde a otros datos. Revisa los registros antes de resolver el intento.");
            } else if (rechazos.get(status)?.has(datos.error)) {
                await retirar(operacion);
                if (operacion === "cierre" && datos.error === "resumen_cambiado") {
                    comparar = intento;
                    requiereActualizar = true;
                    await refrescar();
                } else {
                    avisar(datos.mensaje || "El servidor rechazó la operación.");
                    if (["caja_abierta", "caja_cerrada", "operacion_retirada"].includes(datos.error)) {
                        requiereActualizar = true;
                        await refrescar();
                    }
                }
            } else {
                throw new Error("Resultado inconcluyente");
            }
        } catch {
            mensaje.textContent = "";
            avisar("Resultado sin confirmar. Usa Reintentar para recuperar la misma solicitud.");
        } finally {
            establecerOcupado(false);
        }
    }

    for (const formulario of formularios) {
        const operacion = formulario.dataset.operacion;
        const campo = formulario.querySelector("[data-maximo]");
        const texto = formulario.querySelector("textarea");
        protegerBorradorStockex(formulario, () =>
            (formulario.closest("dialog").open || (operacion === "cierre" && dialogo.open))
            && [campo, texto].some(control => control.value !== control.defaultValue));
        const minimo = operacion === "movimiento" ? 1 : 0;
        const errorImporte = `Ingresa un entero entre ${numero.format(minimo)} y ${numero.format(Number(campo.dataset.maximo))} pesos.`;
        const errorNota = operacion === "cierre" ? "Explica la diferencia en las observaciones." : "Indica el motivo del movimiento.";
        campo.addEventListener("invalid", () => mostrarErrorCampo(campo, errorImporte));
        texto.addEventListener("invalid", () => mostrarErrorCampo(texto, errorNota));
        restringirEntradaNumerica(campo, {
            conMiles: true,
            maximo: Number(campo.dataset.maximo),
            avisar: invalido => {
                if (invalido) mostrarErrorCampo(campo, "Ingresa pesos enteros. Usa puntos solo para separar miles.");
            },
            actualizar() {

            campo.setCustomValidity("");
            mostrarErrorCampo(campo, campo.value && leerImporte(campo, minimo) === null ? errorImporte : "");
            if (campo === contado) {
                texto.setCustomValidity("");
                mostrarDiferencia();
                if (!texto.required) mostrarErrorCampo(texto, "");
            }
            },
        });
        texto.addEventListener("input", () => {
            texto.setCustomValidity("");
            mostrarErrorCampo(texto, texto.required && texto.value && !recortar(texto.value) ? errorNota : "");
        });
        campo.addEventListener("blur", () => {
            const importe = leerImporte(campo, minimo);
            if (importe !== null) campo.value = numero.format(importe);
        });
        formulario.addEventListener("submit", evento => {
            evento.preventDefault();
            if (formulario.querySelector("fieldset").disabled) return;
            const importe = leerImporte(campo, minimo);
            if (importe === null) {
                campo.setCustomValidity(errorImporte);
                campo.reportValidity();
                return;
            }
            const nota = recortar(texto.value);
            if ((texto.required && !nota) || nota.length > Number(texto.maxLength) || nota.includes("\0")) {
                texto.setCustomValidity(errorNota);
                texto.reportValidity();
                return;
            }
            avisar("");
            mensaje.textContent = "";
            const panel = formulario.closest("dialog");
            if (operacion === "apertura") {
                panel.close();
                guardar(operacion, {efectivo_inicial: importe, observaciones: nota}, null);
            } else if (operacion === "movimiento") {
                panel.close();
                guardar(movimientoTipo, {tipo: movimientoTipo, importe, motivo: nota}, estado.id);
            } else {
                propuesta = {
                    datos: {efectivo_contado: importe, observaciones: nota, huella: estado.huella},
                    sesion: estado.id,
                    metricas: estado.metricas,
                };
                const diferencia = diferenciaActual();
                elemento("revision-contado").textContent = moneda.format(importe);
                elemento("revision-esperado").textContent = moneda.format(BigInt(estado.esperado));
                elemento("revision-diferencia").textContent = moneda.format(diferencia);
                elemento("revision-conciliacion").textContent = clasificaciones[clasificar(diferencia)];
                panel.close();
                dialogo.showModal();
                mostrarEstado();
            }
        });
    }

    function volverAlConteo() {
        propuesta = null;
        dialogo.close();
        abrirFormulario("cierre");
    }

    elemento("volver")?.addEventListener("click", volverAlConteo);
    dialogo?.addEventListener("cancel", evento => {
        evento.preventDefault();
        volverAlConteo();
    });
    elemento("confirmar")?.addEventListener("click", () => {
        if (!dialogo.open || !propuesta || requiereActualizar || sesionPendiente()) return;
        const cierre = propuesta;
        propuesta = null;
        dialogo.close();
        guardar("cierre", cierre.datos, cierre.sesion, cierre.metricas);
    });
    elemento("exito")?.addEventListener("close", () => volverAlEstado(estado.abierta ? "cierre" : "apertura"));
    elemento("actualizar").addEventListener("click", actualizar);
    elemento("reintentar-estado").addEventListener("click", actualizar);
    escucharCambiosVentasCaja(solicitarConsulta);
    window.addEventListener("stockex:sesion-validada", solicitarConsulta);
    document.addEventListener("visibilitychange", () => {
        if (document.hidden && controlConsulta) {
            consultaPendiente = true;
            controlConsulta.abort();
        }
    });
    window.addEventListener("pagehide", evento => {
        if (evento.persisted) raiz.hidden = true;
    });
    window.addEventListener("pageshow", evento => {
        if (evento.persisted) window.location.reload();
    });
    establecerOcupado(true);
    await cargarPendientes();
    establecerOcupado(false);
    mostrarEstado();
    mostrarPendientes();
}

document.querySelectorAll("[data-gestion-caja]").forEach(montarCaja);
