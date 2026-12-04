function stockexSignal(milisegundos, exterior) {
    if (typeof AbortSignal.timeout === "function" && (!exterior || typeof AbortSignal.any === "function")) {
        const limite = AbortSignal.timeout(milisegundos);
        return exterior ? AbortSignal.any([exterior, limite]) : limite;
    }
    const control = new AbortController();
    const cancelar = () => {
        clearTimeout(limite);
        exterior?.removeEventListener("abort", cancelar);
        control.abort();
    };
    const limite = setTimeout(cancelar, milisegundos);
    if (exterior?.aborted) cancelar();
    else exterior?.addEventListener("abort", cancelar, {once: true});
    return control.signal;
}
