import assert from "node:assert/strict";
import {existsSync} from "node:fs";
import {createRequire} from "node:module";
import {basename, join} from "node:path";

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const origin = process.env.STOCKEX_BROWSER_URL || "http://127.0.0.1:8018";
const password = "Prueba-local-STK04B!";
const viewport = {width: 1366, height: 900};

async function contexto(browser, options = {}) {
    const context = await browser.newContext({viewport, reducedMotion: "reduce", ...options});
    if (process.env.POS_CDN_LOCAL) {
        await context.route("https://cdn.jsdelivr.net/**", route => {
            const file = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, file);
            if (!existsSync(path)) return route.abort();
            const contentType = file.endsWith(".css") ? "text/css"
                : file.endsWith(".js") ? "text/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    return context;
}

async function entrar(page, username) {
    await page.goto(origin + "/login/");
    await page.locator("#id_username").fill(username);
    await page.locator("#id_password").fill(password);
    await Promise.all([
        page.waitForURL(origin + "/"),
        page.getByRole("button", {name: "Iniciar sesión", exact: true}).click(),
    ]);
}

const nav = page => page.getByRole("navigation", {name: "Navegación principal"});
const toggle = page => page.locator("#stockex-nav-toggle");
const tema = page => page.locator("#dark-mode-toggle");
const main = page => page.locator("#main-content");
const link = (page, name) => nav(page).getByRole("link", {name, exact: true});

const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
const errores = [];
try {
    const admin = await contexto(browser);
    const page = await admin.newPage();
    page.on("pageerror", error => errores.push(String(error)));
    await page.goto(origin + "/login/");
    assert.equal(await page.locator("#id_username").getAttribute("autocomplete"), "username");
    assert.equal(await page.locator("#id_password").getAttribute("autocomplete"), "current-password");
    await page.locator("#id_username").fill("pos-administrador");
    await page.locator("#id_password").fill("contraseña incorrecta");
    await page.getByRole("button", {name: "Iniciar sesión", exact: true}).click();
    await page.getByRole("alert").getByText("El usuario o la contraseña son incorrectos.").waitFor();
    assert.equal(await page.locator("#id_username").inputValue(), "pos-administrador");
    await entrar(page, "pos-administrador");
    const links = await nav(page).getByRole("link").allTextContents();
    assert.deepEqual(links.map(texto => texto.trim()), [
        "Inicio", "Estadísticas", "Mesa de ayuda", "Punto de venta", "Historial de ventas", "Caja", "Fiados y abonos",
        "Cotizaciones",
    ]);
    const gestion = page.locator("#stockex-nav-gestion");
    await gestion.click();
    assert.deepEqual((await gestion.locator("..").getByRole("link").allTextContents()).map(texto => texto.trim()),
        ["Productos", "Categorías", "Clientes", "Usuarios"]);
    await link(page, "Punto de venta").click();
    assert.equal(await link(page, "Punto de venta").getAttribute("aria-current"), "page");
    assert.equal(await page.locator("#stockex-section-title").textContent(), "Punto de venta");
    await toggle(page).click();
    await tema(page).click();
    assert.equal(await toggle(page).getAttribute("aria-expanded"), "false");
    const anchoPlegado = await nav(page).locator("..").evaluate(elemento => elemento.offsetWidth);
    assert.equal(anchoPlegado, 68);
    await page.reload();
    assert.equal(await tema(page).getAttribute("aria-pressed"), "true");
    assert.equal(await toggle(page).getAttribute("aria-expanded"), "false");

    const saved = await admin.storageState();
    await admin.close();
    const restored = await contexto(browser, {storageState: saved});
    const restoredPage = await restored.newPage();
    restoredPage.on("pageerror", error => errores.push(String(error)));
    await entrar(restoredPage, "pos-administrador");
    await restoredPage.goto(origin + "/pos/");
    assert.equal(await toggle(restoredPage).getAttribute("aria-expanded"), "false");
    assert.equal(await restoredPage.locator("html").getAttribute("data-bs-theme"), "dark");

    for (const oscuro of [true, false]) {
        if (!oscuro) await tema(restoredPage).click();
        for (const width of [390, 768, 950, 1366, 1920]) {
            await restoredPage.setViewportSize({width, height: 900});
            for (const path of ["/", "/pos/", "/caja/", "/fiados/", "/ventas/", "/clientes/", "/#productos"]) {
                assert.equal((await restoredPage.goto(origin + path)).status(), 200);
                assert.deepEqual(await restoredPage.evaluate(() => ({
                    overflow: document.documentElement.scrollWidth > innerWidth,
                    header: document.querySelector(".stockex-topbar").offsetHeight,
                    tema: document.documentElement.dataset.bsTheme,
                })), {overflow: false, header: 60, tema: oscuro ? "dark" : "light"}, `${path} · ${width}px`);
            }
        }
    }

    await restoredPage.setViewportSize({width: 390, height: 900});
    await restoredPage.goto(origin + "/");
    await restoredPage.keyboard.press("Tab");
    assert.equal(await restoredPage.locator(":focus").textContent(), "Saltar al contenido");
    await restoredPage.keyboard.press("Tab");
    assert.equal(await restoredPage.locator(":focus").getAttribute("id"), "stockex-nav-toggle");
    assert.equal(await toggle(restoredPage).evaluate(el => getComputedStyle(el).outlineStyle), "solid");
    await restoredPage.keyboard.press("Enter");
    const drawer = restoredPage.getByRole("dialog", {name: "STOCKEX"});
    await drawer.waitFor();
    await restoredPage.waitForFunction(() => document.querySelector("#stockex-sidebar").contains(document.activeElement));
    assert.equal(await toggle(restoredPage).getAttribute("aria-expanded"), "true");
    await restoredPage.keyboard.press("Tab");
    assert.equal(await drawer.evaluate(el => el.contains(document.activeElement)), true);
    await restoredPage.keyboard.press("Escape");
    await drawer.waitFor({state: "hidden"});
    await restoredPage.waitForFunction(() => document.activeElement.id === "stockex-nav-toggle");
    assert.equal(await toggle(restoredPage).getAttribute("aria-expanded"), "false");
    await toggle(restoredPage).click();
    await restoredPage.locator("#stockex-nav-gestion").click();
    await Promise.all([restoredPage.waitForURL(origin + "/productos/"), link(restoredPage, "Productos").click()]);
    assert.equal(await restoredPage.locator('#stockex-sidebar a[aria-current="page"]').textContent().then(x => x.trim()), "Productos");
    await restoredPage.goto(origin + "/#productos");
    assert.equal(await restoredPage.locator('#stockex-sidebar a[aria-current="location"]').textContent().then(x => x.trim()), "Productos");
    await restoredPage.setViewportSize({width: 1366, height: 900});
    assert.equal(await toggle(restoredPage).getAttribute("aria-expanded"), "false");

    const cuenta = restoredPage.getByRole("button", {name: "Cuenta de pos-administrador"});
    await cuenta.click();
    await restoredPage.locator("#stockex-cuenta-panel summary").click();
    await restoredPage.getByRole("button", {name: "Aumentar tamaño del texto"}).click();
    assert.equal(await restoredPage.locator("html").evaluate(el => getComputedStyle(el).fontSize), "17.6px");
    assert.equal(await restoredPage.locator("#btn-alto-contraste, #stockex-idioma").count(), 0);
    await restoredPage.getByRole("button", {name: "Disminuir tamaño del texto"}).click();
    await restoredPage.getByRole("button", {name: "Soporte", exact: true}).click();
    await restoredPage.getByRole("link", {name: /^Ayuda de STOCKEX/}).click();
    await restoredPage.getByRole("heading", {name: "Ayuda de STOCKEX", exact: true}).waitFor();

    if (process.env.STOCKEX_EXCEL_SINTETICO) {
        await restoredPage.goto(origin + "/productos/");
        await main(restoredPage).getByRole("link", {name: "Importar Excel", exact: true}).click();
        await restoredPage.locator("#archivo").setInputFiles(process.env.STOCKEX_EXCEL_SINTETICO);
        await restoredPage.getByRole("button", {name: "Ver vista previa", exact: true}).click();
        await restoredPage.getByRole("heading", {name: "Vista previa", exact: true}).waitFor();
        await restoredPage.locator("#archivo").setInputFiles(process.env.STOCKEX_EXCEL_SINTETICO);
        await restoredPage.getByRole("button", {name: "Confirmar importación", exact: true}).click();
        await restoredPage.getByRole("heading", {name: "Importación completada", exact: true}).waitFor();
    }
    await restored.close();

    const roles = await contexto(browser);
    const seller = await roles.newPage();
    await entrar(seller, "pos-vendedor-a");
    assert.deepEqual((await nav(seller).getByRole("link").allTextContents()).map(x => x.trim()),
        [
            "Inicio", "Punto de venta", "Mis ventas", "Caja", "Fiados", "Productos", "Cotizaciones",
            "Reportar un problema", "Mis reportes",
        ]);
    await roles.clearCookies();
    await entrar(seller, "pos-consulta");
    for (const name of ["Mis ventas", "Caja", "Fiados", "Usuarios"]) await link(seller, name).waitFor();
    assert.equal(await link(seller, "Caja").getAttribute("href"), "/caja/historial/");
    for (const name of ["Punto de venta", "Productos", "Clientes", "Reportes", "Categorías"]) {
        assert.equal(await link(seller, name).count(), 0);
    }
    assert.equal((await seller.goto(origin + "/pos/")).status(), 403);
    await roles.close();

    const noStorage = await contexto(browser);
    await noStorage.addInitScript(() => {
        Object.defineProperty(window, "localStorage", {get() { throw new DOMException("Bloqueado", "SecurityError"); }});
    });
    const limited = await noStorage.newPage();
    limited.on("pageerror", error => errores.push(String(error)));
    await entrar(limited, "pos-vendedor-a");
    await toggle(limited).click();
    await tema(limited).click();
    assert.equal(await toggle(limited).getAttribute("aria-expanded"), "false");
    assert.equal(await tema(limited).getAttribute("aria-pressed"), "true");
    await limited.reload();
    assert.equal(await tema(limited).getAttribute("aria-pressed"), "false");
    assert.equal(await toggle(limited).getAttribute("aria-expanded"), "true");
    assert.deepEqual(errores, []);
    console.log("OK login, operaciones visibles, permisos delegados, persistencia, teclado, Escape, foco, accesibilidad, reflujo y Excel");
} finally {
    await browser.close();
}
