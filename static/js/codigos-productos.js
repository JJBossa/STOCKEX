const NUMERICO = /^[0-9]+$/;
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

export async function resolverCodigo(ruta, {codigo, formato}, signal) {
    const url = new URL(ruta, location.href);
    url.searchParams.set("codigo", codigo);
    if (formato) url.searchParams.set("formato", formato);
    try {
        const respuesta = await fetch(url, {
            cache: "no-store", credentials: "same-origin", redirect: "error",
            signal: stockexSignal(8000, signal),
        });
        if (respuesta.status === 400) return {estado: "invalido"};
        if (respuesta.ok) return await respuesta.json();
    } catch {
        // El catálogo manual no confirma la asociación de un escaneo.
    }
    return {estado: "sin_verificar"};
}
