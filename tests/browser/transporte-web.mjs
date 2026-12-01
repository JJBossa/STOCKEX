// El cliente HTTP de Playwright no pasa por el service worker de la pestaña.
export async function peticionWeb(pagina, metodo, url, opciones = {}) {
    let token;
    const referencia = pagina.locator('meta[name="stockex-session"]');
    if (await referencia.count()) {
        const destino = new URL("/sesion/vigente/", pagina.url());
        destino.searchParams.set("comprobacion", String(performance.now()));
        const solicitud = pagina.context().waitForEvent("request", {
            predicate: r => r.url() === destino.href && Boolean(r.serviceWorker()),
        });
        await pagina.evaluate(async ruta => {
            const referencia = document.querySelector('meta[name="stockex-session"]').content;
            await fetch(ruta, {cache: "no-store", headers: {"X-Stockex-Session": referencia}});
        }, destino.href);
        token = (await solicitud).headers()["x-stockex-tab"];
    }
    return pagina.request[metodo](url, {
        ...opciones,
        headers: {...opciones.headers, ...(token ? {"X-Stockex-Tab": token} : {})},
    });
}

// Autoriza la navegación del ensayo y mantiene deshabilitados los scripts del documento.
export async function prepararSinJavaScript(pagina) {
    const sesion = await pagina.context().newCDPSession(pagina);
    await sesion.send("Emulation.setScriptExecutionDisabled", {value: false});
    try {
        await pagina.evaluate(async () => {
            await navigator.serviceWorker.register("/stockex-sesion-worker.js");
            await navigator.serviceWorker.ready;
        });
        await pagina.waitForFunction(() => Boolean(navigator.serviceWorker.controller), null, {polling: 25});
    } finally {
        await sesion.send("Emulation.setScriptExecutionDisabled", {value: true});
        await sesion.detach();
    }
}

export function respuestaWeb(pagina, predicado, opciones) {
    return pagina.context().waitForEvent("response", {predicate: predicado, ...opciones});
}

export function leerIntento(pagina, nombre) {
    return pagina.evaluate(async clave => {
        const {recuperacion} = await import("/static/js/recuperacion-web.js");
        return JSON.parse(recuperacion.getItem(clave));
    }, nombre);
}
