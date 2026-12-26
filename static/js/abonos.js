import {recuperacion} from "./recuperacion-web.js";
import {recortar, uuidV4} from "./solicitud-financiera.js";
import {mostrarErrorCampo} from "./validacion-formularios.js";

const clp = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const metodos = new Map([["efectivo", "Efectivo"], ["tarjeta", "Tarjeta"], ["transferencia", "Transferencia"]]);
const idValido = id => Number.isSafeInteger(id) && id > 0;
const uuidValido = clave => typeof clave === "string" && /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/i.test(clave);
const montoValido = monto => Number.isSafeInteger(monto) && monto > 0 && monto <= 999_999_999_999;
const rechazosDefinitivos = new Map([
    [410, new Set(["operacion_retirada"])],
    [400, new Set(["json_invalido", "campos_invalidos", "entero_invalido", "texto_invalido", "metodo_pago_invalido", "uuid_invalido"])],
    [404, new Set(["cuenta_no_encontrada"])],
    [409, new Set(["cuenta_no_pagable", "cuenta_inconsistente", "abono_supera_saldo", "caja_no_abierta", "sesion_requerida", "sesion_cambiada"])],
]);

function cuerpoValido(datos) {
    return datos && montoValido(datos.importe) && metodos.has(datos.metodo_pago)
        && (!("sesion_caja_id" in datos) || idValido(datos.sesion_caja_id))
        && typeof datos.referencia === "string" && typeof datos.observaciones === "string";
}

function reciboValido(respuesta, status, intento) {
    const datos = JSON.parse(intento.cuerpo);
    return respuesta && idValido(respuesta.id)
        && String(respuesta.cuenta_id) === intento.cuenta
        && respuesta.importe === datos.importe && respuesta.metodo_pago === datos.metodo_pago
        && String(respuesta.usuario_id) === intento.usuario && idValido(respuesta.sesion_caja_id)
        && (datos.sesion_caja_id === undefined || respuesta.sesion_caja_id === datos.sesion_caja_id)
        && typeof respuesta.fecha_registro === "string" && Number.isFinite(Date.parse(respuesta.fecha_registro))
        && /^\d{4}-\d{2}-\d{2}$/.test(respuesta.fecha_pago)
        && respuesta.referencia === datos.referencia && respuesta.observaciones === datos.observaciones
        && respuesta.repetida === (status === 200);
}

async function montarAbonos(raiz) {
    const porId = nombre => raiz.querySelector("#abono-" + nombre);
    const formulario = porId("formulario");
    const campos = formulario.querySelector("fieldset");
    const dialogo = porId("confirmacion");
    const cuerpo = dialogo.querySelector(".stockex-dialogo-cuerpo");
    const esPanel = "panel" in raiz.dataset;
    const datosCuenta = () => raiz.querySelector("#fiados-datos-cuenta");
    const selector = porId("cuenta");
    const masCuentas = porId("mas-cuentas");
    const avisoConsulta = porId("consulta");
    let origen, sesionPanel, cursor, carga;
    const seleccion = () => esPanel ? {
        cuenta: selector.value, saldo: selector.selectedOptions[0]?.dataset.saldo,
        sesionCaja: sesionPanel, pagable: selector.value ? "true" : "false",
    } : datosCuenta().dataset;
    const usuario = raiz.dataset.usuario;
    const almacenamiento = `stockex.abono.pendiente.v1.${usuario}`;
    const importe = porId("importe");
    const revisar = porId("revisar");
    const registrar = raiz.querySelector("#registrar-abono");
    const revision = porId("revision");
    const titulo = porId("titulo");
    const editarAcciones = porId("editar-acciones");
    const confirmarAcciones = porId("confirmar-acciones");
    const estado = porId("estado");
    const error = porId("error");
    let pendiente, borrador, enviando = false, desactualizado = false, desconocido = false;

    function montoIngresado() {
        const texto = importe.value.trim();
        return /^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(texto) ? Number(texto.replaceAll(".", "")) : NaN;
    }

    function mostrarProyeccion(mostrarVacio = false) {
        const monto = montoIngresado();
        const saldo = Number(seleccion().saldo);
        const valido = montoValido(monto) && monto <= saldo;
        let mensaje = "";
        if (!campos.disabled && (importe.value.trim() || mostrarVacio)) {
            if (!montoValido(monto)) mensaje = "Ingresa un importe entero positivo en pesos.";
            else if (monto > saldo) mensaje = `El abono no puede superar el saldo pendiente de ${clp.format(saldo)}.`;
        }
        mostrarErrorCampo(importe, mensaje);
        porId("proyectado").textContent = valido ? clp.format(saldo - monto) : "—";
        return valido;
    }

    function mostrarEstado() {
        const {sesionCaja, pagable, cuenta} = seleccion();
        const bloqueado = enviando || Boolean(pendiente) || desconocido || desactualizado;
        campos.disabled = revisar.disabled = bloqueado || Boolean(carga) || (esPanel && !dialogo.open)
            || !idValido(Number(sesionCaja)) || pagable !== "true";
        if (esPanel) {
            raiz.querySelectorAll("[data-abono-cliente]").forEach(boton => { boton.disabled = bloqueado; });
            selector.disabled = Boolean(carga) || bloqueado;
            masCuentas.disabled = selector.disabled;
        } else {
            registrar.disabled = campos.disabled;
        }
        const actualizarBoton = porId("actualizar");
        actualizarBoton.hidden = esPanel && !desactualizado;
        actualizarBoton.textContent = esPanel ? "Reintentar actualización del listado"
            : desactualizado ? "Reintentar actualización de saldo e historial" : "Actualizar saldo e historial";
        const coincide = Boolean(pendiente) && (esPanel || pendiente.cuenta === cuenta);
        porId("reintentar").hidden = !coincide || Boolean(pendiente?.conflicto);
        porId("reintentar").disabled = enviando;
        porId("conciliar").hidden = !(desconocido || (coincide && pendiente?.conflicto));
        porId("conciliar").disabled = enviando;
        const enlace = porId("ir-pendiente");
        enlace.hidden = !pendiente || (!esPanel && coincide);
        if (!enlace.hidden) {
            const url = new URL(raiz.dataset.cuentaUrl.replace("/0/", `/${pendiente.cuenta}/`), location.href);
            if (esPanel) {
                url.searchParams.set("lista", location.search.slice(1));
                if (idValido(Number(pendiente.ficha))) url.searchParams.set("ficha", pendiente.ficha);
            }
            enlace.href = url;
        }
        formulario.setAttribute("aria-busy", String(enviando));
        revisar.textContent = enviando ? "Procesando abono…" : esPanel ? "Confirmar abono" : "Revisar abono";
        mostrarProyeccion();
    }

    function mostrarEdicion() {
        titulo.textContent = "Registrar abono";
        porId("etiqueta-saldo").textContent = "Saldo vigente de la cuenta";
        formulario.hidden = editarAcciones.hidden = false;
        revision.hidden = confirmarAcciones.hidden = true;
        borrador = null;
    }

    function abrirEdicion() {
        if (campos.disabled || dialogo.open) return;
        mostrarEdicion();
        mostrarSaldo();
        mostrarProyeccion();
        dialogo.showModal();
        ajustarDialogo();
        porId("cancelar").focus();
    }

    function mostrarSaldo() {
        const {saldo, sesionCaja} = seleccion();
        porId("saldo").textContent = saldo ? clp.format(Number(saldo)) : "—";
        porId("sesion").textContent = sesionCaja ? `#${sesionCaja}` : "—";
    }

    function mostrarConsulta(texto) {
        avisoConsulta.textContent = texto;
        avisoConsulta.hidden = !texto;
    }

    async function cargarCuentas(inicial) {
        const intento = new AbortController();
        carga = intento;
        mostrarConsulta("Consultando cuentas…");
        mostrarEstado();
        try {
            const url = new URL(origen.dataset.cuentas, location.href);
            url.searchParams.set("pagables", "1");
            if (!inicial) url.searchParams.set("antes_de", cursor);
            const respuesta = await fetch(url, {
                credentials: "same-origin", redirect: "error",
                signal: stockexSignal(12_000, intento.signal),
                headers: {"X-Stockex-Account": usuario},
            });
            if (!respuesta.ok) throw new Error("Consulta rechazada");
            const datos = await respuesta.json();
            if (carga !== intento) return;
            if (String(datos.usuario_id) !== usuario || String(datos.cliente_id) !== origen.dataset.abonoCliente
                || !datos.cuentas.every(cuenta => idValido(cuenta.id) && montoValido(cuenta.saldo))) {
                throw new Error("Consulta inesperada");
            }
            if (inicial) sesionPanel = datos.sesion_caja_id;
            const cajaCambio = datos.sesion_caja_id !== sesionPanel;
            if (cajaCambio) sesionPanel = null;
            cursor = datos.antes_de;
            masCuentas.hidden = !cursor || cajaCambio;
            if (inicial && (datos.cuentas.length > 1 || cursor)) {
                selector.add(new Option("Elige una cuenta", ""));
            }
            for (const cuenta of datos.cuentas) {
                const opcion = new Option(`${cuenta.numero_documento} · ${clp.format(cuenta.saldo)}`, cuenta.id);
                opcion.dataset.saldo = cuenta.saldo;
                selector.add(opcion);
            }
            porId("cuentas").hidden = !selector.options.length;
            const mensaje = cajaCambio ? "Tu caja cambió. Vuelve a abrir el diálogo."
                : !sesionPanel ? "Abre Mi caja para registrar el abono."
                : !selector.options.length ? "Este cliente no tiene cuentas disponibles para abonar." : "";
            mostrarConsulta(mensaje);
            mostrarSaldo();
        } catch {
            if (carga === intento) mostrarConsulta("No se pudieron consultar las cuentas. Vuelve a intentarlo.");
        } finally {
            if (carga === intento) {
                carga = null;
                mostrarEstado();
                if (!inicial && masCuentas.hidden) selector.focus();
            }
        }
    }

    function abrirPanel(boton) {
        if (boton.disabled || dialogo.open) return;
        origen = boton;
        sesionPanel = cursor = null;
        selector.replaceChildren();
        porId("cuentas").hidden = masCuentas.hidden = true;
        porId("cliente").textContent = boton.dataset.nombre;
        formulario.reset();
        formulario.querySelector("details").open = false;
        mostrarEdicion();
        mostrarSaldo();
        dialogo.showModal();
        ajustarDialogo();
        cargarCuentas(true);
    }

    function ajustarDialogo() {
        const vista = window.visualViewport;
        if (!vista || !dialogo.open) return;
        dialogo.style.setProperty("--abono-vista-x", `${vista.offsetLeft + vista.width / 2}px`);
        dialogo.style.setProperty("--abono-vista-y", `${vista.offsetTop + vista.height / 2}px`);
        dialogo.style.setProperty("--abono-vista-ancho", `${vista.width}px`);
        dialogo.style.setProperty("--abono-vista-alto", `${vista.height}px`);
    }

    function avisar(texto) {
        error.textContent = texto;
        error.focus();
    }

    async function leerIntento() {
        try {
            await recuperacion.cargar(almacenamiento);
            const guardado = recuperacion.getItem(almacenamiento);
            if (guardado === null) return;
            const intento = JSON.parse(guardado);
            if (intento.usuario !== usuario || typeof intento.cuenta !== "string"
                || !/^\d+$/.test(intento.cuenta) || !idValido(Number(intento.cuenta))
                || !uuidValido(intento.clave) || typeof intento.cuerpo !== "string"
                || !cuerpoValido(JSON.parse(intento.cuerpo))) throw new Error("Intento inválido");
            pendiente = intento;
            if (!esPanel && intento.cuenta === seleccion().cuenta) {
                const datos = JSON.parse(intento.cuerpo);
                importe.value = datos.importe;
                for (const campo of ["metodo_pago", "referencia", "observaciones"]) {
                    formulario.elements[campo].value = datos[campo];
                }
            }
            estado.textContent = intento.conflicto ? "La operación requiere conciliación."
                : "Hay un abono sin confirmar. Reintenta con la misma solicitud.";
        } catch {
            desconocido = true;
            avisar("No fue posible leer el abono guardado. Revisa el historial antes de conciliar.");
        }
    }

    function guardar(intento) {
        recuperacion.setItem(almacenamiento, JSON.stringify(intento));
        pendiente = intento;
    }

    async function retirar() {
        await recuperacion.removeItem(almacenamiento);
        pendiente = null;
        desconocido = false;
    }

    async function actualizar() {
        const url = new URL(location.href);
        url.searchParams.set("fragmento", "abono");
        if (!esPanel) url.searchParams.delete("abonos_antes_de");
        const respuesta = await fetch(url, {
            credentials: "same-origin", redirect: "error", signal: stockexSignal(12_000),
            headers: {"X-Stockex-Account": usuario},
        });
        if (!respuesta.ok) throw new Error("Consulta rechazada");
        const fragmento = new DOMParser().parseFromString(await respuesta.text(), "text/html");
        if (esPanel) {
            const listado = fragmento.querySelector("#fiados-listado");
            const indicadores = fragmento.querySelector("#fiados-indicadores");
            if (listado?.dataset.usuario !== usuario || !indicadores || !idValido(Number(listado.dataset.pagina))) {
                throw new Error("Consulta inesperada");
            }
            indicadores.querySelector("details").open = raiz.querySelector("#fiados-indicadores details").open;
            raiz.querySelector("#fiados-indicadores").replaceWith(indicadores);
            raiz.querySelector("#fiados-listado").replaceWith(listado);
            const actual = new URL(location.href);
            if (actual.searchParams.has("page")) {
                actual.searchParams.set("page", listado.dataset.pagina);
                history.replaceState(history.state, "", actual);
            }
        } else {
            const datos = fragmento.querySelector("#fiados-datos-cuenta");
            const pagos = fragmento.querySelector("#fiados-pagos");
            if (datos?.dataset.cuenta !== seleccion().cuenta || datos.dataset.usuario !== usuario || !pagos) {
                throw new Error("Consulta inesperada");
            }
            datosCuenta().replaceWith(datos);
            raiz.querySelector("#fiados-pagos").replaceWith(pagos);
        }
        desactualizado = false;
    }

    async function enviar() {
        if (enviando || !pendiente || pendiente.conflicto || (!esPanel && pendiente.cuenta !== seleccion().cuenta)) return;
        const intento = pendiente;
        enviando = true;
        error.textContent = "";
        estado.textContent = "Enviando abono…";
        mostrarEstado();
        try {
            await recuperacion.respaldar(almacenamiento);
            const url = esPanel ? raiz.dataset.url.replace("/0/", `/${intento.cuenta}/`) : raiz.dataset.url;
            const respuesta = await fetch(url, {
                method: "POST", credentials: "same-origin", redirect: "manual",
                signal: stockexSignal(12_000),
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
                    "Idempotency-Key": intento.clave, "X-Stockex-Account": usuario,
                },
                body: intento.cuerpo,
            });
            const {status} = respuesta;
            if ([401, 403].includes(status) || respuesta.type === "opaqueredirect") {
                estado.textContent = "";
                avisar("Abono sin confirmar. Vuelve a iniciar sesión con la misma cuenta y reintenta.");
                return;
            }
            if (!respuesta.headers.get("Content-Type")?.includes("application/json")) {
                throw new Error("Respuesta inesperada");
            }
            const datos = await respuesta.json();
            if ([200, 201].includes(status) && reciboValido(datos, status, intento)) {
                await retirar();
                formulario.reset();
                estado.textContent = status === 200 ? "Abono recuperado. Ya estaba registrado." : "Abono confirmado.";
                if (esPanel) estado.textContent += ` Importe registrado: ${clp.format(datos.importe)}.`;
                desactualizado = true;
                try {
                    await actualizar();
                    estado.focus();
                } catch {
                    avisar(esPanel ? "El abono está confirmado. Reintenta la actualización del listado."
                        : "El abono está confirmado. Actualiza el saldo y el historial para ver el resultado.");
                }
            } else if (status === 409 && datos.error === "clave_en_conflicto") {
                guardar({...intento, conflicto: true});
                await recuperacion.respaldar(almacenamiento);
                estado.textContent = "";
                avisar("La clave está asociada a otros datos. Revisa el historial antes de conciliar.");
            } else if (rechazosDefinitivos.get(status)?.has(datos.error)) {
                await retirar();
                estado.textContent = "";
                avisar(datos.mensaje ?? "El servidor rechazó el abono.");
                if ([404, 409].includes(status)) {
                    desactualizado = true;
                    await actualizar().catch(() => {
                        avisar(esPanel ? "El abono fue rechazado. Actualiza el listado antes de continuar."
                            : "El abono fue rechazado. Actualiza el saldo y el historial antes de continuar.");
                    });
                }
            } else {
                throw new Error("Resultado no confirmado");
            }
        } catch {
            estado.textContent = "";
            avisar("Abono sin confirmar. Reintenta con la misma clave y los mismos datos.");
        } finally {
            enviando = false;
            mostrarEstado();
        }
    }

    if (esPanel) {
        raiz.addEventListener("click", evento => {
            const boton = evento.target.closest("[data-abono-cliente]");
            if (boton) abrirPanel(boton);
        });
        selector.addEventListener("change", () => {
            importe.value = "";
            mostrarSaldo();
            mostrarEstado();
        });
        masCuentas.addEventListener("click", () => cargarCuentas(false));
    } else {
        registrar.addEventListener("click", abrirEdicion);
    }
    function mantenerCampoVisible() {
        const foco = document.activeElement;
        if (!dialogo.open || !cuerpo.contains(foco)) return;
        const zona = cuerpo.getBoundingClientRect();
        const campo = foco.getBoundingClientRect();
        if (campo.top < zona.top) cuerpo.scrollTop += campo.top - zona.top - 8;
        else if (campo.bottom > zona.bottom) cuerpo.scrollTop += campo.bottom - zona.bottom + 8;
    }
    new ResizeObserver(mantenerCampoVisible).observe(cuerpo);
    window.addEventListener("resize", ajustarDialogo);
    window.visualViewport?.addEventListener("scroll", ajustarDialogo);
    window.visualViewport?.addEventListener("resize", ajustarDialogo);
    porId("cancelar").addEventListener("click", () => dialogo.close());
    dialogo.addEventListener("close", () => {
        carga?.abort();
        carga = null;
        mostrarEdicion();
        mostrarEstado();
        if (!enviando && !error.textContent) (esPanel ? origen : registrar)?.focus();
    });
    importe.addEventListener("input", () => mostrarProyeccion());
    porId("completo").addEventListener("click", () => {
        importe.value = seleccion().saldo;
        mostrarProyeccion();
        importe.focus();
    });
    formulario.addEventListener("submit", evento => {
        evento.preventDefault();
        if (campos.disabled) return;
        const monto = montoIngresado();
        const saldo = Number(seleccion().saldo);
        if (!mostrarProyeccion(true)) {
            importe.focus();
            return;
        }
        const metodo = formulario.elements.metodo_pago.value;
        const sesionId = Number(seleccion().sesionCaja);
        borrador = {
            sesion_caja_id: sesionId, importe: monto, metodo_pago: metodo,
            referencia: recortar(formulario.elements.referencia.value),
            observaciones: recortar(formulario.elements.observaciones.value),
        };
        if (esPanel) {
            confirmar();
            return;
        }
        porId("importe-revision").textContent = clp.format(monto);
        porId("metodo-revision").textContent = metodos.get(metodo);
        porId("saldo-revision").textContent = clp.format(saldo - monto);
        titulo.textContent = "Confirmar abono";
        porId("etiqueta-saldo").textContent = "Saldo anterior";
        formulario.hidden = editarAcciones.hidden = true;
        revision.hidden = confirmarAcciones.hidden = false;
        porId("volver").focus();
    });
    porId("volver").addEventListener("click", () => {
        mostrarEdicion();
        revisar.focus();
    });
    function confirmar() {
        if (!dialogo.open || !borrador || campos.disabled) return;
        try {
            guardar({
                usuario, cuenta: seleccion().cuenta, clave: uuidV4(), cuerpo: JSON.stringify(borrador),
                ...(esPanel ? {ficha: origen.dataset.abonoCliente} : {}),
            });
        } catch {
            dialogo.close();
            avisar("No se pudo guardar el intento en esta pestaña. Habilita el almacenamiento de sesión.");
            return;
        }
        dialogo.close();
        enviar();
    }
    porId("confirmar").addEventListener("click", confirmar);
    porId("reintentar").addEventListener("click", enviar);
    porId("conciliar").addEventListener("click", async () => {
        const aceptada = await stockexConfirmar({
            titulo: "Confirmar conciliación del abono",
            detalle: "Verifica el resultado con un responsable en el historial. Al continuar, se quitará el intento guardado en esta pestaña.",
            accion: "Confirmar conciliación",
        });
        if (!aceptada || enviando) return;
        try {
            await retirar();
            location.replace(location.href);
        } catch {
            avisar("No se pudo borrar el intento guardado.");
        }
    });
    porId("actualizar").addEventListener("click", async evento => {
        evento.preventDefault();
        if (enviando) return;
        enviando = true;
        mostrarEstado();
        try {
            await actualizar();
            error.textContent = "";
            if (esPanel) (estado.textContent ? estado : raiz.querySelector("#fiados-clientes")).focus();
        } catch {
            avisar(esPanel ? "No se pudo actualizar el listado. Verifica que tu sesión siga activa."
                : "No se pudo actualizar el saldo. Verifica que tu sesión siga activa.");
        } finally {
            enviando = false;
            mostrarEstado();
        }
    });

    window.addEventListener("pagehide", evento => { if (evento.persisted) raiz.hidden = true; });
    window.addEventListener("pageshow", evento => { if (evento.persisted) location.reload(); });
    enviando = true;
    mostrarEstado();
    await leerIntento();
    enviando = false;
    mostrarEstado();
    if (!esPanel && location.hash === "#registrar-abono") abrirEdicion();
}

document.querySelectorAll("[data-abonos]").forEach(montarAbonos);
