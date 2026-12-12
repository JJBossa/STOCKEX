const NUMERICO = /^[0-9]+$/;
const RETAIL = new Set(["EAN13", "EAN8", "UPCA", "UPCE"]);
const normalizar = valor => valor.trim().toUpperCase();

export function digitoValido(codigo) {
    if (!NUMERICO.test(codigo) || ![8, 12, 13].includes(codigo.length)) return false;
    let suma = 0, peso = 1;
    for (let i = codigo.length - 1; i >= 0; i--) {
        suma += Number(codigo[i]) * peso;
        peso = 4 - peso;
    }
    return suma % 10 === 0;
}

function expandirUPCE(codigo) {
    if (!/^[01]\d{7}$/.test(codigo)) return null;
    const [sistema, a, b, c, d, e, f, control] = codigo;
    const base = "012".includes(f) ? `${a}${b}${f}0000${c}${d}${e}`
        : f === "3" ? `${a}${b}${c}00000${d}${e}`
            : f === "4" ? `${a}${b}${c}${d}00000${e}` : `${a}${b}${c}${d}${e}0000${f}`;
    const upca = sistema + base + control;
    return digitoValido(upca) ? upca : null;
}

function equivalente(codigo) {
    if (/^0\d{12}$/.test(codigo) && digitoValido(codigo)) return codigo;
    if (/^\d{12}$/.test(codigo) && digitoValido(codigo)) return "0" + codigo;
    const upca = expandirUPCE(codigo);
    return upca && "0" + upca;
}

export function prepararLectura(texto, formato = "") {
    const codigo = normalizar(texto);
    if (!codigo || codigo.length > 50 || /[\u0000-\u001f\u007f]/.test(codigo)) return null;
    if (formato === "UPCE" && !expandirUPCE(codigo)) return null;
    if (formato === "EAN13" || formato === "EAN8" || formato === "UPCA" || (!formato && /^\d{13}$/.test(codigo))) {
        const longitud = {EAN13: 13, EAN8: 8, UPCA: 12}[formato] ?? 13;
        if (codigo.length !== longitud || !digitoValido(codigo)) return null;
    }
    return {codigo, formato};
}

export function indexarCodigos(productos) {
    const literal = new Map(), comercial = new Map();
    function agregar(indice, clave, producto) {
        if (!clave) return;
        if (!indice.has(clave)) indice.set(clave, new Set());
        indice.get(clave).add(producto);
    }
    for (const producto of productos) {
        const clave = normalizar(producto.sku ?? "");
        agregar(literal, clave, producto);
        agregar(comercial, equivalente(clave), producto);
    }
    return ({codigo, formato}) => {
        const coincidencias = new Set(literal.get(codigo));
        if ((!formato || RETAIL.has(formato)) && formato !== "EAN8") {
            for (const producto of comercial.get(equivalente(codigo)) ?? []) coincidencias.add(producto);
        }
        if (!coincidencias.size) return {estado: "ausente"};
        if (coincidencias.size > 1) return {estado: "ambiguo"};
        return {estado: "encontrado", producto: coincidencias.values().next().value};
    };
}

export function resolverEnCatalogo(buscar, actualizar) {
    let ultimaConsulta = -Infinity;
    return async lectura => {
        const local = buscar(lectura);
        if (local.estado !== "ausente" || performance.now() - ultimaConsulta < 3000) return local;
        ultimaConsulta = performance.now();
        await actualizar();
        return buscar(lectura);
    };
}
