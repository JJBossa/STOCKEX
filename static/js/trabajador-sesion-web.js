/* Las autorizaciones viajan con documentos vivos, identificados por el navegador. */
const cabecera = "X-Stockex-Tab";
const base = new Promise((resolve, reject) => {
    const solicitud = indexedDB.open("stockex-pestanas", 1);
    solicitud.onupgradeneeded = () => solicitud.result.createObjectStore("documentos");
    solicitud.onsuccess = () => resolve(solicitud.result);
    solicitud.onerror = () => reject(solicitud.error);
});
const bytes = new TextEncoder();
const recientes = new Map();
const suspensiones = new Map();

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
    if (typeof evento.data?.sesionPendiente !== "boolean" || evento.source?.type !== "window") return;
    const id = evento.source.id;
    const bloqueada = evento.data.sesionPendiente;
    const previa = suspensiones.get(id)?.guardada.catch(() => {}) ?? Promise.resolve();
    const guardada = previa.then(() => guardarSuspension(id, bloqueada));
    suspensiones.set(id, {bloqueada, guardada});
    evento.waitUntil(guardada.then(() => {
        if (suspensiones.get(id)?.guardada === guardada) suspensiones.delete(id);
    }));
});

async function enviar(evento, url) {
    const solicitud = evento.request;
    const navegacion = solicitud.mode === "navigate";
    const entrada = navegacion && solicitud.method === "POST"
        && ["/login/", "/admin/login/"].includes(url.pathname);
    const id = evento.replacesClientId || evento.clientId;
    if (!entrada && !["GET", "HEAD", "OPTIONS"].includes(solicitud.method) && await suspendida(id)) {
        return Response.json({error: "Espera la comprobación de sesión y vuelve a intentar.", codigo: "sesion_web"}, {
            status: 403, headers: {"Cache-Control": "no-store"},
        });
    }
    const token = (navegacion && await leer(evento.resultingClientId)) || await leer(id);
    const headers = new Headers(solicitud.headers);
    headers.delete(cabecera);
    headers.delete("X-Stockex-Worker");
    if (token) headers.set(cabecera, token);
    if (entrada) headers.set("X-Stockex-Worker", "1");
    if (navegacion && token && !entrada) await guardar(evento.resultingClientId, token);
    if (!token && !entrada && !solicitud.headers.has(cabecera) && !solicitud.headers.has("X-Stockex-Worker")) {
        return fetch(solicitud);
    }

    const respuesta = await fetch(new Request(solicitud, {headers}));
    const nuevo = entrada && respuesta.headers.get(cabecera);
    if (nuevo) {
        await guardar(evento.resultingClientId, nuevo);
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
    evento.respondWith(enviar(evento, url));
});
