import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
import {readFile} from "node:fs/promises";
import test from "node:test";
import vm from "node:vm";

const worker = await readFile(new URL("../../static/js/trabajador-sesion-web.js", import.meta.url), "utf8");
const servidor = "https://stockex.example.test";
const puente = servidor + "/sesion/navegar/";
const origen = servidor + "/productos/?q=prueba";
const destino = servidor + "/fiados/?q=prueba";
const documento = {id: "emisor", url: origen, type: "window", frameType: "top-level"};

function prepararEntorno() {
    const autorizaciones = new Map([[documento.id, "autorizacion-sintetica"]]);
    const eventos = new Map();
    const reloj = {ahora: 1000};
    const suspensiones = new Set();
    const contexto = vm.createContext({
        Date: {now: () => reloj.ahora}, URL, TextEncoder, TextDecoder, Response, Headers, URLSearchParams,
        crypto: webcrypto, indexedDB: {open: () => ({})},
        self: {location: new URL(servidor), addEventListener: (tipo, accion) => eventos.set(tipo, accion)},
        autorizaciones, suspendidos: suspensiones, fetch: () => Promise.reject(new TypeError("sin conexión")),
    });
    vm.runInContext(worker, contexto);
    vm.runInContext(`
        leer = async id => autorizaciones.get(id) || "";
        guardar = async (id, token) => autorizaciones.set(id, token);
        suspendida = async id => suspendidos.has(id);
    `, contexto);
    const preparar = (metodo = "GET", url = destino, source = documento) =>
        contexto.prepararTraspaso({data: {prepararNavegacion: {destino: url, metodo}}, source});
    const solicitar = (ticket, {referrer = origen, clientId = "", replacesClientId = "", url = puente,
        resultingClientId = "receptor", method = "POST"} = {}) => {
        const datos = new FormData();
        if (ticket) datos.set("_stockex_traspaso", ticket);
        datos.set("dato", "valor");
        return {
            request: {
                url, referrer, method, mode: "navigate", headers: new Headers(),
                clone: () => ({formData: async () => datos}),
            },
            clientId, replacesClientId, resultingClientId,
        };
    };
    const consumir = (ticket, opciones) => {
        const evento = solicitar(ticket, opciones);
        return contexto.recibirTraspaso(evento, new URL(evento.request.url));
    };
    const interceptar = evento => new Promise(resolve => eventos.get("fetch")({...evento, respondWith: resolve}));
    return {preparar, consumir, interceptar, solicitar, autorizaciones, reloj, suspensiones};
}

test("traspaso GET conserva el destino y se consume una sola vez", async () => {
    const e = prepararEntorno();
    const ticket = await e.preparar();
    const {respuesta} = await e.consumir(ticket);
    assert.equal(respuesta.status, 303);
    assert.equal(respuesta.headers.get("Location"), destino);
    assert.ok(e.autorizaciones.has("receptor"));
    const repetido = await e.consumir(ticket, {resultingClientId: "otro"});
    assert.equal(repetido.respuesta.status, 503);
    assert.equal(e.autorizaciones.has("otro"), false);
});

test("traspaso POST exige la ruta original y retira el comprobante", async () => {
    const e = prepararEntorno();
    const ticket = await e.preparar("POST");
    const recibido = await e.consumir(ticket, {url: destino, clientId: documento.id});
    assert.equal(recibido.datos.has("_stockex_traspaso"), false);
    assert.equal(recibido.datos.get("dato"), "valor");
    assert.ok(recibido.token);
});

for (const [nombre, metodo, opciones] of [
    ["ruta distinta", "POST", {url: servidor + "/productos/"}],
    ["método GET en lugar de POST", "GET", {url: destino}],
    ["método POST convertido en GET", "POST", {}],
    ["otro documento identificado", "GET", {clientId: "otro"}],
    ["documento distinto sin identificador", "GET", {referrer: servidor + "/login/"}],
    ["referente ausente", "GET", {referrer: ""}],
    ["identificadores contradictorios", "GET", {clientId: "otro", replacesClientId: documento.id}],
    ["identificador de destino ausente", "GET", {resultingClientId: ""}],
]) {
    test("rechaza " + nombre, async () => {
        const e = prepararEntorno();
        const ticket = await e.preparar(metodo);
        const resultado = await e.consumir(ticket, opciones);
        assert.equal(resultado.respuesta.status, 503);
        assert.equal(e.autorizaciones.size, 1);
    });
}

test("una pestaña sin autorización no obtiene comprobantes", async () => {
    const e = prepararEntorno();
    assert.equal(await e.preparar("GET", destino, {...documento, id: "otro"}), "");
});

test("la caducidad, suspensión y un trabajador reiniciado invalidan el comprobante", async () => {
    const anterior = prepararEntorno();
    const ticket = await anterior.preparar();
    const nuevo = prepararEntorno();
    assert.equal((await nuevo.consumir(ticket)).respuesta.status, 503);
    anterior.reloj.ahora += 15001;
    assert.equal((await anterior.consumir(ticket)).respuesta.status, 503);
    const vigente = await anterior.preparar();
    anterior.suspensiones.add(documento.id);
    assert.equal((await anterior.consumir(vigente)).respuesta.status, 503);
    assert.equal(anterior.autorizaciones.size, 1);
});

test("la pérdida de red devuelve un fallo de navegación temporal", async () => {
    const e = prepararEntorno();
    const evento = e.solicitar(null, {url: destino, method: "GET", clientId: documento.id});
    const respuesta = await e.interceptar(evento);
    assert.equal(respuesta.status, 503);
    assert.equal(respuesta.headers.get("X-Stockex-Session-State"), "temporal");
    assert.match(await respuesta.text(), /Revisa tu conexión/);
});
