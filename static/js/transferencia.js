(() => {
    const formulario = document.querySelector("#formTransferencia");
    const origen = formulario.elements.almacen_origen;
    const destino = formulario.elements.almacen_destino;
    const producto = document.querySelector("#selectProducto");
    const cantidad = document.querySelector("#inputCantidad");
    const errorLineas = document.querySelector("#transferencia-lineas-error");
    const lista = document.querySelector("#listaProductos");
    const lineas = JSON.parse(document.querySelector("#transferencia-lineas-iniciales").textContent);
    const errores = new Map([
        [producto, document.querySelector("#transferencia-producto-error")],
        [cantidad, document.querySelector("#transferencia-cantidad-error")],
        [origen, document.querySelector("#selectAlmacenOrigen-error")],
        [destino, document.querySelector("#selectAlmacenDestino-error")],
    ]);

    function mostrarError(campo, mensaje = "") {
        campo.classList.toggle("is-invalid", Boolean(mensaje));
        if (mensaje) {
            campo.setAttribute("aria-invalid", "true");
            campo.setAttribute("aria-errormessage", errores.get(campo).id);
        } else if (campo.hasAttribute("aria-errormessage")) {
            campo.removeAttribute("aria-invalid");
            campo.removeAttribute("aria-errormessage");
        }
        errores.get(campo).textContent = mensaje;
    }

    function actualizarAlmacenes() {
        for (const opcion of origen.options) opcion.disabled = Boolean(opcion.value && opcion.value === destino.value);
        for (const opcion of destino.options) opcion.disabled = Boolean(opcion.value && opcion.value === origen.value);
    }

    function mostrarLineas() {
        lista.replaceChildren();
        for (const [indice, linea] of lineas.entries()) {
            const fila = lista.insertRow();
            fila.insertCell().textContent = linea.nombre;
            fila.insertCell().textContent = linea.cantidad;
            const quitar = document.createElement("button");
            quitar.type = "button";
            quitar.className = "btn btn-sm btn-outline-danger";
            quitar.textContent = "Quitar";
            quitar.setAttribute("aria-label", `Quitar ${linea.nombre}`);
            quitar.addEventListener("click", () => {
                lineas.splice(indice, 1);
                mostrarLineas();
                (lista.rows[Math.min(indice, lineas.length - 1)]?.querySelector("button") ?? producto).focus();
            });
            fila.insertCell().append(quitar);
        }
        document.querySelector("#transferencia-lineas").hidden = !lineas.length;
        document.querySelector("#transferencia-sin-productos").hidden = Boolean(lineas.length);
        formulario.elements.items.value = JSON.stringify(lineas);
    }

    function agregar() {
        const repetido = lineas.some(linea => linea.producto_id === producto.value);
        if (!producto.value || repetido) {
            mostrarError(producto, repetido ? "El producto ya está en la lista." : "Selecciona un producto.");
            producto.focus();
            return;
        }
        const unidades = cantidad.valueAsNumber;
        if (!Number.isInteger(unidades) || unidades < 1 || unidades > Number(cantidad.max)) {
            mostrarError(cantidad, "Ingresa una cantidad entera dentro del rango permitido.");
            cantidad.focus();
            return;
        }
        lineas.push({producto_id: producto.value, nombre: producto.selectedOptions[0].text, cantidad: unidades});
        mostrarLineas();
        errorLineas.hidden = true;
        producto.value = "";
        cantidad.value = 1;
        producto.focus();
    }

    for (const campo of [origen, destino]) campo.addEventListener("change", () => {
        mostrarError(campo);
        actualizarAlmacenes();
    });
    producto.addEventListener("change", () => mostrarError(producto));
    cantidad.addEventListener("input", () => mostrarError(cantidad));
    document.querySelector("#transferencia-agregar").addEventListener("click", agregar);
    formulario.addEventListener("submit", evento => {
        const faltante = [origen, destino].find(campo => !campo.value);
        if (faltante) {
            evento.preventDefault();
            mostrarError(faltante, "Selecciona un almacén.");
            faltante.focus();
        } else if (origen.value === destino.value) {
            evento.preventDefault();
            mostrarError(destino, "El almacén origen y destino deben ser distintos.");
            destino.focus();
        } else if (!lineas.length) {
            evento.preventDefault();
            errorLineas.textContent = "Agrega al menos un producto a la transferencia.";
            errorLineas.hidden = false;
            errorLineas.focus();
        }
    });

    actualizarAlmacenes();
    mostrarLineas();
    (formulario.querySelector('[aria-invalid="true"]') ?? document.querySelector("#transferencia-error-servidor"))?.focus();
})();
