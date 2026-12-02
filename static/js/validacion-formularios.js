const formatoSantiago = new Intl.DateTimeFormat("es-CL", {
    timeZone: "America/Santiago", year: "numeric", month: "2-digit", day: "2-digit",
});
const DIA_MS = 86_400_000;

export function mostrarErrorCampo(campo, mensaje) {
    const id = campo.dataset.errorCampo || `${campo.id || campo.name}-error-campo`;
    let aviso = document.getElementById(id);
    if (!aviso && mensaje) {
        aviso = document.createElement("div");
        aviso.id = id;
        aviso.className = "stockex-campo-error";
        aviso.setAttribute("aria-live", "polite");
        campo.after(aviso);
    }
    if (!aviso) return !mensaje;
    if (aviso.textContent !== mensaje) aviso.textContent = mensaje;
    const referencias = new Set((campo.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean));
    if (mensaje) {
        referencias.add(id);
        campo.setAttribute("aria-invalid", "true");
    } else {
        referencias.delete(id);
        campo.removeAttribute("aria-invalid");
    }
    if (referencias.size) campo.setAttribute("aria-describedby", [...referencias].join(" "));
    else campo.removeAttribute("aria-describedby");
    return !mensaje;
}

function fechaSantiago() {
    const partes = Object.fromEntries(formatoSantiago.formatToParts(new Date()).map(({type, value}) => [type, value]));
    return `${partes.year}-${partes.month}-${partes.day}`;
}

export function validarVencimiento(campo, mostrarVacio = false) {
    campo.min = fechaSantiago();
    const {badInput, rangeUnderflow, rangeOverflow, valueMissing} = campo.validity;
    let mensaje = "";
    if (badInput) mensaje = "Ingresa una fecha completa y válida.";
    else if (rangeUnderflow) mensaje = "Elige hoy o una fecha posterior (hora de Chile).";
    else if (rangeOverflow) mensaje = "Ingresa un año de hasta cuatro cifras.";
    else if (mostrarVacio && valueMissing) mensaje = "Indica la fecha de vencimiento.";
    return mostrarErrorCampo(campo, mensaje);
}

function validarFechaOpcional(campo) {
    const {badInput, rangeUnderflow, rangeOverflow} = campo.validity;
    mostrarErrorCampo(campo, badInput || rangeUnderflow || rangeOverflow ? "Ingresa una fecha válida con un año de cuatro cifras." : "");
    const aviso = document.getElementById(campo.dataset.avisoVencido);
    if (aviso) aviso.hidden = !campo.validity.valid || !campo.value || campo.value >= fechaSantiago();
}

export function validarNumero(campo, mostrarVacio = false) {
    const {badInput, valueMissing, rangeUnderflow, rangeOverflow, stepMismatch} = campo.validity;
    let mensaje = "";
    if (badInput) mensaje = "Ingresa un número válido.";
    else if (mostrarVacio && valueMissing) mensaje = "Completa este campo.";
    else if (rangeUnderflow) mensaje = `Ingresa un valor desde ${campo.min}.`;
    else if (rangeOverflow) mensaje = campo.dataset.errorMaximo || `Ingresa un valor de hasta ${campo.max}.`;
    else if (stepMismatch) mensaje = campo.step === "1" ? "Ingresa un número entero." : "Revisa los decimales del valor.";
    return mostrarErrorCampo(campo, mensaje);
}

function validarRango(formulario, mostrarVacios = false) {
    const inicio = formulario.elements.namedItem(formulario.dataset.rangoInicio || "fecha_desde");
    const fin = formulario.elements.namedItem(formulario.dataset.rangoFin || "fecha_hasta");
    const control = formulario.dataset.rangoControl && formulario.elements.namedItem(formulario.dataset.rangoControl);
    const activo = !control || control.value === formulario.dataset.rangoValor;
    const obligatorios = activo && "rangoCompleto" in formulario.dataset;
    const alMenosUna = activo && "rangoUnaFecha" in formulario.dataset;
    const diasMaximos = Number(formulario.dataset.rangoDias);
    const fechaMaxima = formulario.dataset.rangoFechaMaxima || "9999-12-31";
    const dias = (fin.valueAsNumber - inicio.valueAsNumber) / DIA_MS + 1;
    inicio.disabled = fin.disabled = !activo;
    inicio.required = obligatorios || (alMenosUna && !fin.value);
    fin.required = obligatorios;
    inicio.max = "9999-12-31";
    fin.min = activo ? inicio.value : "";
    fin.max = activo ? fechaMaxima : "9999-12-31";
    fin.setCustomValidity("");
    let errorInicio = "";
    let errorFin = "";
    if (activo) {
        if (inicio.validity.badInput || inicio.validity.rangeOverflow) errorInicio = "Ingresa una fecha inicial válida.";
        else if (mostrarVacios && inicio.validity.valueMissing) {
            errorInicio = alMenosUna ? "Indica al menos una fecha del rango." : "Indica la fecha inicial.";
        }
        if (fin.validity.badInput) errorFin = "Ingresa una fecha final válida.";
        else if (fin.validity.rangeUnderflow) errorFin = "La fecha final debe ser igual o posterior a la inicial.";
        else if (fin.validity.rangeOverflow) errorFin = "Elige una fecha final anterior al límite indicado.";
        else if (mostrarVacios && fin.validity.valueMissing) errorFin = "Indica la fecha final.";
        else if (diasMaximos && dias > diasMaximos) errorFin = `El rango admite hasta ${diasMaximos} días.`;
    }
    if (errorFin && !fin.validity.valueMissing) fin.setCustomValidity(errorFin);
    mostrarErrorCampo(inicio, errorInicio);
    mostrarErrorCampo(fin, errorFin);
}

function validarCampo(evento) {
    const campo = evento.target;
    const mostrarVacio = evento.type === "invalid";
    if (campo.matches("[data-vencimiento-vigente]")) validarVencimiento(campo, mostrarVacio);
    if (campo.matches("[data-validar-fecha]")) validarFechaOpcional(campo);
    if (campo.matches("[data-validar-numero], [data-validar-numeros] input[type=number]")) validarNumero(campo, mostrarVacio);
    if (campo.matches("[data-validar-texto]")) {
        let mensaje = "";
        if (campo.validity.patternMismatch) mensaje = campo.dataset.errorPatron;
        else if (campo.required && !campo.value.trim() && (campo.value || mostrarVacio)) {
            mensaje = campo.dataset.validarTexto || "Completa este campo.";
        }
        campo.setCustomValidity(mensaje);
        mostrarErrorCampo(campo, mensaje);
    }
    if (campo.matches("[data-validar-correo]")) {
        const mensaje = campo.validity.typeMismatch ? "Revisa los correos y sepáralos con comas."
            : mostrarVacio && campo.validity.valueMissing ? "Indica al menos un correo." : "";
        mostrarErrorCampo(campo, mensaje);
    }
    const formulario = campo.form;
    if (formulario?.matches("[data-rango-fechas]")
        && (campo.type === "date" || campo.name === formulario.dataset.rangoControl)) {
        validarRango(formulario, mostrarVacio);
    }
    if (formulario?.matches("[data-reporte-programado]") && ["frecuencia", "dia_mes"].includes(campo.name)) {
        validarReporte(formulario);
    }
    const linea = campo.closest("[data-linea-factura]");
    if (linea && campo.matches("[type=number]")) validarLineaFactura(linea);
}

function validarLineaFactura(linea) {
    const cantidad = linea.querySelector('[name^="cantidad_"]');
    const precio = linea.querySelector('[name^="precio_unitario_"]');
    const maximo = Math.floor(9_999_999_999 / Math.max(1, cantidad.valueAsNumber || 1));
    precio.max = String(maximo);
    precio.dataset.errorMaximo = maximo === 9_999_999_999
        ? "Ingresa un precio de hasta 9.999.999.999 pesos."
        : "La cantidad y el precio exceden el importe admitido por línea.";
    validarNumero(precio);
}

function validarReporte(formulario) {
    const frecuencia = formulario.elements.frecuencia.value;
    for (const grupo of formulario.querySelectorAll("[data-frecuencia]")) {
        grupo.hidden = grupo.dataset.frecuencia !== frecuencia;
        grupo.querySelector("input, select").disabled = grupo.hidden;
    }
    const campo = formulario.elements.dia_mes;
    campo.setCustomValidity("");
    if (campo.disabled || !validarNumero(campo) || !campo.value) return;
    const ahora = new Date();
    const dia = Number(campo.value);
    const mes = ahora.getUTCMonth() + Number(dia <= ahora.getUTCDate());
    const estimada = new Date(Date.UTC(ahora.getUTCFullYear(), mes, dia));
    const mensaje = estimada.getUTCDate() === dia ? "" : "La próxima fecha estimada no existe. Elige otro día del mes.";
    campo.setCustomValidity(mensaje);
    mostrarErrorCampo(campo, mensaje);
}

for (const evento of ["input", "change", "invalid"]) document.addEventListener(evento, validarCampo, true);

document.addEventListener("submit", evento => {
    const formulario = evento.target;
    if (formulario.matches("[data-rango-fechas]")) validarRango(formulario, true);
    else if (formulario.matches("[data-reporte-programado]")) validarReporte(formulario);
    else return;
    if (!formulario.reportValidity()) evento.preventDefault();
}, true);

document.querySelectorAll("[data-rango-fechas]").forEach(formulario => validarRango(formulario));
document.querySelectorAll("[data-reporte-programado]").forEach(validarReporte);
document.querySelectorAll("[data-linea-factura]").forEach(validarLineaFactura);
const vencimientos = document.querySelectorAll("[data-vencimiento-vigente], [data-aviso-vencido]");
if (vencimientos.length) {
    const actualizar = () => {
        if (document.hidden) return;
        for (const campo of vencimientos) {
            if (campo.matches("[data-vencimiento-vigente]")) validarVencimiento(campo);
            else validarFechaOpcional(campo);
        }
    };
    document.addEventListener("visibilitychange", actualizar);
    window.addEventListener("pageshow", actualizar);
    window.addEventListener("focus", actualizar);
    vencimientos.forEach(campo => campo.addEventListener("focus", actualizar));
    window.setInterval(actualizar, 30_000);
    actualizar();
}
