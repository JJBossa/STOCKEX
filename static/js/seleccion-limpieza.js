const monedaLimpieza = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});

function actualizarSeleccionLimpieza(formulario) {
    const elegibles = Array.from(formulario.elements).filter(el => el.name === "ids");
    const elegidas = elegibles.filter(el => el.checked);
    const todas = Array.from(formulario.elements).find(el => el.hasAttribute("data-limpieza-todas"));
    if (todas) {
        todas.hidden = elegibles.length === 0;
        todas.checked = elegibles.length > 0 && elegidas.length === elegibles.length;
        todas.indeterminate = elegidas.length > 0 && elegidas.length < elegibles.length;
    }
    const estado = formulario.querySelector("[data-limpieza-estado]");
    const importe = elegidas.reduce((total, el) => total + BigInt(el.dataset.importe || "0"), 0n);
    estado.textContent = elegidas.length + " seleccionadas"
        + (formulario.hasAttribute("data-limpieza-ventas") ? " · " + monedaLimpieza.format(importe) + " de importe original" : "");
}

function iniciarSeleccionesLimpieza(raiz) {
    raiz.querySelectorAll("form[data-limpieza-seleccion]").forEach(actualizarSeleccionLimpieza);
}

iniciarSeleccionesLimpieza(document);
document.addEventListener("change", event => {
    const campo = event.target;
    const formulario = campo.form;
    if (!formulario?.hasAttribute("data-limpieza-seleccion")) return;
    if (campo.hasAttribute("data-limpieza-todas")) {
        for (const opcion of formulario.elements) {
            if (opcion.name === "ids") opcion.checked = campo.checked;
        }
    }
    actualizarSeleccionLimpieza(formulario);
});
document.addEventListener("stockex:historial-actualizado", event => iniciarSeleccionesLimpieza(event.target));
