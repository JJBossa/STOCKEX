// Peticiones auxiliares para inspeccionar datos fuera de los recorridos de navegador.
export function peticionWeb(pagina, metodo, url, opciones = {}) {
    return pagina.request[metodo](url, opciones);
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
