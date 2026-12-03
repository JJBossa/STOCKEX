import assert from "node:assert/strict";
import {existsSync, mkdirSync} from "node:fs";
import {createRequire} from "node:module";
import {basename, join} from "node:path";

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const actual = process.env.STOCKEX_BROWSER_URL || "http://127.0.0.1:8031";
const base = process.env.STOCKEX_BASE_BROWSER_URL;
const capturas = process.env.STOCKEX_CAPTURAS;
const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"],
});

async function abrirContexto() {
    const ctx = await browser.newContext({
        viewport: {width: 1366, height: 1000}, locale: "es-CL", acceptDownloads: true,
        reducedMotion: "reduce",
    });
    if (process.env.POS_CDN_LOCAL) {
        await ctx.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, archivo);
            if (!existsSync(path)) return route.abort();
            const contentType = archivo.endsWith(".css") ? "text/css"
                : archivo.endsWith(".js") ? "application/javascript"
                : archivo.endsWith("woff2") ? "font/woff2" : "font/woff";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    return ctx;
}

async function entrar(page, origen, perfil) {
    await page.goto(origen + "/login/");
    await page.locator("#id_username").fill("comercial-" + perfil);
    await page.locator("#id_password").fill("Prueba-local-STK10F!");
    await Promise.all([
        page.waitForURL(origen + "/"),
        page.getByRole("button", {name: "Iniciar sesión", exact: true}).click(),
    ]);
}

async function foto(page, nombre, fullPage = false) {
    if (!capturas) return;
    mkdirSync(capturas, {recursive: true});
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({path: join(capturas, nombre + ".png"), fullPage});
}

async function ancho(page) {
    const dimensiones = await page.evaluate(() => ({
        contenedor: document.documentElement.clientWidth,
        pagina: document.documentElement.scrollWidth,
    }));
    assert.ok(dimensiones.pagina <= dimensiones.contenedor + 1,
        `Desborde ${dimensiones.pagina}/${dimensiones.contenedor} en ${page.url()}`);
}

async function abrir(page, destino) {
    const respuesta = await page.goto(destino);
    assert.equal(respuesta.status(), 200, destino);
    await page.getByRole("heading", {level: 1, name: "Inteligencia comercial"}).waitFor();
}

async function axe(page, tema) {
    if (!process.env.AXE_MODULE) return;
    await page.addScriptTag({path: process.env.AXE_MODULE});
    const resultado = await page.evaluate(async () => window.axe.run("#main-content", {
        runOnly: {type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"]},
    }));
    console.log(JSON.stringify({tema, reglas: resultado.passes.length, hallazgos: resultado.violations.map(v => ({
        id: v.id, nodos: v.nodes.map(n => ({target: n.target, resumen: n.failureSummary})),
    }))}));
    assert.deepEqual(resultado.violations.map(v => v.id), []);
}

try {
    if (base) {
        const ctx = await abrirContexto();
        const page = await ctx.newPage();
        await entrar(page, base, "admin");
        await page.goto(base + "/estadisticas/?periodo=semana_actual");
        await page.getByRole("heading", {level: 1, name: "Estadísticas"}).waitFor();
        await foto(page, "antes-escritorio", true);
        await page.setViewportSize({width: 390, height: 844});
        await foto(page, "antes-movil");
        await ctx.close();
    }
    const admin = await abrirContexto();
    const page = await admin.newPage();
    const errores = [];
    page.on("pageerror", e => errores.push(e.message));
    await entrar(page, actual, "admin");
    const menu = page.getByRole("navigation", {name: "Navegación principal"});
    await menu.getByRole("link", {name: "Inteligencia comercial", exact: true}).click();
    assert.equal(await menu.getByRole("link", {name: "Inteligencia comercial", exact: true})
        .getAttribute("aria-current"), "page");
    await page.getByText("Utilidad bruta parcial estimada").waitFor();
    await foto(page, "despues-parcial", true);

    const filtros = page.getByRole("form", {name: "Filtros de inteligencia comercial"});
    await filtros.getByLabel("Período").selectOption("semana_actual");
    await filtros.getByLabel("Comparación").selectOption("1");
    await filtros.getByText("Operador, medio y otros filtros").click();
    await filtros.getByLabel("Categoría de productos").selectOption({label: "Bebidas"});
    await filtros.getByRole("button", {name: "Aplicar filtros"}).click();
    await page.getByRole("heading", {name: "Comparación con el período anterior", exact: true}).waitFor();
    const productos = page.locator("#productos summary");
    await productos.focus();
    assert.ok(await productos.evaluate(el => el.matches(":focus-visible")));
    await page.keyboard.press("Enter");
    await page.getByRole("heading", {name: "Productos más vendidos", exact: true}).waitFor();
    await page.getByRole("link", {name: "Ver 20 resultados por ranking"}).click();
    await page.getByRole("link", {name: "Ver 10 resultados por ranking"}).waitFor();
    assert.match(page.url(), /limite=20/);
    for (const formato of ["Excel", "PDF"]) {
        const [descarga] = await Promise.all([
            page.waitForEvent("download"),
            page.getByRole("link", {name: "Descargar " + formato}).click(),
        ]);
        assert.match(descarga.suggestedFilename(), /stockex-inteligencia-comercial\.(xlsx|pdf)$/);
        assert.equal(await descarga.failure(), null);
    }
    await page.getByRole("link", {name: "Ver historial filtrado"}).click();
    await page.getByRole("link", {name: "Volver a Inteligencia comercial"}).click();
    assert.match(page.url(), /categoria=\d+.*comparar=1/);
    await foto(page, "despues-comparacion", true);
    for (const anchoPantalla of [320, 390, 768, 1024, 1366]) {
        await page.setViewportSize({width: anchoPantalla, height: 900});
        if (anchoPantalla === 390) {
            await page.getByText("Operador, medio y otros filtros").click();
            await foto(page, "despues-movil");
        }
        await ancho(page);
    }
    const cerrados = page.locator(".comercial-seccion details:not([open]) > summary");
    while (await cerrados.count()) await cerrados.first().press("Enter");
    await axe(page, "claro");
    await page.getByRole("button", {name: "Tema oscuro", exact: true}).press("Enter");
    await page.reload();
    assert.equal(await page.locator("html").getAttribute("data-bs-theme"), "dark");
    for (const anchoPantalla of [320, 390, 768, 1024, 1366]) {
        await page.setViewportSize({width: anchoPantalla, height: 900});
        await ancho(page);
    }
    await axe(page, "oscuro");
    await foto(page, "despues-oscuro", true);
    await abrir(page, actual + "/estadisticas/?periodo=ayer&modalidad=detallada");
    await page.getByText("Utilidad bruta estimada", {exact: true}).waitFor();
    await foto(page, "despues-cobertura-completa", true);
    await abrir(page, actual + "/estadisticas/?periodo=personalizado&fecha_desde=2020-01-01&fecha_hasta=2020-01-02");
    await page.getByText("No hay ventas vigentes para estos filtros.").waitFor();
    assert.doesNotMatch(await page.locator("main").innerText(), /NaN|Infinity/);
    await foto(page, "despues-vacio", true);
    const invalida = await page.goto(actual + "/estadisticas/?categoria=99999999");
    assert.equal(invalida.status(), 400);
    await page.getByRole("link", {name: "Limpiar filtros"}).click();
    await page.getByRole("heading", {level: 1, name: "Inteligencia comercial"}).waitFor();
    const tab = await admin.newPage();
    await tab.goto("about:blank");
    await tab.bringToFront();
    await page.bringToFront();
    await page.getByRole("link", {name: "Actualizar", exact: true}).click();
    await page.getByRole("heading", {level: 1, name: "Inteligencia comercial"}).waitFor();
    await tab.close();
    assert.deepEqual(errores, []);
    await admin.close();

    const vendedor = await abrirContexto();
    const operativa = await vendedor.newPage();
    await operativa.setViewportSize({width: 390, height: 844});
    await entrar(operativa, actual, "vendedor");
    assert.equal(await operativa.getByRole("link", {name: "Inteligencia comercial", exact: true}).count(), 0);
    await ancho(operativa);
    await foto(operativa, "vendedor-inicio");
    const prohibida = await operativa.goto(actual + "/estadisticas/");
    assert.equal(prohibida.status(), 403);
    assert.doesNotMatch(await operativa.locator("body").innerText(), /Rentabilidad|Cobros comerciales/);
    await foto(operativa, "vendedor-sin-acceso");
    await vendedor.close();
    console.log("Chromium: perfiles, cinco anchos, temas, foco, cifras, descargas y filtros verificados.");
} finally {
    await browser.close();
}
