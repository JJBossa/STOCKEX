/* Las autorizaciones viajan con documentos vivos, identificados por el navegador. */
const cabecera = "X-Stockex-Tab";
const rutaTraspaso = "/sesion/navegar/";
const campoTraspaso = "_stockex_traspaso";
const seguros = new Set(["GET", "HEAD", "OPTIONS"]);
const base = new Promise((resolve, reject) => {
    const solicitud = indexedDB.open("stockex-pestanas", 1);
    solicitud.onupgradeneeded = () => solicitud.result.createObjectStore("documentos");
    solicitud.onsuccess = () => resolve(solicitud.result);
    solicitud.onerror = () => reject(solicitud.error);
});
const bytes = new TextEncoder();
const recientes = new Map();
const suspensiones = new Map();
const traspasos = new Map();
let navegacionNativa = false;

function recordar(id, token) {
    recientes.delete(id);
    recientes.set(id, token);
    if (recientes.size > 64) recientes.delete(recientes.keys().next().value);
}

async function huellaDocumento(id) {
    const resumen = await crypto.subtle.digest("SHA-256", bytes.encode("documento:" + id));
    return Array.from(new Uint8Array(resumen), b => b.toString(16).padStart(2, "0")).join("");
}

async function material(id) {
    const indice = await huellaDocumento(id);
    const secreto = await crypto.subtle.digest("SHA-256", bytes.encode("credencial:" + id));
    const clave = await crypto.subtle.importKey("raw", secreto, "AES-GCM", false, ["encrypt", "decrypt"]);
    return {indice, clave};
}

async function leerRegistro(indice) {
    const db = await base;
    return new Promise((resolve, reject) => {
        const solicitud = db.transaction("documentos").objectStore("documentos").get(indice);
        solicitud.onsuccess = () => resolve(solicitud.result);
        solicitud.onerror = () => reject(solicitud.error);
    });
}

async function leer(id) {
    if (!id) return "";
    if (recientes.has(id)) return recientes.get(id);
    const {indice, clave} = await material(id);
    const registro = await leerRegistro(indice);
    if (!registro) return "";
    const dato = await crypto.subtle.decrypt({name: "AES-GCM", iv: registro.iv}, clave, registro.dato);
    const token = new TextDecoder().decode(dato);
    recordar(id, token);
    return token;
}

async function guardar(id, token) {
    if (!id || recientes.get(id) === token) return;
    const {indice, clave} = await material(id);
    const db = await base;
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const dato = await crypto.subtle.encrypt({name: "AES-GCM", iv}, clave, bytes.encode(token));
    await new Promise((resolve, reject) => {
        const tx = db.transaction("documentos", "readwrite");
        tx.oncomplete = resolve;
        tx.onabort = () => reject(tx.error);
        tx.objectStore("documentos").put({iv, dato}, indice);
    });
    recordar(id, token);
}

self.addEventListener("install", evento => evento.waitUntil(base.then(() => self.skipWaiting())));
self.addEventListener("activate", evento => evento.waitUntil(self.clients.claim()));

async function guardarSuspension(id, bloqueada) {
    const indice = "suspension:" + await huellaDocumento(id);
    const db = await base;
    await new Promise((resolve, reject) => {
        const tx = db.transaction("documentos", "readwrite");
        tx.oncomplete = resolve;
        tx.onabort = () => reject(tx.error);
        const documentos = tx.objectStore("documentos");
        if (bloqueada) documentos.put(true, indice);
        else documentos.delete(indice);
    });
}

async function suspendida(id) {
    if (!id) return false;
    const cambio = suspensiones.get(id);
    if (cambio) return cambio.bloqueada;
    const valor = await leerRegistro("suspension:" + await huellaDocumento(id));
    return suspensiones.get(id)?.bloqueada ?? Boolean(valor);
}

self.addEventListener("message", evento => {
    if (evento.source?.type !== "window") return;
    if (evento.data?.consultarNavegacion === true) {
        evento.ports[0]?.postMessage({navegacionNativa});
        return;
    }
    if (evento.data?.prepararNavegacion && evento.ports[0]) {
        evento.waitUntil(prepararTraspaso(evento).then(
            ticket => evento.ports[0].postMessage({ticket}),
            () => evento.ports[0].postMessage({error: true}),
        ));
        return;
    }
    if (typeof evento.data?.sesionPendiente !== "boolean") return;
    const id = evento.source.id;
    const bloqueada = evento.data.sesionPendiente;
    const previa = suspensiones.get(id)?.guardada.catch(() => {}) ?? Promise.resolve();
    const guardada = previa.then(() => guardarSuspension(id, bloqueada));
    suspensiones.set(id, {bloqueada, guardada});
    evento.waitUntil(guardada.then(() => {
        if (suspensiones.get(id)?.guardada === guardada) suspensiones.delete(id);
    }));
});

async function prepararTraspaso(evento) {
    const {destino, metodo} = evento.data.prepararNavegacion;
    const url = new URL(destino);
    const id = evento.source.id;
    if (url.origin !== self.location.origin || url.username || url.password
        || url.pathname === rutaTraspaso || !["GET", "POST"].includes(metodo)
        || evento.source.frameType === "nested") return "";
    const token = await leer(id);
    if (!token || await suspendida(id)) return "";
    const ahora = Date.now();
    for (const [ticket, traspaso] of traspasos) {
        if (traspaso.id === id || traspaso.vence < ahora) traspasos.delete(ticket);
    }
    if (traspasos.size >= 32) return "";
    const ticket = Array.from(crypto.getRandomValues(new Uint8Array(24)), b => b.toString(16).padStart(2, "0")).join("");
    const origen = new URL(evento.source.url);
    origen.hash = "";
    traspasos.set(ticket, {id, origen: origen.href, token, destino: url, metodo, vence: ahora + 15_000});
    return ticket;
}

function errorTemporal(solicitud, escritura = !seguros.has(solicitud.method)) {
    const headers = {"Cache-Control": "no-store", "X-Stockex-Session-State": "temporal"};
    const lectura = seguros.has(solicitud.method);
    const mensaje = escritura
        ? "No se pudo confirmar el envío. Vuelve a la página anterior y comprueba el resultado antes de enviarlo de nuevo."
        : lectura ? "No pudimos abrir la página. Revisa tu conexión y vuelve a intentar."
            : "No pudimos abrir la página. Vuelve a la página anterior y selecciona el destino de nuevo.";
    return new Response(`<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
        <title>Página no disponible · STOCKEX</title><main><h1>Página no disponible</h1><p>${mensaje}</p>
        ${lectura ? '<p><a href="">Volver a intentar</a></p>' : ""}</main></html>`, {
        status: 503, headers: {...headers, "Content-Type": "text/html; charset=utf-8"},
    });
}

async function recibirTraspaso(evento, url) {
    const solicitud = evento.request;
    const lectura = url.pathname === rutaTraspaso;
    const datos = await solicitud.clone().formData();
    const ticket = datos.get(campoTraspaso);
    if (!ticket && !lectura) return null;
    const traspaso = traspasos.get(ticket);
    traspasos.delete(ticket);
    const emisores = [evento.replacesClientId, evento.clientId].filter(Boolean);
    if (!traspaso || traspaso.vence < Date.now() || !evento.resultingClientId
        || emisores.some(id => id !== traspaso.id)
        || (!emisores.length && solicitud.referrer !== traspaso.origen)
        || traspaso.metodo !== (lectura ? "GET" : "POST")
        || (!lectura && traspaso.destino.href.split("#")[0] !== url.href)
        || await suspendida(traspaso.id)) {
        return {respuesta: errorTemporal(solicitud, !lectura)};
    }
    if (lectura) {
        await guardar(evento.resultingClientId, traspaso.token);
        return {respuesta: Response.redirect(traspaso.destino.href, 303)};
    }
    datos.delete(campoTraspaso);
    return {token: traspaso.token, datos};
}

async function enviar(evento, url) {
    const solicitud = evento.request;
    const navegacion = solicitud.mode === "navigate";
    const entrada = navegacion && solicitud.method === "POST"
        && ["/login/", "/admin/login/"].includes(url.pathname);
    if (navegacion && evento.replacesClientId && evento.clientId && evento.replacesClientId !== evento.clientId) {
        return errorTemporal(solicitud, !seguros.has(solicitud.method) && url.pathname !== rutaTraspaso);
    }
    const id = evento.replacesClientId || evento.clientId;
    if (!entrada && !seguros.has(solicitud.method) && await suspendida(id)) {
        return Response.json({error: "Espera la comprobación de sesión y vuelve a intentar.", codigo: "sesion_web"}, {
            status: 403, headers: {"Cache-Control": "no-store"},
        });
    }
    let token = !entrada && ((navegacion && await leer(evento.resultingClientId)) || await leer(id));
    let datos;
    const tipo = solicitud.headers.get("Content-Type") || "";
    if (navegacion && solicitud.method === "POST" && !entrada
        && (url.pathname === rutaTraspaso || ((!navegacionNativa || !token || traspasos.size)
            && /^(application\/x-www-form-urlencoded|multipart\/form-data)\b/i.test(tipo)))) {
        const traspaso = await recibirTraspaso(evento, url);
        if (traspaso?.respuesta) return traspaso.respuesta;
        token ||= traspaso?.token;
        datos = traspaso?.datos;
    }
    const headers = new Headers(solicitud.headers);
    headers.delete(cabecera);
    headers.delete("X-Stockex-Worker");
    if (token) headers.set(cabecera, token);
    if (entrada) headers.set("X-Stockex-Worker", "1");
    if (navegacion && token && !entrada) await guardar(evento.resultingClientId, token);
    if (!token && !entrada && !solicitud.headers.has(cabecera) && !solicitud.headers.has("X-Stockex-Worker")) {
        return fetch(solicitud);
    }

    let opciones = {headers};
    if (datos) {
        headers.delete("Content-Type");
        const body = tipo.startsWith("application/x-www-form-urlencoded") ? new URLSearchParams(datos) : datos;
        opciones = {headers, body};
    }
    const respuesta = await fetch(new Request(solicitud, opciones));
    const nuevo = entrada && respuesta.headers.get(cabecera);
    if (nuevo) {
        await guardar(evento.resultingClientId, nuevo);
        navegacionNativa = Boolean(id && evento.resultingClientId);
        return Response.redirect(new URL(respuesta.headers.get("X-Stockex-Next"), url), 303);
    }
    return respuesta;
}

self.addEventListener("fetch", evento => {
    const url = new URL(evento.request.url);
    if (
        url.origin !== self.location.origin
        || url.pathname.startsWith("/static/")
        || url.pathname === "/favicon.ico"
        || url.pathname === "/manifest.webmanifest"
    ) return;
    const respuesta = enviar(evento, url);
    evento.respondWith(evento.request.mode === "navigate"
        ? respuesta.catch(() => errorTemporal(evento.request, !seguros.has(evento.request.method) && url.pathname !== rutaTraspaso))
        : respuesta);
});
