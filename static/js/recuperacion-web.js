// El navegador conserva sólo copias cifradas. La clave llega en páginas privadas de la cuenta.
const registros = new Map();
const copias = new Map();
const texto = new TextEncoder();
const prefijo = "stockex.recuperacion.v1.";
const claveCuenta = document.querySelector('meta[name="stockex-recuperacion"]')?.content;
const clave = claveCuenta && crypto.subtle.importKey(
    "raw", Uint8Array.from(claveCuenta.match(/../g), par => parseInt(par, 16)),
    "AES-GCM", false, ["encrypt", "decrypt"],
);
const binario = valor => Uint8Array.from(atob(valor), caracter => caracter.charCodeAt(0));

function base64(datos) {
    const bytes = new Uint8Array(datos);
    let cadena = "";
    for (let inicio = 0; inicio < bytes.length; inicio += 8192) {
        cadena += String.fromCharCode(...bytes.subarray(inicio, inicio + 8192));
    }
    return btoa(cadena);
}

async function cargar(nombre) {
    const guardado = localStorage.getItem(prefijo + nombre);
    if (guardado !== null) {
        copias.set(nombre, guardado);
        const [iv, dato] = guardado.split(".");
        const contenido = await crypto.subtle.decrypt(
            {name: "AES-GCM", iv: binario(iv), additionalData: texto.encode(nombre)},
            await clave, binario(dato),
        );
        registros.set(nombre, new TextDecoder().decode(contenido));
    } else {
        const anterior = sessionStorage.getItem(nombre);
        if (anterior !== null) {
            registros.set(nombre, anterior);
            await respaldar(nombre);
        }
    }
    sessionStorage.removeItem(nombre);
}

async function respaldar(nombre) {
    const valor = registros.get(nombre);
    if (valor === undefined || !clave) throw new Error("Recuperación no disponible");
    return navigator.locks.request(prefijo + nombre, async () => {
        const ubicacion = prefijo + nombre;
        const vigente = localStorage.getItem(ubicacion);
        if (vigente !== (copias.get(nombre) ?? null)) {
            throw new Error("Otra pestaña modificó el intento pendiente");
        }
        const iv = crypto.getRandomValues(new Uint8Array(12));
        const dato = await crypto.subtle.encrypt(
            {name: "AES-GCM", iv, additionalData: texto.encode(nombre)},
            await clave, texto.encode(valor),
        );
        const cifrado = base64(iv) + "." + base64(dato);
        localStorage.setItem(ubicacion, cifrado);
        copias.set(nombre, cifrado);
    });
}

function retirar(nombre) {
    return navigator.locks.request(prefijo + nombre, () => {
        const ubicacion = prefijo + nombre;
        if (localStorage.getItem(ubicacion) === copias.get(nombre)) {
            localStorage.removeItem(ubicacion);
        }
        sessionStorage.removeItem(nombre);
        copias.delete(nombre);
        registros.delete(nombre);
    });
}

export const recuperacion = {
    cargar,
    respaldar,
    getItem: nombre => registros.get(nombre) ?? null,
    setItem: (nombre, valor) => registros.set(nombre, valor),
    removeItem: nombre => retirar(nombre),
};
