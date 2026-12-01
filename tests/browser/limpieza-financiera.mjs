import {peticionWeb} from "./transporte-web.mjs";
import assert from "node:assert/strict";
import {existsSync, mkdirSync} from "node:fs";
import {createRequire} from "node:module";
import {basename, join} from "node:path";

const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const origin = process.env.STOCKEX_BROWSER_URL || "http://127.0.0.1:8033";
const destino = process.env.STOCKEX_CAPTURAS;
const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
const errores = [];

async function contexto(width = 1366) {
    const context = await browser.newContext({viewport: {width, height: 950}, reducedMotion: "reduce", locale: "es-CL"});
    if (process.env.POS_CDN_LOCAL) {
        await context.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, archivo);
            if (!existsSync(path)) return route.abort();
            const contentType = archivo.endsWith(".css") ? "text/css" : archivo.endsWith(".js") ? "application/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    context.on("page", page => page.on("pageerror", error => errores.push(String(error))));
    return context;
}

async function entrar(page, usuario) {
    await page.goto(origin + "/login/");
    await page.locator("#id_username").fill(usuario);
    await page.locator("#id_password").fill("Prueba-local-STK09B3!");
    await Promise.all([
        page.waitForURL(origin + "/"),
        page.getByRole("button", {name: "Iniciar sesión", exact: true}).click(),
    ]);
}

async function ancho(page) {
    const dimensiones = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    assert.ok(dimensiones[0] <= dimensiones[1] + 1, `Desborde global en ${page.url()} (${dimensiones})`);
}

async function captura(page, nombre, fullPage = false) {
    if (!destino) return;
    mkdirSync(destino, {recursive: true});
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({path: join(destino, nombre + ".png"), fullPage});
}

async function introducirConfirmacion(page) {
    await page.getByLabel("Motivo de la eliminación").fill("Operaciones sintéticas de la demostración");
    await page.getByRole("checkbox", {name: /Confirmo que todos/}).check();
    await page.getByLabel("Escribe ELIMINAR").fill("ELIMINAR");
}

try {
    const admin = await contexto();
    const page = await admin.newPage();
    await entrar(page, "admin-limpieza");
    await page.locator("summary").filter({hasText: "Administración avanzada"}).click();
    const acceso = page.getByRole("link", {name: "Mantenimiento financiero"});
    await acceso.click();
    await page.getByRole("heading", {name: "Mantenimiento financiero"}).waitFor();
    assert.equal(await page.getByRole("checkbox", {name: /^Seleccionar caja \d+/}).count(), 2);
    await page.getByText("Abierta · requiere cierre").waitFor();

    const filtros = "/ventas/?periodo=hoy&estado=anulada";
    await page.goto(origin + filtros);
    const bloqueada = page.getByRole("row").filter({hasText: "PRUEBA-CAJA"});
    await bloqueada.getByText("Bloqueos de eliminación").click();
    await bloqueada.getByText(/está cerrada/).waitFor();
    await page.getByRole("link", {name: "Ver venta PRUEBA-001"}).click();
    await page.getByRole("button", {name: "Revisar eliminación"}).waitFor();
    await captura(page, "01-detalle-venta");
    await page.getByRole("button", {name: "Revisar eliminación"}).click();
    await page.getByRole("heading", {name: "Revisar eliminación definitiva"}).waitFor();
    assert.equal(await page.getByRole("row").filter({hasText: "PRUEBA-001"}).count(), 1);
    await page.getByRole("link", {name: "Volver a la selección"}).click();

    await page.getByRole("link", {name: "Actualizar"}).click();
    await page.waitForFunction(() =>
        document.querySelector("[data-historial-estado]")?.textContent === "Historial actualizado.");
    await page.getByRole("checkbox", {name: "Seleccionar las ventas elegibles de esta página"}).check();
    assert.match(await page.locator("[data-limpieza-estado]").innerText(), /3 seleccionadas.*\$5\.300/);
    assert.equal(await bloqueada.getByRole("checkbox").count(), 0);
    await captura(page, "02-seleccion-multiple");

    for (const width of [390, 1366]) {
        await page.setViewportSize({width, height: 950});
        await ancho(page);
        await page.getByRole("button", {name: "Revisar eliminación de seleccionadas"}).click();
        await page.getByRole("heading", {name: "Confirmar datos de prueba"}).waitFor();
        await ancho(page);
        const toggle = page.locator("#dark-mode-toggle");
        await toggle.click();
        assert.equal(await page.locator("html").getAttribute("data-bs-theme"), "dark");
        await ancho(page);
        await toggle.click();
        await page.getByRole("link", {name: "Volver a la selección"}).click();
        await page.getByRole("checkbox", {name: "Seleccionar las ventas elegibles de esta página"}).check();
    }

    await page.setViewportSize({width: 390, height: 950});
    await page.getByRole("button", {name: "Revisar eliminación de seleccionadas"}).click();
    await page.getByRole("heading", {name: "Confirmar datos de prueba"}).waitFor();
    await page.locator("#dark-mode-toggle").click();
    await introducirConfirmacion(page);
    await captura(page, "03-confirmacion-movil-oscura", true);
    const form = page.locator("form").filter({has: page.getByLabel("Escribe ELIMINAR")});
    const datos = await form.evaluate(el => Object.fromEntries(new FormData(el)));
    const accion = await form.evaluate(el => el.action);
    await page.getByRole("button", {name: "Eliminar definitivamente"}).click();
    await page.getByRole("heading", {name: "Comprobante de eliminación"}).waitFor();
    await ancho(page);
    const urlRecibo = new URL(page.url());
    const repetida = await peticionWeb(page, "post", accion, {form: datos, maxRedirects: 0});
    assert.equal(repetida.status(), 302);
    assert.equal(repetida.headers().location, urlRecibo.pathname + urlRecibo.search);
    await page.getByRole("link", {name: "Volver al historial"}).click();
    await page.getByRole("link", {name: "Ver venta PRUEBA-CAJA"}).waitFor();
    assert.equal(new URL(page.url()).searchParams.get("estado"), "anulada");
    assert.equal(await page.getByText("PRUEBA-001", {exact: true}).count(), 0);

    await page.setViewportSize({width: 1366, height: 950});
    await page.goto(origin + "/mantenimiento/");
    await ancho(page);
    await page.getByRole("checkbox", {name: "Seleccionar caja 1", exact: true}).check();
    await page.getByRole("button", {name: "Revisar eliminación de sesiones"}).click();
    await page.getByText(/abonos que vinculan las cajas/).waitFor();
    assert.equal(await page.getByRole("button", {name: "Eliminar definitivamente"}).count(), 0);
    await captura(page, "04-cajas-vinculadas");
    await page.getByRole("link", {name: "Revisar las cajas vinculadas"}).click();
    assert.equal(await page.getByRole("checkbox", {name: /^Seleccionar caja \d+/}).count(), 2);
    await page.getByRole("checkbox", {name: "Seleccionar cajas cerradas de esta página"}).check();
    await page.getByRole("button", {name: "Revisar eliminación de sesiones"}).click();
    await page.getByRole("heading", {name: "Confirmar datos de prueba"}).waitFor();
    await page.locator("#dark-mode-toggle").click();
    assert.equal(await page.locator("html").getAttribute("data-bs-theme"), "light");
    await ancho(page);
    await introducirConfirmacion(page);
    await page.getByRole("button", {name: "Eliminar definitivamente"}).click();
    await page.getByRole("heading", {name: "Comprobante de eliminación"}).waitFor();
    await page.getByText("Identificadores retirados").click();
    await captura(page, "05-comprobante-de-sesiones");
    await page.getByRole("link", {name: "Volver a Mantenimiento"}).click();
    assert.equal(await page.getByRole("link", {name: /^Comprobante /}).count(), 2);

    const vendedor = await contexto(390);
    const venta = await vendedor.newPage();
    await entrar(venta, "ana-limpieza");
    await venta.goto(origin + "/ventas/");
    await venta.getByRole("heading", {name: "Mis ventas"}).waitFor();
    await ancho(venta);
    assert.equal(await venta.locator("[data-limpieza-seleccion]").count(), 0);
    assert.equal((await venta.goto(origin + "/mantenimiento/")).status(), 403);
    assert.deepEqual(errores, []);
    console.log("Chromium · Django real · selección, confirmación, dependencias, recibo idempotente y permisos · 390 y 1366 px");
} finally {
    await browser.close();
}
