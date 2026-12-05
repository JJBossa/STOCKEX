export const DIGITOS = /^\d+$/;
export const FORMATO_CLP = /^(?:\d+|\d{1,3}(?:\.\d{3})+)$/;
const GRUPO_CLP_EN_EDICION = /^\d{1,3}(?:\.\d{3})*\.\d{0,3}$/;

export function enteroPositivo(valor, maximo) {
    return Number.isSafeInteger(valor) && valor > 0 && valor <= maximo;
}

export function restringirEntradaNumerica(entrada, {conMiles = false, maximo, avisar, actualizar}) {
    const patron = conMiles ? FORMATO_CLP : DIGITOS;
    let anterior, componiendo;

    function permitido(texto, tipo = "", dato = "") {
        if (texto.length > entrada.maxLength) return false;
        const valor = Number(conMiles ? texto.replaceAll(".", "") : texto);
        if (valor !== 0 && !enteroPositivo(valor, maximo)) return false;
        if (texto === "" || patron.test(texto)) return true;
        if (!conMiles) return false;
        // Borrar o deshacer puede dejar temporalmente un grupo incompleto.
        if (tipo.startsWith("delete") || tipo.startsWith("history")) return /^[\d.]+$/.test(texto);
        if (tipo !== "insertText") return false;
        if (dato === ".") return GRUPO_CLP_EN_EDICION.test(texto);
        return DIGITOS.test(dato) && /^\d{0,3}(?:\.\d{0,3})+$/.test(texto);
    }

    function recordar() {
        if (componiendo) return;
        anterior = {
            valor: entrada.value,
            inicio: entrada.selectionStart,
            fin: entrada.selectionEnd,
            direccion: entrada.selectionDirection,
        };
    }

    const insertar = texto => entrada.value.slice(0, entrada.selectionStart)
        + texto + entrada.value.slice(entrada.selectionEnd);

    function rechazar(evento) {
        evento.preventDefault();
        avisar(true);
    }

    function comprobarCambio(tipo, dato) {
        const actual = entrada.value;
        // WebKit puede exponer un salto de línea interno al borrar después de deshacer un corte.
        const texto = tipo.startsWith("delete") ? actual.replaceAll("\n", "") : actual;
        if (!permitido(texto, tipo, dato)) {
            entrada.value = anterior.valor;
            entrada.setSelectionRange(anterior.inicio, anterior.fin, anterior.direccion);
            avisar(true);
            return;
        }
        if (texto !== actual) {
            const posicion = indice => actual.slice(0, indice).replaceAll("\n", "").length;
            const inicio = posicion(entrada.selectionStart);
            const fin = posicion(entrada.selectionEnd);
            const direccion = entrada.selectionDirection;
            entrada.value = texto;
            entrada.setSelectionRange(inicio, fin, direccion);
        }
        recordar();
        avisar(false);
        actualizar();
    }

    recordar();
    for (const tipo of ["focus", "select", "keydown"]) entrada.addEventListener(tipo, recordar);
    entrada.addEventListener("beforeinput", evento => {
        if (componiendo || evento.isComposing) return;
        recordar();
        const tipo = evento.inputType ?? "";
        const dato = evento.data ?? evento.dataTransfer?.getData("text/plain");
        if (evento.cancelable && tipo.startsWith("insert") && dato != null
            && !permitido(insertar(dato), tipo, dato)) rechazar(evento);
    });
    entrada.addEventListener("paste", evento => {
        recordar();
        const texto = evento.clipboardData?.getData("text/plain");
        if (texto != null && (!permitido(texto) || !permitido(insertar(texto)))) rechazar(evento);
    });
    entrada.addEventListener("input", evento => {
        if (!componiendo && !evento.isComposing) comprobarCambio(evento.inputType ?? "", evento.data ?? "");
    });
    entrada.addEventListener("compositionstart", () => {
        recordar();
        componiendo = true;
    });
    entrada.addEventListener("compositionend", () => {
        componiendo = false;
        comprobarCambio("", "");
    });
}
