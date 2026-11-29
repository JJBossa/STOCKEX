import assert from "node:assert/strict";
import {existsSync, mkdirSync} from "node:fs";
import {createRequire} from "node:module";
import {basename, join} from "node:path";

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const origen = process.env.STOCKEX_BROWSER_URL || "http://127.0.0.1:8029";
const capturas = process.env.STOCKEX_CAPTURAS;
const password = "Prueba-local-STK09B2!";
const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"],
});

async function contexto(options = {}) {
    const contexto = await browser.newContext({
        viewport: {width: 1366, height: 900}, locale: "es-CL",
        reducedMotion: "reduce", ...options,
    });
    if (process.env.POS_CDN_LOCAL) {
        await contexto.route("https://cdn.jsdelivr.net/**", route => {
            const file = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, file);
            if (!existsSync(path)) return route.abort();
            const contentType = file.endsWith(".css") ? "text/css"
                : file.endsWith(".js") ? "application/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    return contexto;
}

async function entrar(page, nombre) {
    await page.goto(origen + "/login/");
    await page.locator("#id_username").fill(nombre);
    await page.locator("#id_password").fill(password);
    await Promise.all([
        page.waitForURL(origen + "/"),
        page.getByRole("button", {name: "Iniciar sesión", exact: true}).click(),
    ]);
    assert.equal(await page.locator("#main-content").count(), 1);
}

async function foto(page, nombre, fullPage = false) {
    if (!capturas) return;
    mkdirSync(capturas, {recursive: true});
    await page.locator("main").waitFor();
    await page.evaluate(() => document.fonts.ready);
    const viewport = page.viewportSize();
    const pantallaCompleta = fullPage && viewport.width >= 992;
    if (pantallaCompleta) {
        const height = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.setViewportSize({width: viewport.width, height});
    }
    await page.screenshot({path: join(capturas, nombre + ".png"), fullPage: fullPage && !pantallaCompleta});
    if (pantallaCompleta) await page.setViewportSize(viewport);
}

async function verificarAncho(page) {
    const desborde = await page.evaluate(() => {
        const ancho = document.documentElement.clientWidth;
        const recortes = [...document.querySelectorAll(".admin-indicador dd, .admin-cabecera .btn")]
            .filter(elemento => elemento.clientWidth && elemento.scrollWidth > elemento.clientWidth + 1)
            .map(elemento => elemento.textContent.trim());
        return {ancho, pagina: document.documentElement.scrollWidth, recortes};
    });
    assert.ok(desborde.pagina <= desborde.ancho + 1,
        `Desborde global (${desborde.pagina}/${desborde.ancho}) en ${page.url()}`);
    assert.deepEqual(desborde.recortes, []);
}

function rgb(color) {
    return color.match(/\d+/g).slice(0, 3).map(Number);
}

function contraste(a, b) {
    function luminancia(c) {
        const [r, g, bl] = rgb(c).map(v => {
            const n = v / 255;
            return n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
    }
    const mayor = Math.max(luminancia(a), luminancia(b));
    const menor = Math.min(luminancia(a), luminancia(b));
    return (mayor + 0.05) / (menor + 0.05);
}

async function verificarContraste(page) {
    const colores = await page.locator(".admin-indicador-principal").evaluate(tarjeta => ({
        fondo: getComputedStyle(tarjeta).backgroundColor,
        texto: getComputedStyle(tarjeta.querySelector("dt")).color,
    }));
    assert.ok(contraste(colores.fondo, colores.texto) >= 4.5);
}

const errores = [];
try {
    const admin = await contexto();
    const page = await admin.newPage();
    page.on("pageerror", error => errores.push(String(error)));
    const menu = page.getByRole("navigation", {name: "Navegación principal"});
    await entrar(page, "stk-admin");
    await page.getByRole("heading", {name: "Inicio administrativo"}).waitFor();
    assert.match(await page.locator(".admin-indicador-principal").innerText(), /\$14\.770/);
    await page.getByRole("heading", {name: "Cuentas por cobrar"}).waitFor();
    await page.getByRole("region", {name: "Cajas abiertas"}).getByText("Mi caja").waitFor();
    await foto(page, "01-inicio-escritorio", true);
    await menu.getByRole("link", {name: "Estadísticas"}).click();
    assert.equal(await menu.getByRole("link", {name: "Estadísticas"}).getAttribute("aria-current"), "page");
    await page.getByText("Luis Oyarzún (inactivo)", {exact: true}).last().waitFor();
    await page.getByText("Sin usuario asignado", {exact: true}).last().waitFor();
    await foto(page, "02-estadisticas-consolidadas", true);
    await page.getByText("Cantidad de ventas", {exact: true}).click();
    assert.ok(await page.locator(".admin-serie-cantidad svg").isVisible());
    await page.getByText("Ver datos de evolución").focus();
    await page.keyboard.press("Enter");
    assert.ok(await page.getByRole("region", {name: "Datos de evolución"}).isVisible());

    await page.getByLabel("Operador", {exact: true}).selectOption({label: "Ana Rojas"});
    await page.getByLabel("Período", {exact: true}).selectOption("hoy");
    await page.getByRole("button", {name: "Aplicar filtros"}).click();
    await page.locator(".admin-indicador-principal").getByText("$6.230", {exact: true}).waitFor();
    assert.match(page.url(), /vendedor=\d+/);
    await page.reload();
    assert.match(await page.locator(".admin-indicador-principal").innerText(), /\$6\.230/);
    await foto(page, "03-estadisticas-operador", true);
    const vuelta = page.url();
    await page.getByRole("link", {name: "Ver historial filtrado"}).click();
    assert.equal(await page.locator("[data-total-vigente]").innerText(), "$6.230");
    assert.equal(await page.getByRole("row").filter({hasText: "SINT-104"}).count(), 0);
    await page.getByRole("link", {name: "Ver venta SINT-103"}).click();
    await page.getByText("Duplicada", {exact: true}).waitFor();
    await page.goBack();
    await page.getByRole("link", {name: "Volver a Estadísticas"}).click();
    assert.equal(new URL(page.url()).searchParams.get("vendedor"), new URL(vuelta).searchParams.get("vendedor"));

    await page.goto(origen + "/");
    await page.getByRole("link", {name: "Supervisar cajas", exact: true}).click();
    await page.getByRole("heading", {name: "Supervisión de cajas"}).waitFor();
    await page.locator(".list-group-item").filter({hasText: "stk-ana"}).getByRole("link").click();
    await page.getByText("$11.480", {exact: true}).first().waitFor();
    assert.equal(await page.getByRole("button", {name: /Cerrar caja/}).count(), 0);
    await foto(page, "04-supervision-cajas", true);
    await page.getByRole("link", {name: "Historial de cierres", exact: true}).click();
    await page.getByText("Compartida histórica", {exact: true}).waitFor();

    await page.setViewportSize({width: 768, height: 900});
    await page.locator("#stockex-nav-toggle").press("Enter");
    await menu.getByRole("link", {name: "Estadísticas"}).waitFor();
    await foto(page, "05-navegacion-administrativa");
    await page.keyboard.press("Escape");
    await page.waitForFunction(() => document.activeElement.id === "stockex-nav-toggle");
    for (const [ruta, nombre] of [
        ["/productos/", "Productos"], ["/categorias/", "Categorías"], ["/clientes/", "Clientes"],
        ["/usuarios/", "Usuarios"], ["/fiados/", "Fiados y abonos"],
    ]) {
        await page.goto(origen + ruta);
        await page.getByRole("heading", {name: nombre, exact: true}).waitFor();
        await verificarAncho(page);
    }
    await page.goto(origen + "/clientes/");
    await page.getByRole("link", {name: "Posibles duplicados"}).click();
    await page.getByRole("heading", {name: /Posibles duplicados/}).waitFor();
    await page.goto(origen + "/usuarios/");
    await page.getByRole("link", {name: "Editar stk-ana"}).click();
    await page.getByLabel("Pantalla al iniciar sesión", {exact: true}).waitFor();

    for (const ancho of [390, 768, 1366, 1920]) {
        await page.setViewportSize({width: ancho, height: 950});
        for (const ruta of ["/", "/estadisticas/?periodo=semana_actual"]) {
            await page.goto(origen + ruta);
            await verificarAncho(page);
            await verificarContraste(page);
            assert.ok(await page.getByRole("heading", {level: 1}).isVisible());
            if (ancho === 390 && ruta === "/") await foto(page, "06-inicio-movil", true);
            if (ancho === 1920 && ruta !== "/") {
                await foto(page, "07-estadisticas-claro", true);
                await page.getByRole("button", {name: "Tema oscuro", exact: true}).press("Enter");
                await page.reload();
                assert.equal(await page.locator("html").getAttribute("data-bs-theme"), "dark");
                await verificarContraste(page);
                await foto(page, "08-estadisticas-oscuro", true);
            }
        }
    }

    for (const ancho of [390, 768, 1366, 1920]) {
        await page.setViewportSize({width: ancho, height: 950});
        for (const ruta of ["/", "/estadisticas/?periodo=mes"]) {
            await page.goto(origen + ruta);
            assert.equal(await page.locator("html").getAttribute("data-bs-theme"), "dark");
            await verificarAncho(page);
        }
    }
    await page.goto(origen + "/estadisticas/?periodo=personalizado&fecha_desde=2010-01-01&fecha_hasta=2010-01-02");
    await page.getByText("No hay ventas vigentes para estos filtros.").waitFor();
    assert.doesNotMatch(await page.locator("main").innerText(), /NaN|Infinity/);
    await page.goto(origen + "/estadisticas/?periodo=personalizado&fecha_desde=2026-07-01&fecha_hasta=2026-06-01");
    await page.getByRole("alert").getByText(/La fecha final/).waitFor();
    assert.equal(await page.locator(".admin-indicador").count(), 0);

    const zoom = await contexto({viewport: {width: 683, height: 450}, deviceScaleFactor: 2});
    const ampliada = await zoom.newPage();
    await entrar(ampliada, "stk-admin");
    await verificarAncho(ampliada);
    await ampliada.goto(origen + "/estadisticas/");
    await verificarAncho(ampliada);
    assert.ok(await ampliada.getByRole("button", {name: "Aplicar filtros"}).isVisible());
    await zoom.close();

    const vendedor = await contexto({viewport: {width: 390, height: 850}});
    const venta = await vendedor.newPage();
    venta.on("pageerror", error => errores.push(String(error)));
    await entrar(venta, "stk-ana");
    await venta.locator("#catalogo-consulta").waitFor();
    await verificarAncho(venta);
    assert.equal(await venta.locator('link[href*="administracion.css"]').count(), 0);
    assert.equal((await venta.goto(origen + "/estadisticas/")).status(), 403);
    await venta.goto(origen + "/pos/");
    await venta.getByRole("heading", {name: /Punto de venta/}).first().waitFor();
    await verificarAncho(venta);
    assert.equal(await venta.locator('link[href*="administracion.css"]').count(), 0);
    assert.deepEqual(errores, []);
    console.log("Chromium STK-09B2: navegación, cifras, filtros, temas, 4 anchos, reflujo al 200 % y regresión operativa.");
} finally {
    await browser.close();
}
