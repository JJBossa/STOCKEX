import assert from "node:assert/strict";
import {existsSync} from "node:fs";
import {mkdir} from "node:fs/promises";
import {createRequire} from "node:module";
import {basename, join} from "node:path";

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const origin = process.env.STOCKEX_BROWSER_URL || "http://127.0.0.1:8023";
const destino = process.env.STOCKEX_CAPTURAS;
const password = "Prueba-local-STK04B!";
const cuentaPersonalizada = process.env.STOCKEX_CUENTA_PERSONALIZADA || "pos-vendedor-a";
const cuentaEstandar = process.env.STOCKEX_CUENTA_ESTANDAR || "pos-vendedor-b";
const errores = [];

async function contexto(browser, options = {}) {
    const context = await browser.newContext({viewport: {width: 1366, height: 900}, ...options});
    if (process.env.POS_CDN_LOCAL) {
        await context.route("https://cdn.jsdelivr.net/**", route => {
            const name = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, name);
            if (!existsSync(path)) return route.abort();
            const contentType = name.endsWith(".css") ? "text/css" : name.endsWith(".js") ? "text/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    context.on("page", page => page.on("pageerror", error => errores.push(String(error))));
    return context;
}

async function llenarLogin(page, cuenta) {
    await page.goto(origin + "/login/");
    assert.equal(await page.locator("#stockex-bienvenida").count(), 0);
    await page.locator("#id_username").fill(cuenta);
    await page.locator("#id_password").fill(password);
}

async function entrar(page, cuenta, ruta) {
    await llenarLogin(page, cuenta);
    await Promise.all([
        page.waitForURL(origin + ruta),
        page.getByRole("button", {name: "Iniciar sesión", exact: true}).click(),
    ]);
}

async function captura(page, nombre) {
    if (destino) {
        await page.evaluate(() => document.fonts.ready);
        await page.screenshot({path: join(destino, nombre + ".png")});
    }
}

function controlarRecurso(page, patron) {
    let liberar, iniciada;
    const espera = new Promise(resolve => { liberar = resolve; });
    const interceptada = new Promise(resolve => { iniciada = resolve; });
    const manejar = async route => {
        iniciada();
        await espera;
        await route.continue();
    };
    return page.context().route(patron, manejar).then(() => ({interceptada, liberar, manejar}));
}

async function probarLoader(browser, movimiento, tema) {
    const context = await contexto(browser, {reducedMotion: movimiento});
    await context.addInitScript(oscuro => {
        if (location.protocol === "http:") localStorage.setItem("darkMode", String(oscuro));
    }, tema === "oscuro");
    const page = await context.newPage();
    await llenarLogin(page, cuentaPersonalizada);
    const patron = "**/static/js/punto-venta.js";
    const control = await controlarRecurso(page, patron);
    try {
        const submit = page.getByRole("button", {name: "Iniciar sesión", exact: true}).click();
        await control.interceptada;
        const loader = page.locator("#stockex-bienvenida");
        await loader.waitFor();
        assert.equal(await loader.getAttribute("role"), "status");
        assert.match(await loader.textContent(), /Preparando tu espacio de trabajo\.\.\./);
        const estilo = await loader.evaluate(elemento => {
            const marca = elemento.querySelector(".stockex-bienvenida-marca");
            const spinner = getComputedStyle(elemento.querySelector(".stockex-bienvenida-spinner"));
            return {
                fondo: getComputedStyle(elemento).backgroundColor,
                marca: getComputedStyle(marca).color,
                ex: getComputedStyle(marca.querySelector("span")).color,
                tamano: getComputedStyle(marca).fontSize,
                peso: getComputedStyle(marca).fontWeight,
                espaciado: getComputedStyle(marca).letterSpacing,
                diametro: spinner.width,
                borde: spinner.borderRight,
                acento: spinner.borderTopColor,
                secundario: getComputedStyle(elemento.querySelector(".stockex-bienvenida-estado")).color,
                animacion: spinner.animationName,
                duracion: spinner.animationDuration,
            };
        });
        const {duracion, ...visuales} = estilo;
        if (movimiento !== "reduce") assert.equal(Number.parseFloat(duracion), 0.85);
        assert.deepEqual(visuales, {
            fondo: "rgb(16, 28, 36)", marca: "rgb(241, 245, 247)", ex: "rgb(88, 180, 202)",
            tamano: "28px", peso: "700", espaciado: "4px", diametro: "36px",
            borde: "3px solid rgb(52, 75, 87)", acento: "rgb(88, 180, 202)",
            secundario: "rgb(181, 198, 207)",
            animacion: movimiento === "reduce" ? "none" : "bienvenida-giro",
        });
        await captura(page, "loader-" + tema);
        control.liberar();
        await submit;
        await page.waitForLoadState("domcontentloaded");
        assert.equal(await loader.isVisible(), false);
        await page.context().unroute(patron, control.manejar);
        await page.reload();
        assert.equal(await loader.count(), 0);
    } finally {
        control.liberar();
        await context.close();
    }
}

const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
try {
    if (destino) await mkdir(destino, {recursive: true});
    await probarLoader(browser, "no-preference", "claro");
    await probarLoader(browser, "reduce", "oscuro");

    const sinJS = await contexto(browser, {javaScriptEnabled: false});
    const pageSinJS = await sinJS.newPage();
    await pageSinJS.goto(origin + "/login/");
    await entrar(pageSinJS, cuentaPersonalizada, "/pos/");
    assert.equal(await pageSinJS.locator("#stockex-bienvenida").isVisible(), false);
    assert.equal(await pageSinJS.getByRole("heading", {name: "Punto de venta", exact: true}).isVisible(), true);
    await pageSinJS.goto(origin + "/productos/");
    await pageSinJS.getByRole("link", {name: "Ver el catálogo sin JavaScript"}).click();
    await pageSinJS.getByRole("table").waitFor();
    await sinJS.close();

    const context = await contexto(browser);
    const page = await context.newPage();
    await entrar(page, cuentaEstandar, "/");
    await page.getByRole("heading", {name: "Mis ventas de hoy"}).waitFor();
    assert.equal(await page.locator("#stockex-bienvenida").count(), 0);
    assert.equal(await page.locator('link[href*="bienvenida.css"]').count(), 0);

    const solicitudes = [];
    page.on("request", request => {
        if (new URL(request.url()).pathname.startsWith("/api/")) solicitudes.push(request.url());
    });
    await page.goto(origin + "/#productos");
    assert.equal(await page.locator('#stockex-sidebar a[aria-current="location"]').textContent().then(x => x.trim()), "Productos");
    await page.goto(origin + "/productos/");
    const consulta = page.getByRole("searchbox", {name: "Buscar productos"});
    await page.locator("#productos-filas tr").first().waitFor();
    solicitudes.length = 0;
    await consulta.pressSequentially("JUGO MANZANA");
    await page.getByRole("link", {name: "Jugo de manzana", exact: true}).waitFor();
    await consulta.fill("producto que no existe");
    await page.getByText("No encontramos productos con “producto que no existe”").waitFor();
    await consulta.fill("000019");
    await page.getByRole("link", {name: "Agua con gas", exact: true}).waitFor();
    await page.locator("#productos-categoria").selectOption("Bebidas frías");
    assert.deepEqual(solicitudes, []);
    await Promise.all([
        page.waitForURL(url => /^\/productos\/\d+\/$/.test(url.pathname)
            && url.searchParams.get("q") === "000019" && url.searchParams.get("categoria") === "Bebidas frías"),
        consulta.press("Enter"),
    ]);
    await page.getByRole("heading", {name: "Agua con gas"}).waitFor();
    assert.equal(await page.getByText("Precio de Compra").count(), 0);

    for (const tema of ["claro", "oscuro"]) {
        if (tema === "oscuro") await page.locator("#dark-mode-toggle").click();
        for (const [nombre, ruta] of Object.entries({
            "inicio-vendedor": "/", "venta-rapida": "/pos/", historial: "/ventas/", productos: "/productos/",
        })) {
            await page.goto(origin + ruta);
            if (nombre === "productos") await page.locator("#productos-filas tr").first().waitFor();
            if (nombre === "venta-rapida") {
                await page.waitForFunction(() => document.activeElement.id === "pos-monto");
                const monto = page.locator("#pos-monto");
                await monto.fill("2900");
                await monto.press("Enter");
                assert.equal(await page.locator("#pos-ultima").isVisible(), false);
                assert.equal(await monto.inputValue(), "2900");
                await page.locator("#pos-recibido").fill("5000");
                assert.equal(await page.locator("#pos-vuelto").textContent(), "$2.100");
            }
            await captura(page, nombre + "-" + tema);
            if (nombre === "inicio-vendedor") await captura(page, "usuario-sin-loader-" + tema);
            for (const width of [390, 768, 950, 1366, 1920]) {
                await page.setViewportSize({width, height: 900});
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, nombre);
            }
            await page.setViewportSize({width: 1366, height: 900});
        }
        await page.goto(origin + "/pos/");
        await page.getByText("Caja abierta", {exact: true}).waitFor();
        await captura(page, "caja-abierta-" + tema);
        await page.locator('label[for="pos-modo-detallada"]').click();
        await page.locator("#catalogo-consulta").fill("000020");
        await page.getByRole("option").filter({hasText: "Jugo de manzana"}).waitFor();
        await page.locator("#catalogo-consulta").press("Enter");
        await page.locator("#pos-lineas").getByText("Jugo de manzana").waitFor();
        await captura(page, "venta-detallada-" + tema);
    }

    await page.goto(origin + "/pos/");
    await page.context().route("**/pos/estado-caja/", route => route.abort());
    await page.locator("#pos-actualizar-caja").click();
    await page.getByText("Estado de caja no disponible").waitFor();
    assert.equal(await page.locator("#pos-registrar").isDisabled(), true);
    await page.context().unroute("**/pos/estado-caja/");
    await page.locator("#pos-actualizar-caja").click();
    await page.getByText("Caja abierta", {exact: true}).waitFor();

    await context.clearCookies();
    await entrar(page, "pos-administrador", "/");
    await page.goto(origin + "/usuarios/");
    await page.getByRole("row").filter({hasText: cuentaPersonalizada})
        .locator('a[href*="/editar/"]').click();
    await page.getByRole("heading", {name: "Personalización"}).waitFor();
    for (const tema of ["oscuro", "claro"]) {
        if (tema === "claro") await page.locator("#dark-mode-toggle").click();
        await page.getByRole("heading", {name: "Personalización"}).scrollIntoViewIfNeeded();
        await captura(page, "preferencias-" + tema);
    }
    await page.locator("#id_mensaje_bienvenida").fill("<em>Saludo de prueba</em>");
    await page.getByRole("button", {name: "Vista previa", exact: true}).click();
    const dialogo = page.getByRole("dialog", {name: "Vista previa de bienvenida"});
    assert.equal(await dialogo.locator("[data-mensaje-bienvenida]").textContent(), "<em>Saludo de prueba</em>");
    assert.equal(await dialogo.locator("[data-mensaje-bienvenida] em").count(), 0);
    await page.keyboard.press("Escape");
    await dialogo.waitFor({state: "hidden"});

    assert.deepEqual(errores, []);
    console.log("OK bienvenida aislada, movimiento reducido, carga real, alternativa sin JavaScript, vendedor, catálogo, caja y personalización.");
} finally {
    await browser.close();
}
