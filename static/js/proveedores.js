(() => {
    const selector = '[aria-invalid="true"], [data-proveedor-error]';
    const modal = document.querySelector("[data-proveedor-edicion-invalida]");
    if (!modal) {
        document.querySelector(selector)?.focus();
        return;
    }
    const disparador = document.querySelector(`[data-bs-target="#${modal.id}"]`);
    modal.addEventListener("shown.bs.modal", () => modal.querySelector(selector)?.focus(), {once: true});
    modal.addEventListener("hidden.bs.modal", () => disparador?.focus(), {once: true});
    bootstrap.Modal.getOrCreateInstance(modal).show();
})();
