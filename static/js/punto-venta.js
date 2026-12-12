import {DIGITOS, FORMATO_CLP, enteroPositivo, restringirEntradaNumerica} from "./entrada-numerica.js";
import {recuperacion} from "./recuperacion-web.js";
import {uuidV4} from "./solicitud-financiera.js";
import {avisarCambioVentasCaja} from "./cambios-ventas-caja.js";
import {montarResumenCaja} from "./resumen-caja-pos.js";
import {resolverCodigo} from "./codigos-productos.js";

const moneda = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const enteroCL = new Intl.NumberFormat("es-CL");
const fechaCL = new Intl.DateTimeFormat("es-CL", {
    dateStyle: "medium", timeStyle: "short", timeZone: "America/Santiago",
});
const metodos = new Map([["efectivo", "Efectivo"], ["tarjeta", "Tarjeta"], ["transferencia", "Transferencia"], ["credito", "Fiado"]]);
const iconosPago = {efectivo: "cash", tarjeta: "credit-card", transferencia: "bank", credito: "person-check"};
const MAX_MONTO = 999_999_999_999;
const MAX_SUBTOTAL = 9_999_999_999;
const MAX_LINEAS = 100;
const MAX_CANTIDAD = 1_000_000;
const UUID_V4 = /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/i;
const rechazosDefinitivos = new Map([
    [400, new Set([
        "json_invalido", "entero_invalido", "clave_invalida", "items_invalidos", "item_invalido",
        "producto_duplicado", "modalidad_invalida", "campos_invalidos", "metodo_pago_invalido",
        "efectivo_insuficiente", "monto_pago_inexacto",
        "fecha_invalida", "texto_invalido", "abono_inicial_invalido",
    ])],
    [409, new Set(["cliente_no_elegible", "limite_credito_excedido", "cuenta_inconsistente"])],
    [413, new Set(["payload_demasiado_grande"])],
    [415, new Set(["tipo_de_contenido_invalido"])],
]);

function montoCL(texto) {
    if (!FORMATO_CLP.test(texto)) return null;
    const monto = Number(texto.replaceAll(".", ""));
    return enteroPositivo(monto, MAX_MONTO) ? monto : null;
}

function cantidadPositiva(texto) {
    const cantidad = Number(texto);
    return DIGITOS.test(texto) && enteroPositivo(cantidad, MAX_CANTIDAD) ? cantidad : null;
}

function subtotalLinea(linea, precio = linea.precio) {
    const subtotal = linea.cantidad * precio;
    return enteroPositivo(subtotal, MAX_SUBTOTAL) ? subtotal : null;
}

const sesionValida = id => enteroPositivo(id, Number.MAX_SAFE_INTEGER);
const codigoValido = codigo => typeof codigo === "string" && codigo.length > 0 && codigo.length <= 50;

function datosRecuperables(datos) {
    if (!datos || !metodos.has(datos.metodo_pago)
        || ("sesion_caja_id" in datos && !sesionValida(datos.sesion_caja_id))) return false;
    if (datos.metodo_pago === "credito") {
        if (!enteroPositivo(datos.cliente_id, Number.MAX_SAFE_INTEGER)
            || (datos.fecha_vencimiento !== null && (typeof datos.fecha_vencimiento !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(datos.fecha_vencimiento)))
            || typeof datos.notas !== "string" || ("monto_recibido" in datos && datos.monto_recibido !== 0)) return false;
    } else if ("monto_recibido" in datos && !enteroPositivo(datos.monto_recibido, MAX_MONTO)) return false;
    if (datos.modalidad === "rapida") return enteroPositivo(datos.monto, MAX_MONTO);
    return datos.modalidad === "detallada" && Array.isArray(datos.items)
        && datos.items.length > 0 && datos.items.length <= MAX_LINEAS
        && datos.items.every(item => item && enteroPositivo(item.producto_id, Number.MAX_SAFE_INTEGER)
            && enteroPositivo(item.precio_visto, MAX_SUBTOTAL)
            && (item.codigo_barras === undefined || codigoValido(item.codigo_barras))
            && enteroPositivo(item.cantidad, MAX_CANTIDAD));
}

function confirmacionValida(venta, status, usuario, solicitud) {
    const total = solicitud.monto
        ?? solicitud.items.reduce((suma, item) => suma + item.precio_visto * item.cantidad, 0);
    const coincide = venta && enteroPositivo(venta.id, Number.MAX_SAFE_INTEGER)
        && String(venta.usuario_id) === usuario && venta.modalidad === solicitud.modalidad
        && venta.metodo_pago === solicitud.metodo_pago && venta.repetida === (status === 200)
        && typeof venta.numero_venta === "string" && venta.numero_venta.length > 0
        && typeof venta.fecha === "string" && Number.isFinite(Date.parse(venta.fecha))
        && enteroPositivo(total, MAX_MONTO) && venta.total === total
        && (solicitud.sesion_caja_id === undefined || solicitud.sesion_caja_id === venta.sesion_caja_id);
    if (!coincide) return false;
    if (solicitud.metodo_pago === "credito") {
        return venta.es_credito === true && venta.cliente_id === solicitud.cliente_id
            && enteroPositivo(venta.cuenta_id, Number.MAX_SAFE_INTEGER)
            && sesionValida(venta.sesion_caja_id) && venta.monto_recibido === 0 && venta.cambio === 0;
    }
    const recibido = solicitud.monto_recibido ?? total;
    return venta.es_credito !== true && recibido >= total
        && venta.monto_recibido === recibido && venta.cambio === recibido - total;
}

async function montarPuntoVenta(raiz) {
    const elemento = nombre => raiz.querySelector(`#pos-${nombre}`);
    const formulario = elemento("formulario");
    const monto = elemento("monto");
    const recibido = elemento("recibido");
    const registrar = elemento("registrar");
    const edicion = elemento("edicion");
    const pago = elemento("pago");
    const error = elemento("error");
    const estado = elemento("estado");
    const dialogo = elemento("confirmacion");
    const aceptar = elemento("confirmar");
    const cancelar = elemento("confirmacion-cancelar");
    const cerrar = elemento("confirmacion-cerrar");
    const estadoDialogo = elemento("confirmacion-estado");
    let revisionVenta, textoEnConfirmacion = false;
    const lineas = new Map();
    const bloqueBusqueda = raiz.querySelector("[data-buscador-manual]");
    const componenteBusqueda = bloqueBusqueda.querySelector("[data-buscador-productos]");
    const consulta = componenteBusqueda.querySelector("[data-consulta]");
    const usuario = raiz.dataset.usuario;
    const panelFiado = elemento("fiado");
    const almacenamiento = `stockex.pos.pendiente.v1.${usuario}`;
    const almacenamientoAlta = `stockex.pos.alta-cliente.v1.${usuario}`;
    let buscador, cargaBuscador, lector;
    let fiado, cargaFiado, restauracionFiado;
    let altaGuardada = null;
    let pendiente = null, claveEdicion = null, preciosNuevos = null;
    let enviando = false, revisarClave = false;
    let leyendo = true;
    let sesionActual = Number(raiz.dataset.sesionCaja) || null;
    let sesionBorrador = sesionActual;
    const cambioDeCaja = () => sesionBorrador !== sesionActual;
    let estadoDisponible = true;
    let cambiosCaja = 0;
    const cajaPermiteVender = () => estadoDisponible && sesionActual !== null;

    const modalidad = () => formulario.elements.modalidad.value;
    const metodo = () => formulario.elements.metodo.value;
    const enEfectivo = () => metodo() === "efectivo";
    const bloqueado = () => Boolean(pendiente || preciosNuevos || revisarClave);
    const altaPendiente = () => Boolean(altaGuardada?.operacion);
    const puedeEscanear = () => modalidad() === "detallada" && !dialogo.open && !bloqueado()
        && !leyendo && !enviando && !altaPendiente() && cajaPermiteVender() && !cambioDeCaja();
    const nombreLinea = linea => linea.nombre ?? `Producto #${linea.id}`;

    function avisar(texto = "", destino) {
        error.textContent = texto;
        destino?.focus();
    }

    function avisoNumerico(mensaje) {
        return activo => {
            if (activo && error.textContent !== mensaje) avisar(mensaje);
            if (!activo && error.textContent === mensaje) avisar();
        };
    }

    function totalVisual() {
        if (modalidad() === "rapida") return montoCL(monto.value);
        let total = 0;
        for (const linea of lineas.values()) {
            const subtotal = subtotalLinea(linea);
            if (subtotal === null || linea.indisponible) return null;
            total += subtotal;
        }
        return total;
    }

    function mostrarTotales() {
        const total = totalVisual();
        const caja = enEfectivo();
        const pagoExacto = recibido.value === "";
        const importeRecibido = pagoExacto ? total : montoCL(recibido.value);
        const diferencia = total === null || importeRecibido === null ? null : importeRecibido - total;
        const vuelto = elemento("vuelto");
        elemento("total").textContent = total === null && modalidad() === "detallada" ? "—" : moneda.format(total ?? 0);
        elemento("caja").hidden = !caja;
        if (panelFiado) {
            panelFiado.hidden = metodo() !== "credito";
            if (!panelFiado.hidden) {
                cargarFiado();
                fiado?.actualizar(total);
            } else fiado?.cancelarBusqueda();
        }
        vuelto.textContent = diferencia === null ? "—"
            : diferencia < 0 ? `Faltan ${moneda.format(-diferencia)}` : moneda.format(diferencia);
        vuelto.parentElement.classList.toggle("invalido", diferencia < 0);
        conservarBorrador();
    }

    function advertirSalida(evento) {
        if (document.body.dataset.stockexSesionPendiente === "invalida") return;
        evento.preventDefault();
        evento.returnValue = true;
    }

    function actualizarAvisoSalida() {
        if (lineas.size && !pendiente && !altaPendiente()) {
            window.addEventListener("beforeunload", advertirSalida);
        } else {
            window.removeEventListener("beforeunload", advertirSalida);
        }
    }

    function mostrarEstado() {
        actualizarAvisoSalida();
        edicion.disabled = pago.disabled = bloqueado();
        bloqueBusqueda.inert = bloqueado();
        registrar.disabled = leyendo || enviando || revisarClave || Boolean(preciosNuevos)
            || (!pendiente && (altaPendiente() || !cajaPermiteVender()));
        registrar.textContent = enviando ? "Registrando…" : pendiente ? "Reintentar registro"
            : cajaPermiteVender() && cambioDeCaja() ? `Revisar para mi caja #${sesionActual}` : "Registrar venta";
        elemento("atajo").hidden = enviando || bloqueado() || altaPendiente() || !cajaPermiteVender();
        formulario.setAttribute("aria-busy", String(enviando));
        const estadoCaja = elemento("estado-caja");
        estadoCaja.textContent = !estadoDisponible ? "Estado de caja no disponible"
            : sesionActual ? "Caja abierta" : "Caja cerrada";
        estadoCaja.parentElement.dataset.cajaEstado = !estadoDisponible ? "no-disponible"
            : sesionActual ? "abierta" : "cerrada";
        elemento("caja-cerrada").hidden = Boolean(sesionActual) || !estadoDisponible;
        const gestionarCaja = elemento("gestionar-caja");
        if (gestionarCaja) gestionarCaja.hidden = !cajaPermiteVender();
        const alta = elemento("alta-cliente");
        if (alta) alta.hidden = !altaPendiente() && !cajaPermiteVender();
        for (const control of formulario.elements.metodo) control.disabled = altaPendiente();
        lector?.sincronizar();
    }

    function leerSesion(datos) {
        const id = datos.sesion_caja_id;
        if (id !== null && !sesionValida(id)) throw new Error("Sesión desconocida");
        return id;
    }

    function aplicarCaja(id) {
        const anterior = sesionActual;
        sesionActual = id;
        if (id !== anterior) {
            cambiosCaja++;
            if (revisionVenta && !enviando) {
                cerrarRevision();
                avisar("Tu caja cambió. Revisa el borrador para la nueva sesión.");
                enfocarEntrada();
            }
        }
        if (!pendiente && sesionBorrador === anterior && !monto.value && !lineas.size && !altaGuardada) {
            sesionBorrador = id;
        }
        estadoDisponible = true;
        mostrarEstado();
        return id !== anterior;
    }

    const panelResumen = raiz.querySelector("[data-resumen-caja]");
    const resumenCaja = panelResumen && montarResumenCaja(panelResumen, usuario, aplicarCaja);
    const actualizarCaja = elemento("actualizar-caja");
    actualizarCaja.hidden = false;
    actualizarCaja.addEventListener("click", async () => {
        actualizarCaja.disabled = true;
        const revision = cambiosCaja;
        let otraCaja = false;
        try {
            const respuesta = await fetch(raiz.dataset.estadoCaja, {
                credentials: "same-origin", redirect: "error", signal: stockexSignal(12_000),
                headers: {"X-Stockex-Account": usuario},
            });
            if (!respuesta.ok) throw new Error("Consulta rechazada");
            const datos = await respuesta.json();
            const id = leerSesion(datos);
            if (datos.abierta !== Boolean(id)) throw new Error("Estado desconocido");
            if (revision === cambiosCaja) {
                otraCaja = aplicarCaja(id);
                avisar();
            }
        } catch {
            if (revision === cambiosCaja) {
                estadoDisponible = false;
                mostrarEstado();
                avisar("No se pudo consultar el estado de caja. Comprueba tu conexión o vuelve a abrir el POS.", error);
            }
        } finally {
            actualizarCaja.disabled = false;
            resumenCaja?.actualizar(otraCaja);
        }
    });

    function enfocarEntrada() {
        (modalidad() === "rapida" ? monto : consulta).focus();
    }

    function cargarBuscador() {
        if (cargaBuscador) return;
        componenteBusqueda.querySelector("[data-estado]").textContent = "Cargando buscador…";
        cargaBuscador = Promise.all([import(raiz.dataset.moduloBuscador), import("./lector-codigos.js")])
            .then(([{montarBuscador}, {montarLector, resultadoCatalogo}]) => {
                buscador = montarBuscador(componenteBusqueda, {enlaceDetalle: false, limpiarTrasElegir: true});
                lector = montarLector(bloqueBusqueda.querySelector("[data-lector]"), {
                    manual: consulta,
                    disponible: puedeEscanear,
                    async resolver(lectura, signal) {
                        const resultado = await resolverCodigo(raiz.dataset.resolverCodigo, lectura, signal);
                        if (signal.aborted || !puedeEscanear()) return {mensaje: "La venta está temporalmente bloqueada."};
                        if (resultado.estado !== "encontrado") return resultadoCatalogo(resultado, lectura);
                        return buscador.seleccionar(resultado.producto, resultado.producto.codigo_barras)
                            ? {ok: true, mensaje: `Producto agregado. ${resultado.producto.nombre}.`}
                            : {mensaje: error.textContent || "No se pudo agregar el producto."};
                    },
                });
            }).catch(() => {
                componenteBusqueda.querySelector("[data-estado]").textContent =
                    "No se pudo cargar el buscador. Vuelve a abrir el punto de venta.";
                elemento("sesion").hidden = false;
                cargaBuscador = null;
            });
    }

    function cargarFiado() {
        if (cargaFiado) return;
        cargaFiado = import(panelFiado.dataset.modulo).then(({montarFiado}) => {
            fiado = montarFiado(raiz, usuario, {
                pendiente: altaGuardada?.operacion,
                guardar: guardarAlta,
                clienteElegido: cliente => conservarBorrador(cliente),
                guardarBorrador: conservarBorrador,
            });
            if (restauracionFiado) fiado.restaurar(...restauracionFiado);
            fiado.actualizar(totalVisual());
        }).catch(() => {
            avisar("No se pudo cargar el buscador de clientes. Vuelve a intentar.");
            cargaFiado = null;
        });
    }

    function mostrarModalidad() {
        const rapida = modalidad() === "rapida";
        elemento("rapida").hidden = !rapida;
        elemento("detallada").hidden = rapida;
        if (!rapida) cargarBuscador();
        lector?.sincronizar();
        mostrarTotales();
    }

    function actualizarLinea(linea) {
        const nombre = nombreLinea(linea);
        const {fila, precio, indisponible} = linea;
        const subtotal = subtotalLinea(linea);
        fila.querySelector("[data-nombre]").textContent = nombre;
        fila.querySelector("[data-indisponible]").hidden = !indisponible;
        fila.querySelector("[data-precio]").textContent = moneda.format(precio);
        fila.querySelector("[data-subtotal]").textContent = subtotal === null ? "—" : moneda.format(subtotal);
        fila.querySelector("[data-quitar]").setAttribute("aria-label", `Quitar ${nombre}`);
        linea.entrada.setAttribute("aria-label", `Cantidad de ${nombre}`);
        linea.entrada.setAttribute("aria-invalid", String(subtotal === null));
    }

    function mostrarLineas() {
        actualizarAvisoSalida();
        elemento("vacio").hidden = lineas.size > 0;
        elemento("columnas").hidden = lineas.size === 0;
        mostrarTotales();
    }

    function agregarLinea({id, nombre = null, precio, cantidad, codigoObservado = null}) {
        const fila = elemento("plantilla-linea").content.firstElementChild.cloneNode(true);
        const entrada = fila.querySelector("[data-cantidad]");
        const linea = {id, nombre, precio, cantidad, codigoObservado, fila, entrada, indisponible: false};
        entrada.value = cantidad;
        restringirEntradaNumerica(entrada, {maximo: MAX_CANTIDAD,
            avisar: avisoNumerico("Ingresa una cantidad entera sin separadores, hasta 1.000.000."),
            actualizar() {
                linea.cantidad = cantidadPositiva(entrada.value);
                actualizarLinea(linea);
                mostrarTotales();
            },
        });
        fila.querySelector("[data-quitar]").addEventListener("click", () => {
            lineas.delete(id);
            fila.remove();
            mostrarLineas();
            consulta.focus();
        });
        lineas.set(id, linea);
        elemento("lineas").append(fila);
        actualizarLinea(linea);
    }

    componenteBusqueda.addEventListener("catalogo-actualizado", () => {
        for (const linea of lineas.values()) {
            if (linea.nombre) continue;
            linea.nombre = buscador?.productoPorId(linea.id)?.nombre ?? null;
            actualizarLinea(linea);
        }
        if (preciosNuevos) mostrarPrecios();
    });

    componenteBusqueda.addEventListener("producto-seleccionado", evento => {
        const producto = evento.detail;
        if (bloqueado()) {
            evento.preventDefault();
            return;
        }
        avisar();
        const linea = lineas.get(producto.id);
        if (!enteroPositivo(producto.id, Number.MAX_SAFE_INTEGER) || !enteroPositivo(producto.precio, MAX_SUBTOTAL)) {
            evento.preventDefault();
            avisar("Este producto no tiene un precio válido para la venta.");
        } else if (linea?.indisponible) {
            evento.preventDefault();
            avisar("Quita el producto no disponible antes de volver a agregarlo.");
        } else if (linea?.codigoObservado && producto.codigoObservado
            && linea.codigoObservado !== producto.codigoObservado) {
            evento.preventDefault();
            revisarCodigosCambiados([linea.id]);
        } else if (linea) {
            const siguiente = (linea.cantidad ?? 0) + 1;
            if (siguiente > MAX_CANTIDAD) {
                evento.preventDefault();
                avisar("La cantidad máxima por producto es 1.000.000.");
            } else {
                linea.cantidad = siguiente;
                linea.codigoObservado ??= producto.codigoObservado ?? null;
                linea.entrada.value = siguiente;
                actualizarLinea(linea);
            }
        } else if (lineas.size === MAX_LINEAS) {
            evento.preventDefault();
            avisar("La venta admite hasta 100 productos distintos.");
        } else {
            agregarLinea({...producto, cantidad: 1});
        }
        mostrarLineas();
        consulta.focus();
    });

    function invalidar(texto, control) {
        control?.setAttribute("aria-invalid", "true");
        avisar(texto, control ?? error);
        return null;
    }

    function armarDatos() {
        const datos = {modalidad: modalidad(), metodo_pago: metodo(), sesion_caja_id: sesionBorrador};
        const total = totalVisual();
        if (datos.modalidad === "rapida") {
            if (total === null) return invalidar("Ingresa un monto entero positivo en CLP.", monto);
            datos.monto = total;
        } else {
            if (!lineas.size) {
                avisar("Agrega al menos un producto.", consulta);
                return null;
            }
            datos.items = [];
            for (const linea of lineas.values()) {
                if (linea.indisponible) {
                    avisar("Quita los productos no disponibles para continuar.", linea.fila.querySelector("[data-quitar]"));
                    return null;
                }
                if (cantidadPositiva(linea.entrada.value) !== linea.cantidad || subtotalLinea(linea) === null) {
                    return invalidar("Revisa la cantidad y el subtotal de la línea.", linea.entrada);
                }
                const item = {producto_id: linea.id, cantidad: linea.cantidad, precio_visto: linea.precio};
                if (linea.codigoObservado) item.codigo_barras = linea.codigoObservado;
                datos.items.push(item);
            }
        }
        if (!enteroPositivo(total, MAX_MONTO)) return invalidar("El total supera el importe permitido.");
        if (datos.metodo_pago === "credito") {
            if (!fiado) {
                cargarFiado();
                return invalidar("Espera a que se cargue el buscador de clientes.");
            }
            const campos = fiado.campos(invalidar);
            if (!campos) return null;
            Object.assign(datos, campos);
        }
        if (enEfectivo() && recibido.value !== "") {
            const efectivo = montoCL(recibido.value);
            if (efectivo === null) return invalidar("Ingresa el efectivo recibido como un entero positivo.", recibido);
            if (efectivo < total) return invalidar("El efectivo recibido es menor que el total.", recibido);
            datos.monto_recibido = efectivo;
        }
        return datos;
    }

    function ajustarDialogo() {
        const vista = window.visualViewport;
        if (!vista || !dialogo.open) return;
        if (vista.offsetLeft === 0 && vista.offsetTop === 0
            && Math.abs(vista.width - innerWidth) < 1 && Math.abs(vista.height - innerHeight) < 1) {
            dialogo.removeAttribute("style");
            return;
        }
        dialogo.style.setProperty("--pos-vista-x", `${vista.offsetLeft + vista.width / 2}px`);
        dialogo.style.setProperty("--pos-vista-y", `${vista.offsetTop + vista.height / 2}px`);
        dialogo.style.setProperty("--pos-vista-ancho", `${vista.width}px`);
        dialogo.style.setProperty("--pos-vista-alto", `${vista.height}px`);
    }

    function abrirRevision(datos, origen) {
        lector?.cerrar(null);
        textoEnConfirmacion = false;
        revisionVenta = {datos, origen};
        const total = totalVisual();
        const esFiado = datos.metodo_pago === "credito";
        const hayRecibido = datos.monto_recibido !== undefined;
        elemento("confirmacion-total").textContent = moneda.format(total);
        elemento("confirmacion-metodo").textContent = metodos.get(datos.metodo_pago);
        elemento("confirmacion-icono").className = `bi bi-${iconosPago[datos.metodo_pago]}`;
        elemento("confirmacion-efectivo").hidden = elemento("confirmacion-cambio").hidden = !hayRecibido;
        if (hayRecibido) {
            elemento("confirmacion-recibido").textContent = moneda.format(datos.monto_recibido);
            elemento("confirmacion-vuelto").textContent = moneda.format(datos.monto_recibido - total);
        }
        for (const fila of dialogo.querySelectorAll("[data-confirmacion-fiado]")) fila.hidden = !esFiado;
        dialogo.toggleAttribute("data-fiado", esFiado);
        aceptar.disabled = false;
        if (esFiado) fiado.revisar(datos, total);
        dialogo.showModal();
        lector?.sincronizar();
        ajustarDialogo();
    }

    function cerrarRevision(restaurarFoco = true) {
        const origen = revisionVenta?.origen;
        revisionVenta = null;
        dialogo.close();
        lector?.sincronizar();
        if (restaurarFoco) origen?.focus({preventScroll: true});
    }

    function mostrarEnvioEnDialogo(ocupado, mensaje = "Registrando venta…") {
        dialogo.setAttribute("aria-busy", String(ocupado));
        estadoDialogo.hidden = !ocupado;
        estadoDialogo.textContent = ocupado ? mensaje : "";
        aceptar.disabled = cancelar.disabled = cerrar.disabled = ocupado;
        if (ocupado) estadoDialogo.focus({preventScroll: true});
    }

    for (const tipo of ["resize", "scroll"]) window.visualViewport?.addEventListener(tipo, ajustarDialogo);
    window.addEventListener("resize", ajustarDialogo);
    for (const boton of [cancelar, cerrar]) boton.addEventListener("click", () => {
        if (!enviando) cerrarRevision();
    });
    dialogo.addEventListener("cancel", evento => {
        evento.preventDefault();
        if (!enviando) cerrarRevision();
    });
    dialogo.addEventListener("keydown", evento => {
        evento.stopPropagation();
        if (evento.key.length === 1 && evento.key.trim()) textoEnConfirmacion = true;
        if (evento.key === "Enter") {
            if (textoEnConfirmacion || evento.repeat || evento.ctrlKey || evento.isComposing) evento.preventDefault();
            textoEnConfirmacion = false;
        }
    });
    aceptar.addEventListener("click", () => {
        if (!dialogo.open || !revisionVenta || enviando || aceptar.disabled || document.hidden
            || document.body.hasAttribute("data-stockex-sesion-pendiente")) return;
        const {datos} = revisionVenta;
        const vigentes = cajaPermiteVender() && !cambioDeCaja() && !altaPendiente() ? armarDatos() : null;
        if (!vigentes || JSON.stringify(vigentes) !== JSON.stringify(datos)) {
            cerrarRevision();
            avisar("Los datos de la venta cambiaron. Revisa el borrador y vuelve a confirmar.", error);
            return;
        }
        const observados = datos.items?.filter(item => item.codigo_barras)
            .map(({producto_id, codigo_barras}) => ({producto_id, codigo_barras}));
        if (observados?.length) verificarAntesDeEnviar(datos, observados);
        else enviarVenta(datos);
    });

    async function verificarAntesDeEnviar(datos, observados) {
        enviando = true;
        mostrarEnvioEnDialogo(true, "Verificando códigos de barras…");
        mostrarEstado();
        let mensaje = "No se pudieron verificar los códigos de barras. Comprueba la conexión y vuelve a confirmar.";
        let cambiados = null;
        let vigentes = false;
        try {
            const respuesta = await fetch(raiz.dataset.verificarCodigos, {
                method: "POST", credentials: "same-origin", redirect: "error", cache: "no-store",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
                    "X-Stockex-Account": usuario,
                },
                body: JSON.stringify(observados), signal: stockexSignal(8000),
            });
            const verificacion = await respuesta.json();
            if (respuesta.status === 409 && verificacion.error === "codigo_barras_cambiado"
                && idsDelCarrito(verificacion.producto_ids)) cambiados = verificacion.producto_ids;
            vigentes = respuesta.ok && verificacion.vigentes === true;
        } catch {
            // Una verificación fallida conserva el borrador y permite volver a confirmar.
        } finally {
            enviando = false;
            mostrarEnvioEnDialogo(false);
            mostrarEstado();
        }
        if (vigentes && dialogo.open && !document.hidden && !document.body.hasAttribute("data-stockex-sesion-pendiente")
            && cajaPermiteVender() && !cambioDeCaja() && JSON.stringify(armarDatos()) === JSON.stringify(datos)) {
            enviarVenta(datos);
            return;
        }
        if (vigentes) mensaje = "Los datos de la venta cambiaron. Revisa el borrador y vuelve a confirmar.";
        cerrarRevision(false);
        if (cambiados) revisarCodigosCambiados(cambiados).focus();
        else avisar(mensaje, error);
    }

    function guardarIntento(datos) {
        try {
            const intento = {clave: claveEdicion ?? uuidV4(), cuerpo: JSON.stringify(datos)};
            if (datos.metodo_pago === "credito") Object.assign(intento, {usuario, cliente: fiado.cliente()});
            recuperacion.setItem(almacenamiento, JSON.stringify(intento));
            pendiente = intento;
            return true;
        } catch {
            avisar("No se pudo guardar el intento en esta pestaña. Habilita el almacenamiento de sesión.", error);
            return false;
        }
    }

    async function retirarPendiente() {
        // El registro local sólo se elimina después de una respuesta definitiva o de una revisión explícita.
        await recuperacion.removeItem(almacenamiento);
        pendiente = null;
    }

    async function recuperarIntento() {
        try {
            await recuperacion.cargar(almacenamiento);
            const guardado = recuperacion.getItem(almacenamiento);
            if (!guardado) return;
            const intento = JSON.parse(guardado);
            const datos = JSON.parse(intento.cuerpo);
            if ((intento.usuario !== undefined && intento.usuario !== usuario)
                || !UUID_V4.test(intento.clave) || !datosRecuperables(datos)) throw new Error("Intento inválido");
            pendiente = {clave: intento.clave, cuerpo: intento.cuerpo};
            sesionBorrador = datos.sesion_caja_id ?? null;
            elemento(`modo-${datos.modalidad}`).checked = true;
            const controlMetodo = elemento(datos.metodo_pago);
            if (controlMetodo) controlMetodo.checked = true;
            if (datos.metodo_pago === "credito") restauracionFiado = [datos, intento.cliente];
            monto.value = datos.monto === undefined ? "" : enteroCL.format(datos.monto);
            recibido.value = datos.monto_recibido === undefined ? "" : enteroCL.format(datos.monto_recibido);
            for (const item of datos.items ?? []) {
                agregarLinea({id: item.producto_id, precio: item.precio_visto, cantidad: item.cantidad,
                    codigoObservado: item.codigo_barras});
            }
            avisar("Hay una venta pendiente. Reintenta para comprobar su resultado.");
        } catch {
            mostrarConflicto("No se pudo leer el intento guardado.");
        }
    }

    async function guardarAlta(operacion, cliente) {
        const borrador = {
            sesion_caja_id: sesionBorrador, modalidad: modalidad(), metodo: metodo(), monto: monto.value, recibido: recibido.value,
            lineas: [...lineas.values()].map(({id, cantidad, precio, codigoObservado}) => ({
                id, cantidad, precio, codigoObservado,
            })),
            ...fiado.borrador(),
        };
        const seleccion = cliente ? {id: cliente.id, nombre: cliente.nombre, rut: null} : null;
        const registro = {usuario, operacion, cliente: seleccion, borrador};
        recuperacion.setItem(almacenamientoAlta, JSON.stringify(registro));
        await recuperacion.respaldar(almacenamientoAlta);
        if (altaPendiente() && !operacion) avisar();
        altaGuardada = registro;
        mostrarEstado();
    }

    async function conservarBorrador(cliente = altaGuardada?.cliente) {
        if (!altaGuardada || !fiado || bloqueado()) return;
        try {
            await guardarAlta(altaGuardada.operacion, cliente);
        } catch {
            avisar("No se pudo actualizar el borrador en esta pestaña.");
        }
    }

    async function leerAlta() {
        try {
            await recuperacion.cargar(almacenamientoAlta);
            const registro = JSON.parse(recuperacion.getItem(almacenamientoAlta));
            if (registro?.usuario !== usuario) return;
            const {borrador, operacion, cliente} = registro;
            if (!borrador || !["rapida", "detallada"].includes(borrador.modalidad)
                || (borrador.sesion_caja_id != null && !sesionValida(borrador.sesion_caja_id))
                || !metodos.has(borrador.metodo) || !Array.isArray(borrador.lineas)
                || borrador.lineas.length > MAX_LINEAS || !borrador.lineas.every(linea => linea
                    && enteroPositivo(linea.id, Number.MAX_SAFE_INTEGER) && enteroPositivo(linea.precio, MAX_SUBTOTAL)
                    && (linea.codigoObservado == null || codigoValido(linea.codigoObservado))
                    && (linea.cantidad === null || enteroPositivo(linea.cantidad, MAX_CANTIDAD)))
                || !["monto", "recibido", "fecha_vencimiento", "notas"].every(campo => typeof borrador[campo] === "string")
                || (cliente && (!enteroPositivo(cliente.id, Number.MAX_SAFE_INTEGER) || typeof cliente.nombre !== "string"
                    || cliente.rut !== null))
                || (operacion && (!UUID_V4.test(operacion.clave) || typeof operacion.cuerpo !== "string"
                    || typeof operacion.operativa !== "boolean" || borrador.metodo !== "credito"))) throw new Error("Alta inválida");
            altaGuardada = registro;
        } catch {
            avisar("No se pudo leer el alta guardada en esta pestaña.");
        }
    }

    function recuperarBorradorAlta() {
        if (!altaGuardada || bloqueado()) return;
        if (!panelFiado) {
            if (altaPendiente()) avisar("Hay un alta pendiente. Abre el POS con los permisos originales para recuperarla.");
            return;
        }
        const {borrador, cliente} = altaGuardada;
        sesionBorrador = borrador.sesion_caja_id ?? null;
        const metodoGuardado = elemento(borrador.metodo);
        elemento(`modo-${borrador.modalidad}`).checked = true;
        metodoGuardado.checked = true;
        monto.value = borrador.monto;
        recibido.value = borrador.recibido;
        for (const linea of borrador.lineas) agregarLinea(linea);
        restauracionFiado = [{...borrador, cliente_id: cliente?.id}, cliente, true];
        if (altaPendiente()) {
            avisar(elemento("alta-cliente") ? "Hay un alta pendiente. Recupera la misma solicitud para continuar."
                : "Hay un alta pendiente. Abre el POS con los permisos originales para recuperarla.");
        }
    }

    async function limpiarVenta() {
        if (altaGuardada) await recuperacion.removeItem(almacenamientoAlta);
        altaGuardada = null;
        sesionBorrador = sesionActual;
        claveEdicion = null;
        restauracionFiado = null;
        fiado?.limpiar();
        monto.value = recibido.value = consulta.value = "";
        monto.removeAttribute("aria-invalid");
        recibido.removeAttribute("aria-invalid");
        lineas.clear();
        elemento("lineas").replaceChildren();
        mostrarLineas();
    }

    async function confirmar(venta) {
        elemento("venta-numero").textContent = venta.numero_venta;
        const fecha = elemento("venta-fecha");
        fecha.dateTime = venta.fecha;
        fecha.textContent = fechaCL.format(new Date(venta.fecha));
        elemento("venta-total").textContent = moneda.format(venta.total);
        elemento("venta-metodo").textContent = metodos.get(venta.metodo_pago);
        elemento("venta-recibido").textContent = moneda.format(venta.monto_recibido);
        elemento("venta-vuelto").textContent = moneda.format(venta.cambio);
        const efectivo = venta.metodo_pago === "efectivo";
        elemento("venta-efectivo").hidden = elemento("venta-cambio").hidden = !efectivo;
        elemento("venta-fiada").hidden = venta.metodo_pago !== "credito";
        elemento("venta-cuenta").textContent = venta.cuenta_id ? `#${venta.cuenta_id}` : "";
        const enviarComprobante = elemento("venta-correo");
        if (enviarComprobante) {
            enviarComprobante.href = enviarComprobante.dataset.destino.replace(/0\/$/, `${venta.id}/`);
            enviarComprobante.hidden = false;
        }
        elemento("ultima").hidden = false;
        estado.textContent = venta.repetida ? "Venta recuperada. Ya estaba registrada." : "Venta registrada.";
        await limpiarVenta();
    }

    function mostrarPrecios() {
        const lista = elemento("lista-precios");
        lista.replaceChildren();
        let total = 0, importesValidos = true;
        for (const linea of lineas.values()) {
            const nuevoPrecio = preciosNuevos.get(linea.id);
            const subtotal = subtotalLinea(linea, nuevoPrecio ?? linea.precio);
            if (subtotal === null) importesValidos = false;
            else total += subtotal;
            if (nuevoPrecio === undefined) continue;
            const item = document.createElement("li");
            item.textContent = `${nombreLinea(linea)} · Anterior ${moneda.format(linea.precio)} · Vigente ${moneda.format(nuevoPrecio)}`;
            lista.append(item);
        }
        elemento("total-actualizado").textContent = importesValidos ? moneda.format(total) : "Fuera del límite";
        elemento("precios").hidden = false;
    }

    function mostrarConflicto(mensaje) {
        revisarClave = true;
        elemento("clave-conflicto").hidden = false;
        avisar(mensaje);
    }

    function idsDelCarrito(ids) {
        return Array.isArray(ids) && ids.length > 0 && ids.every(id => lineas.has(id));
    }

    function revisarCodigosCambiados(ids) {
        for (const id of ids) {
            const linea = lineas.get(id);
            linea.indisponible = true;
            actualizarLinea(linea);
        }
        mostrarTotales();
        avisar("Cambió la asociación de un código de barras. Quita las líneas marcadas y vuelve a agregar los productos correctos.");
        return lineas.get(ids[0]).fila.querySelector("[data-quitar]");
    }

    async function resolverRechazo(status, datos) {
        if (status === 410 && datos.error === "operacion_retirada") {
            mostrarConflicto(datos.mensaje);
            return elemento("cerrar-intento");
        }
        if (status === 409 && datos.error === "clave_en_conflicto") {
            mostrarConflicto("La clave está asociada a otra solicitud. Revisa el historial antes de continuar.");
            return elemento("cerrar-intento");
        }

        const conservarClave = pendiente.clave;
        if (status === 409 && datos.error === "codigo_barras_cambiado" && idsDelCarrito(datos.producto_ids)) {
            await retirarPendiente();
            claveEdicion = conservarClave;
            return revisarCodigosCambiados(datos.producto_ids);
        }
        if (status === 409 && ["caja_no_abierta", "sesion_requerida", "sesion_cambiada"].includes(datos.error)) {
            const otraCaja = aplicarCaja(leerSesion(datos));
            resumenCaja?.actualizar(otraCaja);
            await retirarPendiente();
            claveEdicion = null;
            estadoDisponible = true;
            avisar(sesionActual
                ? "Tu caja cambió. La venta no se registró. Revisa el borrador para la nueva sesión."
                : "La caja está cerrada. La venta no se registró y sus datos se conservan.");
            return error;
        }
        if (status === 409 && datos.error === "precio_cambiado"
            && Array.isArray(datos.productos) && datos.productos.length
            && datos.productos.every(p => lineas.has(p?.producto_id) && enteroPositivo(p.precio_vigente, MAX_SUBTOTAL))) {
            await retirarPendiente();
            claveEdicion = conservarClave;
            preciosNuevos = new Map(datos.productos.map(p => [p.producto_id, p.precio_vigente]));
            mostrarPrecios();
            return elemento("aplicar-precios");
        }

        const ids = datos.error === "precio_catalogo_invalido" ? [datos.producto_id] : datos.producto_ids;
        if (status === 409 && ["productos_no_disponibles", "precio_catalogo_invalido"].includes(datos.error)
            && Array.isArray(ids) && ids.length && ids.every(id => lineas.has(id))) {
            await retirarPendiente();
            claveEdicion = conservarClave;
            for (const id of ids) {
                lineas.get(id).indisponible = true;
                actualizarLinea(lineas.get(id));
            }
            mostrarTotales();
            avisar("Quita las líneas no disponibles para continuar. Los demás productos se conservan.");
            return lineas.get(ids[0]).fila.querySelector("[data-quitar]");
        }

        if (rechazosDefinitivos.get(status)?.has(datos.error)) {
            await retirarPendiente();
            claveEdicion = conservarClave;
            avisar(typeof datos.mensaje === "string" ? datos.mensaje : "El servidor rechazó los datos de la venta.");
            return error;
        }
        throw new Error("Resultado desconocido");
    }

    async function enviarVenta(datos) {
        if (leyendo || enviando || revisarClave || preciosNuevos || (!cajaPermiteVender() && !pendiente)) return;
        estado.textContent = "";
        elemento("sesion").hidden = true;
        avisar();
        if (!pendiente && (!datos || !guardarIntento(datos))) {
            if (datos) {
                cerrarRevision(false);
                error.focus();
            }
            return;
        }

        enviando = true;
        if (datos) mostrarEnvioEnDialogo(true);
        mostrarEstado();
        estado.textContent = "Registrando venta…";
        const control = new AbortController();
        const limite = window.setTimeout(() => control.abort(), 12_000);
        let destino = registrar;
        let registrada = null;
        try {
            await recuperacion.respaldar(almacenamiento);
            const respuesta = await fetch(raiz.dataset.registro, {
                method: "POST",
                credentials: "same-origin",
                redirect: "manual",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
                    "Idempotency-Key": pendiente.clave,
                    "X-Stockex-Account": usuario,
                },
                body: pendiente.cuerpo,
                signal: control.signal,
            });
            estado.textContent = "";
            if (respuesta.type === "opaqueredirect" || respuesta.status === 401 || respuesta.status === 403) {
                elemento("sesion").hidden = false;
                avisar("La sesión venció o el acceso fue rechazado. Vuelve a abrir el punto de venta con la misma cuenta.");
            } else if (respuesta.status === 503) {
                avisar("El registro está ocupado. Reintenta para comprobar si la venta se registró.");
            } else if (respuesta.headers.get("Content-Type")?.includes("application/json")) {
                const datos = await respuesta.json();
                const status = respuesta.status;
                if ([200, 201].includes(status)
                    && confirmacionValida(datos, status, usuario, JSON.parse(pendiente.cuerpo))) {
                    await retirarPendiente();
                    await confirmar(datos);
                    registrada = datos;
                } else {
                    destino = await resolverRechazo(status, datos);
                }
            } else {
                throw new Error("Respuesta inesperada");
            }
        } catch {
            estado.textContent = "";
            avisar("No se pudo verificar el resultado. Reintenta para recuperar la misma venta.");
        } finally {
            window.clearTimeout(limite);
            enviando = false;
            if (datos) {
                cerrarRevision(false);
                mostrarEnvioEnDialogo(false);
            }
            mostrarEstado();
            if (registrada) enfocarEntrada();
            else destino.focus();
        }
        if (registrada) {
            resumenCaja?.confirmar(registrada);
            avisarCambioVentasCaja("ventas");
        }
    }

    formulario.addEventListener("submit", evento => {
        evento.preventDefault();
        if (leyendo || enviando || dialogo.open || lector?.abierto() || document.hidden || document.body.hasAttribute("data-stockex-sesion-pendiente")
            || revisarClave || preciosNuevos || (!cajaPermiteVender() && !pendiente)) return;
        if (pendiente) return enviarVenta();
        if (altaPendiente()) return;
        if (cambioDeCaja()) {
            sesionBorrador = sesionActual;
            conservarBorrador();
            mostrarEstado();
            avisar(`Borrador revisado para tu caja #${sesionActual}. Confirma nuevamente para registrar la venta.`, registrar);
            return;
        }
        avisar();
        const datos = armarDatos();
        if (!datos) return;
        abrirRevision(datos, evento.submitter ?? document.activeElement);
    });

    formulario.addEventListener("keydown", evento => {
        if (evento.key === "Escape" && evento.target === consulta) evento.stopPropagation();
        if (evento.key !== "Enter") return;
        const enBusqueda = bloqueBusqueda.contains(evento.target);
        const atajo = evento.ctrlKey && !evento.shiftKey && !evento.altKey && !evento.metaKey;
        if (!atajo && evento.target.closest("button[type=button], textarea")) return;
        evento.preventDefault();
        if (atajo && !enBusqueda && !evento.repeat && !evento.isComposing && !bloqueado()) formulario.requestSubmit();
    });
    registrar.addEventListener("click", evento => {
        if (evento.detail > 1) evento.preventDefault();
    });

    formulario.addEventListener("change", ({target}) => {
        if (target.name === "modalidad") {
            avisar();
            mostrarModalidad();
            enfocarEntrada();
        } else if (target.name === "metodo") {
            avisar();
            mostrarTotales();
        }
    });

    const avisarMonto = avisoNumerico("Ingresa pesos enteros. Usa puntos solo para separar miles, como en 5.000.");
    for (const entrada of [monto, recibido]) {
        restringirEntradaNumerica(entrada, {
            conMiles: true, maximo: MAX_MONTO,
            avisar: avisarMonto,
            actualizar() {
                entrada.removeAttribute("aria-invalid");
                mostrarTotales();
            },
        });
        entrada.addEventListener("blur", () => {
            const valor = montoCL(entrada.value);
            if (valor !== null) {
                const formateado = enteroCL.format(valor);
                if (entrada.value !== formateado) entrada.value = formateado;
            } else if (entrada.value && !FORMATO_CLP.test(entrada.value)) avisarMonto(true);
        });
    }

    elemento("aplicar-precios").addEventListener("click", () => {
        for (const [id, precio] of preciosNuevos) {
            const linea = lineas.get(id);
            linea.precio = precio;
            actualizarLinea(linea);
        }
        preciosNuevos = null;
        elemento("precios").hidden = true;
        mostrarTotales();
        mostrarEstado();
        const total = totalVisual();
        if (total === null) {
            avisar("El subtotal de una línea supera el importe permitido. Revisa la cantidad.", error);
        } else if (enEfectivo() && recibido.value !== "" && (montoCL(recibido.value) ?? 0) < total) {
            invalidar("Corrige el efectivo recibido para cubrir el nuevo total.", recibido);
        } else {
            estado.textContent = "Precios actualizados. Revisa el total y registra la venta.";
            registrar.focus();
        }
    });

    elemento("cerrar-intento").addEventListener("click", async () => {
        const aceptada = await stockexConfirmar({
            titulo: "Cerrar intento de venta", detalle: "Comprueba el resultado en el historial antes de quitar el intento guardado. Se borrará el borrador de esta pestaña.",
            accion: "Cerrar intento", peligro: true,
        });
        if (!aceptada) return;
        try {
            await retirarPendiente();
        } catch {
            avisar("El almacenamiento de esta pestaña sigue sin estar disponible.", error);
            return;
        }
        revisarClave = false;
        elemento("clave-conflicto").hidden = true;
        avisar();
        await limpiarVenta();
        mostrarEstado();
        enfocarEntrada();
    });

    // Si el navegador conserva la página en su historial, vuelve a validar la cuenta antes de mostrarla.
    window.addEventListener("pagehide", evento => {
        if (evento.persisted) raiz.hidden = true;
    });
    window.addEventListener("pageshow", evento => {
        if (evento.persisted) window.location.reload();
    });

    protegerBorradorStockex(formulario,
        () => pendiente || altaPendiente() || lineas.size || monto.value.trim() || recibido.value.trim(),
        () => window.removeEventListener("beforeunload", advertirSalida));

    mostrarEstado();
    await Promise.all([leerAlta(), recuperarIntento()]);
    leyendo = false;
    recuperarBorradorAlta();
    mostrarModalidad();
    mostrarLineas();
    mostrarEstado();
    if (revisarClave) elemento("cerrar-intento").focus();
    else if (pendiente) registrar.focus();
    else enfocarEntrada();
}

document.querySelectorAll("[data-punto-venta]").forEach(montarPuntoVenta);
