const CANAL = "stockex.ventas-caja.v1";
let receptor;

function abrirCanal() {
    try {
        return new BroadcastChannel(CANAL);
    } catch {
        return null;
    }
}

export function avisarCambioVentasCaja(tipo) {
    const canal = receptor ?? abrirCanal();
    if (!canal) return;
    try {
        canal.postMessage(tipo);
    } catch {
        // La pestaña conserva el refresco por visibilidad y la consulta manual.
    } finally {
        if (canal !== receptor) canal.close();
    }
}

export function escucharCambiosVentasCaja(escuchar) {
    receptor ??= abrirCanal();
    receptor?.addEventListener("message", ({data}) => {
        if (data === "ventas" || data === "caja") escuchar(data);
    });
}
