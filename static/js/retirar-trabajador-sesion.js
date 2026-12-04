(() => {
    try {
        sessionStorage.removeItem("stockex.revision-trabajador.stk10e4d-recarga");
    } catch {
        // El registro del trabajador se puede actualizar sin acceso a sessionStorage.
    }
    const script = document.currentScript.dataset.worker;
    const url = new URL(script, location.href);
    const alcance = new URL("/", url).href;

    // Solo actualiza el registro anterior de STOCKEX. Una instalación nueva
    // utiliza la sesión Django directamente, incluso sin soporte de workers.
    navigator.serviceWorker?.getRegistration(alcance).then(registro => {
        const actual = registro?.active ?? registro?.waiting ?? registro?.installing;
        if (registro?.scope === alcance && actual?.scriptURL === url.href) {
            return registro.update();
        }
    }).catch(() => {});
})();
