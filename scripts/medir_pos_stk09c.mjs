/** Mide el POS local en Chromium con un catálogo sintético. */
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {join} from "node:path";
import {parseArgs} from "node:util";

const {values} = parseArgs({options: {
    url: {type: "string"},
    cdn: {type: "string"},
    productos: {type: "string", default: "5000"},
    muestras: {type: "string", default: "10"},
}});
const origen = new URL(values.url);
assert.equal(origen.hostname, "127.0.0.1");
assert.equal(origen.protocol, "http:");
assert.ok(values.cdn, "Indica un directorio con los recursos CDN exactos.");
const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

function percentiles(valores) {
    const orden = valores.toSorted((a, b) => a - b);
    const centro = Math.floor(orden.length / 2);
    const p50 = orden.length % 2 ? orden[centro] : (orden[centro - 1] + orden[centro]) / 2;
    return {p50: +p50.toFixed(2), p95: +orden[Math.ceil(orden.length * 0.95) - 1].toFixed(2)};
}

async function contexto(navegador, ancho) {
    const contexto = await navegador.newContext({viewport: {width: ancho, height: 900}, locale: "es-CL"});
    await contexto.route("https://cdn.jsdelivr.net/**", ruta => {
        const archivo = new URL(ruta.request().url()).pathname.split("/").at(-1);
        const contentType = archivo.endsWith(".css") ? "text/css"
            : archivo.endsWith(".js") ? "application/javascript" : "font/woff2";
        return ruta.fulfill({path: join(values.cdn, archivo), contentType, headers: {
            "Access-Control-Allow-Origin": "*", "Timing-Allow-Origin": "*",
        }});
    });
    await contexto.addInitScript(() => {
        const estado = {focus: null, listo: null, tareasLargas: 0};
        new PerformanceObserver(registros => {
            estado.tareasLargas += registros.getEntries().length;
        }).observe({type: "longtask", buffered: true});
        new MutationObserver(() => {
            if (estado.listo === null && document.querySelector("#pos-edicion:not([disabled])")) {
                estado.listo = performance.now();
            }
        }).observe(document, {subtree: true, childList: true, attributes: true, attributeFilter: ["disabled"]});
        document.addEventListener("focusin", evento => {
            if (evento.target.id === "pos-monto" && estado.focus === null) estado.focus = performance.now();
        });
        window.medicionPos = estado;
    });
    return contexto;
}

async function navegar(page) {
    const errores = [];
    const registrarError = error => errores.push(String(error));
    const registrarConsola = mensaje => {
        if (mensaje.type() === "error") errores.push(mensaje.text());
    };
    page.on("pageerror", registrarError);
    page.on("console", registrarConsola);
    const estadoInicial = await page.goto(new URL("/pos/", origen).href);
    const monto = page.locator("#pos-monto");
    await page.waitForFunction(() => !document.querySelector("#pos-monto").matches(":disabled"));
    assert.ok(await monto.isEnabled());
    const recursos = await page.evaluate(() => {
        const navegacion = performance.getEntriesByType("navigation")[0];
        const cargados = performance.getEntriesByType("resource");
        const bytes = extension => cargados.filter(recurso => new URL(recurso.name).pathname.endsWith(extension))
            .reduce((total, recurso) => total + recurso.encodedBodySize, 0);
        return {
            ttfb: navegacion.responseStart, dom: navegacion.domContentLoadedEventEnd,
            listo: window.medicionPos.listo, focus: window.medicionPos.focus,
            html: navegacion.encodedBodySize, css: bytes(".css"), js: bytes(".js"),
            bytesIniciales: navegacion.encodedBodySize
                + cargados.reduce((total, recurso) => total + recurso.encodedBodySize, 0),
            httpInicial: 1 + cargados.length,
        };
    });
    assert.ok(estadoInicial.ok() && Number.isFinite(recursos.listo) && Number.isFinite(recursos.focus));
    const navegarDetalle = await page.evaluate(() => performance.now());
    const catalogo = page.waitForResponse(respuesta => new URL(respuesta.url()).pathname === "/api/catalogo-productos/");
    await page.locator('label[for="pos-modo-detallada"]').click();
    const respuesta = await catalogo;
    await page.getByText(`Catálogo listo · ${values.productos} productos`).waitFor();
    const detalle = await page.evaluate(() => {
        const url = performance.getEntriesByType("resource").find(entry => entry.name.includes("/api/catalogo-productos/"));
        return {
            listo: performance.now(), catalogo: url.encodedBodySize,
            httpDetalle: 1 + performance.getEntriesByType("resource").length,
            tareasLargas: window.medicionPos.tareasLargas,
        };
    });
    assert.ok(respuesta.ok());

    let duranteBusqueda = 0;
    const contar = solicitud => {
        if (["fetch", "xhr"].includes(solicitud.resourceType())) duranteBusqueda++;
    };
    page.on("request", contar);
    const entrada = page.locator("[data-consulta]");
    for (const codigo of ["0000001", "0000002"]) {
        await entrada.pressSequentially(codigo);
        await entrada.press("Enter");
    }
    assert.equal(await page.locator("#pos-lineas .pos-linea").count(), 2);
    await entrada.pressSequentially("9999999");
    await page.getByText("Sin resultados", {exact: true}).waitFor();
    await entrada.press("Enter");
    assert.equal(await page.locator("#pos-lineas .pos-linea").count(), 2);
    assert.equal(duranteBusqueda, 0);
    page.off("request", contar);
    page.off("pageerror", registrarError);
    page.off("console", registrarConsola);
    assert.deepEqual(errores, []);
    return {
        ...recursos, catalogo: detalle.catalogo, catalogoListo: detalle.listo - navegarDetalle,
        httpDetalle: detalle.httpDetalle, tareasLargas: detalle.tareasLargas, duranteBusqueda,
    };
}

const navegador = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
try {
    const metricas = {};
    for (const perfil of [
        {nombre: "local", ancho: 1366, latencia: 0, mbit: 0, repeticiones: Number(values.muestras)},
        {nombre: "latencia_80ms", ancho: 1366, latencia: 80, mbit: 10, repeticiones: Number(values.muestras)},
        {nombre: "lenta_150ms", ancho: 390, latencia: 150, mbit: 1.6, repeticiones: Number(values.muestras)},
    ]) {
        assert.ok(Number.isSafeInteger(perfil.repeticiones) && perfil.repeticiones >= 1);
        const contextoPerfil = await contexto(navegador, perfil.ancho);
        try {
            const page = await contextoPerfil.newPage();
            await page.goto(new URL("/login/", origen).href);
            await page.locator("#id_username").fill("stk-ana");
            await page.locator("#id_password").fill("Prueba-local-STK09B2!");
            await Promise.all([
                page.waitForURL(new URL("/", origen).href),
                page.locator('form button[type="submit"]').click(),
            ]);
            const cdp = await contextoPerfil.newCDPSession(page);
            if (perfil.latencia) await cdp.send("Network.emulateNetworkConditions", {
                offline: false, latency: perfil.latencia,
                downloadThroughput: perfil.mbit * 1e6 / 8, uploadThroughput: perfil.mbit * 1e6 / 8,
            });
            const muestras = [];
            for (let i = 0; i < perfil.repeticiones; i++) muestras.push(await navegar(page));
            metricas[perfil.nombre] = Object.fromEntries(
                Object.keys(muestras[0]).map(nombre => [nombre, percentiles(muestras.map(muestra => muestra[nombre]))]),
            );
        } finally {
            await contextoPerfil.close();
        }
    }
    console.log(JSON.stringify({chromium: navegador.version(), metricas}, null, 2));
} finally {
    await navegador.close();
}
