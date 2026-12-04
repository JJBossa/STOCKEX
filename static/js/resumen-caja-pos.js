import {escucharCambiosVentasCaja} from "./cambios-ventas-caja.js";

const pesos = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const entero = new Intl.NumberFormat("es-CL");
const opcionesHora = {timeZone: "America/Santiago", hour: "2-digit", minute: "2-digit", hourCycle: "h23"};
const hora = new Intl.DateTimeFormat("es-CL", opcionesHora);
const horaConsulta = new Intl.DateTimeFormat("es-CL", {...opcionesHora, second: "2-digit"});
const metodos = ["efectivo", "tarjeta", "transferencia", "credito"];
const montoValido = valor => typeof valor === "string" && /^-?\d+$/.test(valor);
const idValido = id => Number.isSafeInteger(id) && id > 0;
const fechaValida = fecha => typeof fecha === "string" && Number.isFinite(Date.parse(fecha));
const uuid = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i;

function datosValidos(datos) {
    if (!fechaValida(datos.consultado_en)) return false;
    if (datos.abierta === false) {
        return datos.sesion_caja_id === null && datos.version_resumen === null && datos.resumen === null;
    }
    const resumen = datos.resumen;
    return datos.abierta === true && idValido(datos.sesion_caja_id) && uuid.test(datos.version_resumen)
        && resumen && montoValido(resumen.total) && Number.isSafeInteger(resumen.cantidad) && resumen.cantidad >= 0
        && metodos.every(metodo => montoValido(resumen.pagos?.[metodo]))
        && (!("otros" in resumen.pagos) || montoValido(resumen.pagos.otros))
        && Array.isArray(resumen.recientes) && resumen.recientes.length <= 5
        && resumen.recientes.every(venta => venta && idValido(venta.id) && typeof venta.numero_venta === "string"
            && fechaValida(venta.fecha) && typeof venta.metodo === "string" && montoValido(venta.total)
            && typeof venta.cancelada === "boolean");
}

function ponerHora(nodo, fecha, formato) {
    nodo.dateTime = fecha;
    nodo.textContent = formato.format(new Date(fecha));
}

function proporcion(importe, total) {
    if (importe <= 0n || total <= 0n) return "0%";
    if (importe >= total) return "100%";
    return `${Number(10_000n * importe / total) / 100}%`;
}

export function montarResumenCaja(panel, usuario, aplicarCaja) {
    const buscar = selector => panel.querySelector(selector);
    const cifras = buscar("[data-cifras]");
    const desglose = buscar("#pos-resumen-desglose");
    const recientes = buscar("#pos-resumen-recientes");
    const lista = buscar("[data-recientes]");
    const actualizado = buscar("[data-hora]");
    const estado = buscar("[data-resumen-estado]");
    const reintentar = buscar("[data-reintentar]");
    const desplegar = buscar("[data-desplegar]");
    const referencia = document.querySelector('meta[name="stockex-session"]').content;
    const nombreCookie = "stockex_referencia_web=";
    const cookieActual = () => document.cookie.split(/;\s*/)
        .find(cookie => cookie.startsWith(nombreCookie))?.slice(nombreCookie.length);
    const teniaCookie = cookieActual() === referencia;
    function cambioIdentidad() {
        const cookie = cookieActual();
        return (teniaCookie || cookie !== undefined) && cookie !== referencia;
    }
    let instantanea, control, demora, destacada, finDestacado;
    let verificandoDesdeResumen = false;

    function indicar(tipo, texto, mostrarReintento = false) {
        if (estado.textContent !== texto) estado.textContent = texto;
        estado.dataset.estadoResumen = tipo;
        reintentar.hidden = !mostrarReintento;
    }

    function quitarDestacado() {
        clearTimeout(finDestacado);
        finDestacado = null;
        destacada = null;
        const fila = lista.querySelector("[data-confirmada]");
        if (fila) {
            fila.removeAttribute("data-confirmada");
            fila.querySelector("[data-nueva]").hidden = true;
        }
    }

    function dibujar(datos) {
        const {resumen, consultado_en: consultado} = datos ?? {};
        cifras.hidden = desglose.hidden = recientes.hidden = desplegar.hidden = !resumen;
        actualizado.hidden = !datos;
        if (datos) ponerHora(actualizado.querySelector("time"), consultado, horaConsulta);
        lista.replaceChildren();
        if (!resumen) {
            buscar("[data-total]").textContent = "";
            buscar("[data-cantidad]").textContent = "";
            for (const fila of panel.querySelectorAll("[data-metodo]")) {
                fila.querySelector("[data-importe]").textContent = "";
                fila.querySelector(".pos-resumen-barra > span").style.width = "0%";
            }
            if (!datos) actualizado.querySelector("time").textContent = "";
            return;
        }

        const total = BigInt(resumen.total);
        buscar("[data-total]").textContent = pesos.format(total);
        const cantidad = resumen.cantidad;
        buscar("[data-cantidad]").textContent = `${entero.format(cantidad)} ${cantidad === 1 ? "venta vigente" : "ventas vigentes"}`;
        for (const fila of panel.querySelectorAll("[data-metodo]")) {
            const valor = resumen.pagos[fila.dataset.metodo];
            fila.hidden = valor === undefined;
            const importe = BigInt(valor ?? 0);
            fila.querySelector("[data-importe]").textContent = pesos.format(importe);
            fila.querySelector(".pos-resumen-barra > span").style.width = proporcion(importe, total);
        }
        buscar("[data-sin-ventas]").hidden = resumen.recientes.length !== 0;
        for (const venta of resumen.recientes) {
            const fila = buscar("[data-plantilla-venta]").content.firstElementChild.cloneNode(true);
            fila.dataset.venta = venta.id;
            const numero = fila.querySelector("[data-numero]");
            const referenciaVenta = venta.numero_venta;
            if (referenciaVenta.length > 19) {
                const breve = document.createElement("span");
                breve.textContent = `${referenciaVenta.slice(0, 8)}…${referenciaVenta.slice(-6)}`;
                breve.setAttribute("aria-hidden", "true");
                const completa = document.createElement("span");
                completa.className = "visually-hidden";
                completa.textContent = referenciaVenta;
                numero.append(breve, completa);
                numero.title = referenciaVenta;
            } else numero.textContent = referenciaVenta;
            ponerHora(fila.querySelector("time"), venta.fecha, hora);
            fila.querySelector("[data-metodo-venta]").textContent = venta.metodo;
            fila.querySelector("[data-importe]").textContent = pesos.format(BigInt(venta.total));
            fila.querySelector("[data-anulada]").hidden = !venta.cancelada;
            if (!venta.cancelada && destacada?.id === venta.id && destacada.sesion === datos.sesion_caja_id) {
                fila.setAttribute("data-confirmada", "");
                fila.querySelector("[data-nueva]").hidden = false;
                finDestacado ||= setTimeout(quitarDestacado, 6000);
            }
            lista.append(fila);
        }
    }

    function borrar() {
        instantanea = null;
        quitarDestacado();
        dibujar(null);
    }

    function presentar(datos) {
        instantanea = datos;
        aplicarCaja(datos.sesion_caja_id);
        dibujar(datos);
        indicar("lista", datos.abierta ? "" : "No tienes una caja abierta");
    }

    function verificarIdentidad() {
        borrar();
        verificandoDesdeResumen = true;
        indicar("verificando", "Verificando sesión…");
        window.dispatchEvent(new Event("stockex:verificar-sesion"));
    }

    function cancelarConsulta() {
        clearTimeout(demora);
        control?.abort();
        control = null;
    }

    async function consultar() {
        if (document.hidden || document.body.hasAttribute("data-stockex-sesion-pendiente")) return;
        if (cambioIdentidad()) return verificarIdentidad();
        const peticion = new AbortController();
        control = peticion;
        indicar("actualizando", "Actualizando resumen…");
        try {
            const respuesta = await fetch(panel.dataset.resumenCaja, {
                credentials: "same-origin", cache: "no-store", redirect: "manual",
                signal: stockexSignal(8000, peticion.signal),
                headers: {"Accept": "application/json", "X-Stockex-Account": usuario, "X-Stockex-Session": referencia},
            });
            if (control !== peticion) return;
            if (cambioIdentidad() || respuesta.type === "opaqueredirect" || respuesta.status === 401
                || respuesta.headers.get("X-Stockex-Session-State") === "invalida") return verificarIdentidad();
            if (respuesta.status === 403) borrar();
            if (!respuesta.ok) throw new Error("Consulta rechazada");
            const datos = await respuesta.json();
            if (control !== peticion || document.hidden || document.body.hasAttribute("data-stockex-sesion-pendiente")) return;
            if (cambioIdentidad() || datos?.usuario_id !== usuario) return verificarIdentidad();
            if (!datosValidos(datos)) throw new Error("Resumen inválido");
            presentar(datos);
        } catch {
            if (control !== peticion) return;
            if (cambioIdentidad()) return verificarIdentidad();
            indicar("error", instantanea ? "No se pudo actualizar el resumen. Datos desactualizados."
                : "No se pudo actualizar el resumen", true);
        } finally {
            if (control === peticion) control = null;
        }
    }

    function actualizar(cambioCaja = false) {
        cancelarConsulta();
        if (cambioCaja) {
            borrar();
            indicar("actualizando", "Actualizando resumen…");
        }
        if (!document.hidden) demora = setTimeout(consultar, 100);
    }

    desplegar.addEventListener("click", () => {
        const abierto = !panel.toggleAttribute("data-plegado");
        desplegar.setAttribute("aria-expanded", String(abierto));
        desplegar.querySelector("span").textContent = abierto ? "Ocultar resumen" : "Ver resumen";
    });
    reintentar.addEventListener("click", () => actualizar());
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) cancelarConsulta();
    });
    window.addEventListener("stockex:sesion-validada", () => {
        if (verificandoDesdeResumen) {
            verificandoDesdeResumen = false;
            indicar("error", "No se pudo actualizar el resumen", true);
        } else actualizar();
    });
    escucharCambiosVentasCaja(tipo => actualizar(tipo === "caja"));

    const inicial = JSON.parse(buscar("#pos-resumen-inicial").textContent);
    buscar("#pos-resumen-inicial").remove();
    if (cambioIdentidad()) verificarIdentidad();
    else if (inicial?.usuario_id === usuario && datosValidos(inicial)) presentar(inicial);
    else indicar("error", "No se pudo actualizar el resumen", true);

    return {
        actualizar,
        confirmar(venta) {
            quitarDestacado();
            if (!venta.repetida) destacada = {id: venta.id, sesion: venta.sesion_caja_id};
            actualizar();
        },
    };
}
