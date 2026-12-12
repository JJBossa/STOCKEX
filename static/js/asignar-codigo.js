import {montarLector} from "./lector-codigos.js";

const raiz = document.querySelector("[data-comprobar-sku]");
if (raiz) {
    const campo = document.getElementById(raiz.dataset.campoSku);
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
        async resolver({codigo}, signal) {
            const url = new URL(raiz.dataset.comprobarSku, location.href);
            url.searchParams.set("codigo", codigo);
            const respuesta = await fetch(url, {cache: "no-store", redirect: "error", signal});
            if (!respuesta.ok) throw new Error("Validación de SKU no disponible");
            const {disponible} = await respuesta.json();
            if (!disponible) return {mensaje: `El código «${codigo}» ya pertenece a otro producto.`};
            const anterior = campo.value.trim() || campo.defaultValue.trim();
            if (anterior && anterior !== codigo) {
                return {
                    mensaje: `¿Reemplazar «${anterior}» por «${codigo}»? Las futuras importaciones deben usar el código nuevo.`,
                    confirmar: () => aplicar(codigo),
                };
            }
            return {ok: true, mensaje: aplicar(codigo)};
        },
    });
}
