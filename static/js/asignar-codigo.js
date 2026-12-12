import {montarLector} from "./lector-codigos.js";

const raiz = document.querySelector("[data-comprobar-codigo]");
if (raiz) {
    const campo = document.getElementById(raiz.dataset.campoCodigo);
    campo.addEventListener("keydown", evento => {
        if (evento.key === "Enter" && !evento.isComposing) evento.preventDefault();
    });
    function aplicar(codigo) {
        campo.value = codigo;
        campo.dispatchEvent(new Event("input", {bubbles: true}));
        campo.dispatchEvent(new Event("change", {bubbles: true}));
        return "Código capturado. Guarda el producto para aplicar el cambio.";
    }
    montarLector(raiz, {
        manual: campo,
        async resolver({codigo, formato}, signal) {
            const url = new URL(raiz.dataset.comprobarCodigo, location.href);
            url.searchParams.set("codigo", codigo);
            if (formato) url.searchParams.set("formato", formato);
            const respuesta = await fetch(url, {cache: "no-store", redirect: "error", signal: stockexSignal(8000, signal)});
            if (!respuesta.ok) throw new Error("Validación de código no disponible");
            const {disponible} = await respuesta.json();
            if (!disponible) return {mensaje: `El código «${codigo}» ya pertenece a otro producto.`};
            const anterior = campo.value.trim() || campo.defaultValue.trim();
            if (anterior && anterior !== codigo) {
                return {
                    mensaje: `¿Reemplazar el código de barras «${anterior}» por «${codigo}»?`,
                    confirmar: () => aplicar(codigo),
                };
            }
            return {ok: true, mensaje: aplicar(codigo)};
        },
    });
}
