import {recortar, uuidV4} from "./solicitud-financiera.js";

const clp = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const clienteValido = cliente => cliente && Number.isSafeInteger(cliente.id) && cliente.id > 0
    && typeof cliente.nombre === "string" && (cliente.rut === null || typeof cliente.rut === "string");
const identificador = c => `Cliente #${String(c.id).padStart(4, "0")}`;
const consultaValida = consulta => consulta.length >= 2 || /^[\p{L}\p{N}]$/u.test(consulta);
const rechazosAlta = new Map([
    [400, new Set(["campos_invalidos", "cliente_invalido", "json_invalido", "uuid_invalido", "clave_invalida"])],
    [409, new Set(["rut_en_conflicto", "clave_en_conflicto", "clientes_coincidentes", "identidad_no_confirmada"])],
    [413, new Set(["payload_demasiado_grande"])],
    [415, new Set(["tipo_de_contenido_invalido"])],
]);

export function montarFiado(raiz, usuario, altaGuardada) {
    const elemento = nombre => raiz.querySelector("#pos-" + nombre);
    const panel = elemento("fiado");
    const campo = elemento("cliente-buscar");
    const lista = elemento("clientes");
    const aviso = elemento("clientes-estado");
    const vencimiento = elemento("fiado-vencimiento");
    const notas = elemento("fiado-notas");
    const dialogo = elemento("fiado-confirmacion");
    let cliente, saldo, buscandoSaldo, controlSaldo, controlBusqueda, temporizador;
    let resultados = [], opcionActiva = -1, confirmar, consultaMostrada, totalActual = 0;

    const headers = {"X-Stockex-Account": usuario};
    const etiqueta = c => `${c.nombre} · ${identificador(c)}${c.rut ? " · RUT " + c.rut : ""}`;
    const etiquetaResultado = c => etiqueta(c)
        + (c.telefono_final ? ` · Tel. •••• ${c.telefono_final}` : "")
        + ({exacta: " · Exacta", parcial: " · Parcial", aproximada: " · Aproximada"}[c.coincidencia] ?? "");
    const superaCredito = () => saldo?.limite_credito > 0
        && BigInt(saldo.saldo) + BigInt(totalActual) > BigInt(saldo.limite_credito);

    function actualizar(total) {
        totalActual = total ?? 0;
        if (!panel.dataset.saldo) return;
        let texto = buscandoSaldo ? "Consultando saldo…" : "Saldo no disponible.";
        if (saldo) {
            texto = `Saldo anterior ${clp.format(saldo.saldo)} · Saldo proyectado ${clp.format(BigInt(saldo.saldo) + BigInt(totalActual))} · `
                + (saldo.limite_credito === 0 ? "Sin tope de crédito."
                    : `Crédito disponible ${clp.format(Math.max(0, saldo.limite_credito - saldo.saldo))}.`);
            if (superaCredito()) {
                texto += " El total supera el límite de crédito. Ajusta la venta o actualiza el saldo.";
            }
        }
        elemento("cliente-saldo").textContent = texto;
        elemento("fiado-revision-saldo").textContent = texto;
        elemento("fiado-confirmar").disabled = Boolean(buscandoSaldo) || superaCredito();
        elemento("fiado-actualizar-saldo").hidden = !superaCredito();
    }

    function cancelarBusqueda() {
        window.clearTimeout(temporizador);
        controlBusqueda?.abort();
        controlBusqueda = null;
        resultados = [];
        consultaMostrada = null;
        opcionActiva = -1;
        lista.replaceChildren();
        lista.hidden = true;
        campo.setAttribute("aria-expanded", "false");
        campo.removeAttribute("aria-activedescendant");
    }

    function marcar(indice) {
        if (!resultados.length) return;
        opcionActiva = indice;
        [...lista.children].forEach((nodo, i) => nodo.setAttribute("aria-selected", String(i === indice)));
        const opcion = lista.children[indice];
        campo.setAttribute("aria-activedescendant", opcion.id);
        opcion.scrollIntoView({block: "nearest"});
    }

    function seleccionar(elegido, consultar = true) {
        cancelarBusqueda();
        controlSaldo?.abort();
        controlSaldo = null;
        cliente = elegido;
        elemento("cliente-elegido").hidden = !cliente;
        campo.hidden = Boolean(cliente);
        campo.removeAttribute("aria-invalid");
        campo.value = "";
        elemento("cliente-nombre").textContent = cliente ? etiqueta(cliente) : "";
        aviso.textContent = cliente ? "" : "Escribe para buscar un cliente.";
        saldo = null;
        buscandoSaldo = Boolean(cliente && consultar && panel.dataset.saldo);
        actualizar(totalActual);
        if (!buscandoSaldo) return;
        const peticion = controlSaldo = new AbortController();
        fetch(panel.dataset.saldo.replace("/0/", `/${cliente.id}/`), {
            credentials: "same-origin", redirect: "error",
            signal: AbortSignal.any([peticion.signal, AbortSignal.timeout(12_000)]), headers,
        }).then(async respuesta => {
            if (!respuesta.ok) return;
            const datos = await respuesta.json();
            if (controlSaldo === peticion && datos.cliente_id === cliente?.id
                && Number.isSafeInteger(datos.saldo) && datos.saldo >= 0
                && Number.isSafeInteger(datos.limite_credito) && datos.limite_credito >= 0) saldo = datos;
        }).catch(() => {}).finally(() => {
            if (controlSaldo !== peticion) return;
            buscandoSaldo = false;
            actualizar(totalActual);
        });
    }

    function elegir(elegido) {
        seleccionar(elegido);
        altaGuardada.clienteElegido(elegido);
        elemento("quitar-cliente").focus();
    }

    function buscarClientes(consulta, mostrar, fallar) {
        const peticion = controlBusqueda = new AbortController();
        temporizador = window.setTimeout(async () => {
            try {
                const url = new URL(panel.dataset.clientes, location.href);
                url.searchParams.set("q", consulta);
                url.searchParams.set("clasificar", "1");
                const respuesta = await fetch(url, {
                    credentials: "same-origin", redirect: "error", headers,
                    signal: AbortSignal.any([peticion.signal, AbortSignal.timeout(12_000)]),
                });
                if (!respuesta.ok) throw new Error("Consulta rechazada");
                const datos = await respuesta.json();
                if (controlBusqueda !== peticion || peticion.signal.aborted) return;
                if (!Array.isArray(datos.clientes) || datos.clientes.length > 20
                    || !datos.clientes.every(clienteValido)) throw new Error("Resultados inválidos");
                mostrar(datos.clientes);
            } catch {
                if (controlBusqueda === peticion && !peticion.signal.aborted) fallar();
            }
        }, 250);
    }

    campo.addEventListener("input", () => {
        cancelarBusqueda();
        const consulta = recortar(campo.value);
        campo.removeAttribute("aria-invalid");
        if (!consultaValida(consulta)) {
            aviso.textContent = "Escribe para buscar un cliente.";
            return;
        }
        aviso.textContent = "Buscando clientes…";
        buscarClientes(consulta, clientes => {
            consultaMostrada = consulta;
            resultados = clientes;
            resultados.forEach((resultado, i) => {
                const opcion = document.createElement("li");
                opcion.id = `pos-cliente-opcion-${i}`;
                opcion.setAttribute("role", "option");
                opcion.setAttribute("aria-selected", "false");
                opcion.className = "list-group-item list-group-item-action text-break";
                opcion.textContent = etiquetaResultado(resultado);
                opcion.addEventListener("click", () => elegir(resultado));
                lista.append(opcion);
            });
            lista.hidden = resultados.length === 0;
            campo.setAttribute("aria-expanded", String(!lista.hidden));
            aviso.textContent = resultados.length ? `${resultados.length} resultados. Usa las flechas y Enter.` : "No se encontraron clientes activos.";
        }, () => {
            aviso.textContent = "No se pudieron consultar los clientes.";
        });
    });
    campo.addEventListener("keydown", evento => {
        if (!["ArrowDown", "ArrowUp", "Enter", "Escape"].includes(evento.key) || evento.isComposing) return;
        if (evento.key === "Escape") {
            cancelarBusqueda();
            aviso.textContent = "";
            return;
        }
        evento.preventDefault();
        evento.stopPropagation();
        if (evento.key === "Enter") {
            if (opcionActiva >= 0) elegir(resultados[opcionActiva]);
        } else if (resultados.length) {
            const anterior = evento.key === "ArrowUp";
            const indice = opcionActiva < 0 ? (anterior ? resultados.length - 1 : 0)
                : (opcionActiva + (anterior ? -1 : 1) + resultados.length) % resultados.length;
            marcar(indice);
        }
    });
    elemento("quitar-cliente").addEventListener("click", () => {
        seleccionar(null);
        altaGuardada.clienteElegido(null);
        campo.focus();
    });
    elemento("fiado-actualizar-saldo")?.addEventListener("click", () => {
        seleccionar(cliente);
        elemento("quitar-cliente").focus();
    });
    vencimiento.addEventListener("change", () => altaGuardada.guardarBorrador());
    notas.addEventListener("input", () => altaGuardada.guardarBorrador());
    elemento("fiado-volver").addEventListener("click", () => dialogo.close());
    elemento("fiado-confirmar").addEventListener("click", () => {
        if (!dialogo.open || !confirmar) return;
        const registrar = confirmar;
        confirmar = null;
        dialogo.close();
        registrar();
    });

    const alta = elemento("cliente-alta");
    if (alta) montarAlta(alta, elemento, headers, elegir, altaGuardada, {
        etiqueta: etiquetaResultado, cancelarBusqueda, buscarClientes,
        consulta: () => recortar(campo.value),
        coincidencias: nombre => consultaMostrada === nombre ? resultados : null,
    });
    campo.disabled = false;

    return {
        actualizar,
        cancelarBusqueda,
        cliente: () => cliente,
        borrador: () => ({fecha_vencimiento: vencimiento.value, notas: notas.value}),
        campos(invalidar) {
            if (!cliente) return invalidar("Selecciona un cliente activo para registrar el fiado.", campo);
            if (!vencimiento.validity.valid) return invalidar("Revisa la fecha de vencimiento.", vencimiento);
            if (superaCredito()) return invalidar(
                "El total supera el límite de crédito. Ajusta la venta o actualiza el saldo."
            );
            return {cliente_id: cliente.id, fecha_vencimiento: vencimiento.value || null, notas: recortar(notas.value)};
        },
        restaurar(datos, guardado, consultar = false) {
            const elegido = clienteValido(guardado) && guardado.id === datos.cliente_id
                ? guardado : datos.cliente_id ? {id: datos.cliente_id, nombre: "Cliente", rut: null} : null;
            seleccionar(elegido, consultar);
            vencimiento.value = datos.fecha_vencimiento ?? "";
            vencimiento.dispatchEvent(new Event("input"));
            notas.value = datos.notas;
        },
        revisar(datos, total, registrar) {
            confirmar = registrar;
            elemento("fiado-revision-cliente").textContent = etiqueta(cliente);
            elemento("fiado-revision-total").textContent = clp.format(total);
            elemento("fiado-revision-fecha").textContent = datos.fecha_vencimiento
                ? datos.fecha_vencimiento.split("-").reverse().join("/") : "Sin vencimiento";
            actualizar(total);
            dialogo.showModal();
        },
        limpiar() {
            seleccionar(null);
            vencimiento.value = notas.value = "";
            vencimiento.dispatchEvent(new Event("input"));
        },
    };
}

function montarAlta(dialogo, elemento, headers, seleccionar, guardado, busqueda) {
    const formulario = elemento("cliente-formulario");
    const campos = formulario.querySelector("fieldset");
    const botonAlta = elemento("alta-cliente");
    const boton = elemento("cliente-alta-confirmar");
    const volver = elemento("cliente-alta-volver");
    const error = elemento("cliente-alta-error");
    const lista = elemento("cliente-alta-coincidencias");
    const nombre = formulario.elements.nombre;
    const camposBusqueda = new Set([nombre, formulario.elements.rut, formulario.elements.telefono]);
    const operativa = "altaOperativa" in formulario.dataset;
    const etiquetaInicial = botonAlta.textContent;
    let pendiente = guardado.pendiente;
    let enviando = false, buscando = false, revisadas = null;

    function actualizar() {
        campos.disabled = Boolean(pendiente);
        boton.disabled = enviando || buscando;
        volver.disabled = enviando;
        botonAlta.textContent = pendiente ? "Recuperar alta pendiente" : etiquetaInicial;
        boton.textContent = pendiente ? "Reintentar alta" : revisadas ? "Crear otra ficha" : "Crear y seleccionar";
    }

    function mostrarCoincidencias(clientes) {
        lista.replaceChildren();
        for (const cliente of clientes) {
            const fila = document.createElement("li");
            const opcion = document.createElement("button");
            opcion.type = "button";
            opcion.className = "btn btn-sm btn-outline-secondary text-start text-break w-100";
            opcion.textContent = busqueda.etiqueta(cliente);
            opcion.addEventListener("click", () => {
                dialogo.close();
                formulario.reset();
                seleccionar(cliente);
            });
            fila.append(opcion);
            lista.append(fila);
        }
    }

    function sugerir(consulta, conocidas = null) {
        busqueda.cancelarBusqueda();
        mostrarCoincidencias(conocidas ?? []);
        buscando = !conocidas && consultaValida(consulta) && consulta.length <= 100;
        actualizar();
        if (!buscando) return;
        busqueda.buscarClientes(consulta, clientes => {
            mostrarCoincidencias(clientes);
            buscando = false;
            actualizar();
        }, () => {
            buscando = false;
            actualizar();
        });
    }

    botonAlta.addEventListener("click", () => {
        if (pendiente) {
            error.textContent = "Recupera la solicitud original para confirmar si se registró el cliente.";
        } else if (operativa && !revisadas) {
            if (!nombre.value) nombre.value = busqueda.consulta();
            sugerir(nombre.value, busqueda.coincidencias(nombre.value));
        }
        actualizar();
        dialogo.showModal();
    });
    dialogo.addEventListener("close", () => {
        busqueda.cancelarBusqueda();
        buscando = false;
        actualizar();
    });
    volver.addEventListener("click", () => dialogo.close());
    dialogo.addEventListener("cancel", evento => {
        if (enviando) evento.preventDefault();
    });
    formulario.addEventListener("input", ({target}) => {
        if (revisadas) {
            revisadas = null;
            error.textContent = "";
            actualizar();
        }
        if (operativa && camposBusqueda.has(target)) sugerir(recortar(target.value) || recortar(nombre.value));
    });
    actualizar();
    botonAlta.disabled = false;

    formulario.addEventListener("submit", async evento => {
        evento.preventDefault();
        if (enviando || buscando) return;
        error.textContent = "";
        if (pendiente && pendiente.operativa !== operativa) {
            error.textContent = "El acceso al alta cambió. Recupera la solicitud con los permisos originales.";
            return;
        }
        if (!pendiente) {
            const datos = Object.fromEntries(new FormData(formulario));
            if (operativa) {
                for (const campo of Object.keys(datos)) {
                    if (campo !== "nombre" && !datos[campo].trim()) delete datos[campo];
                }
            }
            if (revisadas) datos.coincidencias = revisadas;
            enviando = true;
            actualizar();
            try {
                const intento = {clave: uuidV4(), cuerpo: JSON.stringify(datos), operativa};
                await guardado.guardar(intento, null);
                pendiente = intento;
            } catch {
                error.textContent = "No se pudo guardar el intento. Revisa el almacenamiento del navegador.";
                enviando = false;
                actualizar();
                return;
            }
        }
        enviando = true;
        mostrarCoincidencias([]);
        actualizar();
        try {
            const respuesta = await fetch(formulario.action, {
                method: "POST", credentials: "same-origin", redirect: "manual",
                signal: AbortSignal.timeout(12_000),
                headers: {...headers, "Content-Type": "application/json",
                    "Idempotency-Key": pendiente.clave,
                    "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content},
                body: pendiente.cuerpo,
            });
            if (!respuesta.headers.get("Content-Type")?.includes("application/json")) throw new Error("Respuesta inválida");
            const datos = await respuesta.json();
            if ([200, 201].includes(respuesta.status) && clienteValido(datos)
                && typeof datos.activo === "boolean" && datos.repetida === (respuesta.status === 200)) {
                const elegido = datos.activo ? datos
                    : clienteValido(datos.cliente_principal) ? datos.cliente_principal : null;
                await guardado.guardar(null, elegido);
                pendiente = revisadas = null;
                formulario.reset();
                if (elegido) {
                    dialogo.close();
                    seleccionar(elegido);
                } else {
                    error.textContent = "El cliente del alta está inactivo. Busca otro cliente activo.";
                }
            } else {
                if (!rechazosAlta.get(respuesta.status)?.has(datos?.error)) throw new Error("Alta pendiente");
                const original = JSON.parse(pendiente.cuerpo);
                await guardado.guardar(null, null);
                pendiente = revisadas = null;
                for (const control of campos.elements) {
                    if (control.name && typeof original[control.name] === "string") control.value = original[control.name];
                }
                if (datos.error === "clientes_coincidentes" && Array.isArray(datos.coincidencias)
                    && datos.coincidencias.every(id => Number.isSafeInteger(id) && id > 0)) revisadas = datos.coincidencias;
                if (Array.isArray(datos.clientes) && datos.clientes.every(clienteValido)) mostrarCoincidencias(datos.clientes);
                error.textContent = datos.mensaje ?? "Revisa los datos del cliente.";
            }
        } catch {
            error.textContent = "Alta sin confirmar. Reintenta con la misma solicitud.";
        } finally {
            enviando = false;
            actualizar();
        }
    });
}
