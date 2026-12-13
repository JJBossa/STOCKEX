import {peticionWeb, respuestaWeb} from "./transporte-web.mjs";
import assert from "node:assert/strict";
import {randomBytes, randomUUID} from "node:crypto";
import {spawn, spawnSync} from "node:child_process";
import {mkdir, mkdtemp, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const repo = fileURLToPath(new URL("../../", import.meta.url));
const tmp = await mkdtemp(join(tmpdir(), "stk10d-"));
const env = {
    ...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    SECRET_KEY: randomBytes(40).toString("hex"), DATABASE_URL: "sqlite:///" + join(tmp, "prueba.sqlite3"),
    CIERRE_CORREO_HABILITADO: "false", LIMPIEZA_DATOS_PRUEBA_HABILITADA: "false",
};
const python = process.env.PYTHON || "python";
const capturas = process.env.STOCKEX_CAPTURAS;
const token = 'meta[name="csrf-token"]';
const vendedor = "pos-vendedor-a", otro = "pos-vendedor-b", admin = "pos-administrador";
const contraseña = "Prueba-local-STK04B!";
let browser, server, origen;
const errores = [];

function django(...args) {
    const resultado = spawnSync(python, ["manage.py", ...args], {cwd: repo, env, encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.stderr);
    return resultado.stdout.trim().split("\n").at(-1);
}

async function iniciar() {
    django("migrate", "--noinput", "--verbosity", "0");
    django("shell", "-c", "from tests.browser.punto_venta_django import preparar_datos; preparar_datos(con_caja=False)");
    const puerto = createServer();
    await new Promise(resolve => puerto.listen(0, "127.0.0.1", resolve));
    const host = `127.0.0.1:${puerto.address().port}`;
    await new Promise(resolve => puerto.close(resolve));
    origen = "http://" + host;
    server = spawn(python, ["manage.py", "runserver", "--noreload", host], {cwd: repo, env, stdio: "ignore"});
    for (let intento = 0; intento < 300 && server.exitCode === null; intento++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Django no inició");
}

async function iniciarSesion(pagina, nombre) {
    await pagina.goto(origen + "/login/");
    await pagina.locator("#id_username").fill(nombre);
    await pagina.locator("#id_password").fill(contraseña);
    await Promise.all([
        pagina.waitForURL(origen + "/"),
        pagina.getByRole("button", {name: "Iniciar sesión", exact: true}).click(),
    ]);
}

async function salir(pagina) {
    await pagina.getByRole("button", {name: /^Cuenta de /}).click();
    await Promise.all([
        pagina.waitForURL("**/login/"),
        pagina.getByRole("button", {name: "Cerrar sesión", exact: true}).click(),
    ]);
}

async function contexto(opciones = {}) {
    const ctx = await browser.newContext({locale: "es-CL", reducedMotion: "reduce", ...opciones});
    if (process.env.POS_CDN_LOCAL) {
        await ctx.route("https://cdn.jsdelivr.net/**", ruta => {
            const nombre = basename(new URL(ruta.request().url()).pathname);
            const tipo = nombre.endsWith(".css") ? "text/css" : nombre.endsWith(".js") ? "text/javascript" : "font/woff2";
            return ruta.fulfill({
                path: join(process.env.POS_CDN_LOCAL, nombre), contentType: tipo,
                headers: {"Access-Control-Allow-Origin": "*"},
            });
        });
    }
    ctx.on("page", p => p.on("pageerror", error => errores.push(String(error))));
    return ctx;
}

async function foto(pagina, nombre) {
    if (!capturas) return;
    await mkdir(capturas, {recursive: true});
    await pagina.evaluate(() => document.fonts.ready);
    await pagina.screenshot({path: join(capturas, nombre + ".png")});
}

async function anchoSinDesborde(pagina, etiqueta) {
    const medidas = await pagina.evaluate(() => {
        const raiz = document.documentElement;
        return {visible: raiz.clientWidth, total: raiz.scrollWidth};
    });
    assert.ok(medidas.total <= medidas.visible + 1, `${etiqueta}: ${JSON.stringify(medidas)}`);
}

async function pdf(pagina, ruta) {
    const respuesta = await peticionWeb(pagina, "get", origen + ruta);
    assert.equal(respuesta.status(), 200, ruta);
    assert.match(respuesta.headers()["content-type"], /application\/pdf/);
    assert.equal((await respuesta.body()).subarray(0, 5).toString(), "%PDF-");
}

async function operacion(pagina, cuenta, ruta, datos, clave = randomUUID()) {
    return peticionWeb(pagina, "post", origen + ruta, {
        data: datos,
        headers: {"X-CSRFToken": await pagina.locator(token).getAttribute("content"),
            "X-Stockex-Account": String(cuenta), "Idempotency-Key": clave},
    });
}

try {
    await iniciar();
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    const web = await contexto({viewport: {width: 1366, height: 850}});
    const pagina = await web.newPage();
    await iniciarSesion(pagina, vendedor);
    const cuenta = Number(django("shell", "-c", `from django.contrib.auth.models import User; print(User.objects.get(username="${vendedor}").pk)`));
    await pagina.getByRole("main").getByRole("link", {name: "Cotizaciones"}).click();
    await pagina.getByRole("link", {name: "Nueva cotización"}).click();
    const cliente = pagina.getByLabel("Nombre del cliente");
    await cliente.fill("sintético para fiado");
    await pagina.getByRole("button", {name: "Buscar cliente existente"}).click();
    await pagina.getByRole("button", {name: "Cliente sintético para fiado"}).click();
    assert.equal(await cliente.inputValue(), "Cliente sintético para fiado");
    await pagina.getByRole("button", {name: "Guardar cotización"}).click();
    await pagina.getByRole("alert").filter({hasText: "Agrega al menos un producto."}).waitFor();
    const consulta = pagina.getByRole("combobox", {name: "Búsqueda rápida de productos"});
    let solicitudesBusqueda = 0;
    const contarBusqueda = request => {
        if (request.url().startsWith(origen)) solicitudesBusqueda++;
    };
    await pagina.getByText(/Catálogo listo · /).waitFor();
    pagina.on("request", contarBusqueda);
    await consulta.pressSequentially("000020");
    await pagina.getByRole("option", {name: /Jugo de manzana/}).waitFor();
    await consulta.press("ArrowDown");
    await consulta.press("Enter");
    await pagina.getByLabel("Cantidad de Jugo de manzana").fill("2");
    pagina.off("request", contarBusqueda);
    assert.equal(solicitudesBusqueda, 0, "solicitudes por búsqueda de productos y cantidad");
    await pagina.locator("summary").filter({hasText: /Contacto.*notas/}).click();
    await pagina.getByRole("textbox", {name: "Notas", exact: true}).fill("Nota sintética & <b>literal</b>");
    assert.match(await pagina.locator("#cotizacion-total").innerText(), /3\.400/);
    await foto(pagina, "cotizacion-escritorio");

    // Cambia el precio después de la vista previa y descarta una respuesta ya confirmada.
    django("shell", "-c", "from inventario.models import Producto; Producto.objects.filter(sku='000020').update(precio=1800)");
    let clave;
    const esAltaCotizacion = url => new URL(url).pathname === "/cotizaciones/crear/";
    await pagina.context().route(esAltaCotizacion, async ruta => {
        clave = ruta.request().headers()["idempotency-key"];
        const respuesta = await ruta.fetch();
        assert.equal(respuesta.status(), 201);
        await ruta.abort();
    }, {times: 1});
    await pagina.getByRole("button", {name: "Guardar cotización"}).click();
    await pagina.getByRole("alert").filter({hasText: "No se recibió confirmación"}).waitFor();
    await pagina.reload();
    const reintento = await Promise.all([
        respuestaWeb(pagina, resp => esAltaCotizacion(resp.url()) && resp.request().method() === "POST"),
        pagina.getByRole("button", {name: "Recuperar cotización"}).click(),
    ]);
    assert.equal(reintento[0].status(), 200);
    assert.equal(reintento[0].request().headers()["idempotency-key"], clave);
    const avisoGuardado = pagina.getByRole("status").filter({hasText: "recuperada"});
    await avisoGuardado.waitFor();
    assert.equal(new URL(pagina.url()).pathname, "/cotizaciones/");
    await avisoGuardado.getByRole("link", {name: "Ver cotización"}).click();
    await pagina.getByRole("heading", {name: /Cotización COT-/}).waitFor();
    assert.match(await pagina.locator("main").innerText(), /3\.600/);
    assert.equal(await pagina.locator("main b").count(), 0);
    const rutaCotizacion = new URL(pagina.url()).pathname;
    await pdf(pagina, rutaCotizacion + "imprimir/?tipo=termica");
    await pdf(pagina, rutaCotizacion + "imprimir/?tipo=a4&descargar=1");
    assert.equal(django("shell", "-c", "from inventario.models import Cotizacion, SesionCaja, Venta; print(Cotizacion.objects.count(), SesionCaja.objects.count(), Venta.objects.count())"), "1 0 0");
    console.log("OK cotización con caja cerrada, ficha activa, catálogo, pérdida de respuesta, recarga, reintento y PDF");

    const apertura = await operacion(pagina, cuenta, "/caja/abrir/", {efectivo_inicial: 2000});
    assert.equal(apertura.status(), 201);
    const sesion = (await apertura.json()).id;
    const venta = {modalidad: "rapida", metodo_pago: "efectivo", monto: 900, monto_recibido: 1000, sesion_caja_id: sesion};
    const ventaClave = randomUUID();
    const confirmada = await operacion(pagina, cuenta, "/pos/registrar-venta/", venta, ventaClave);
    assert.equal(confirmada.status(), 201, await confirmada.text());
    const idVenta = await confirmada.json().then(datos => datos.id);
    await pdf(pagina, `/ventas/${idVenta}/ticket/`);
    await salir(pagina);
    await iniciarSesion(pagina, otro);
    assert.equal((await peticionWeb(pagina, "get", origen + rutaCotizacion)).status(), 404);
    assert.equal((await peticionWeb(pagina, "get", origen + rutaCotizacion + "imprimir/")).status(), 404);
    await salir(pagina);
    await iniciarSesion(pagina, admin);
    assert.equal((await peticionWeb(pagina, "get", origen + rutaCotizacion)).status(), 200);
    const idProducto = django("shell", "-c", "from inventario.models import Producto; print(Producto.objects.get(sku='000020').pk)");
    for (const ruta of ["/imprimir/lista-precios/pdf/", `/imprimir/etiquetas/pdf/?producto_id=${idProducto}`, "/api/exportar-avanzado/?tipo=productos&formato=pdf"]) {
        await pdf(pagina, ruta);
    }
    console.log("OK aislamiento entre vendedores, acceso administrativo y PDF de ticket, precios, etiquetas y exportación");

    for (const width of [320, 390, 768, 1366, 1920]) {
        const telefono = width < 768;
        const ctx = await contexto({viewport: {width, height: 760}, hasTouch: telefono, isMobile: telefono});
        const p = await ctx.newPage();
        await iniciarSesion(p, admin);
        const menu = p.locator("#stockex-sidebar");
        const toggle = p.locator("#stockex-nav-toggle");
        if (width < 992) {
            if (telefono) await toggle.tap();
            else await toggle.click();
            await p.locator('#stockex-nav-toggle[aria-expanded="true"]').waitFor();
            await menu.waitFor();
        }
        const grupo = menu.locator("#stockex-nav-comercial");
        if (width < 992) {
            for (let paso = 0; paso < 16; paso++) {
                if (await grupo.evaluate(elemento => elemento === document.activeElement)) break;
                await p.keyboard.press("Tab");
            }
        } else {
            await grupo.focus();
        }
        assert.equal(await grupo.evaluate(elemento => elemento === document.activeElement), true, `foco en ${width}px`);
        await p.keyboard.press("Enter");
        await grupo.locator("..").locator("ul").waitFor();
        assert.equal(await grupo.evaluate(nodo => nodo.matches(":focus-visible")), true);
        if (width < 992) {
            for (const selector of ["#stockex-nav-inventario", "#stockex-nav-avanzada", "#stockex-nav-gestion"]) {
                await menu.locator(selector).click();
            }
            assert.ok(await menu.locator("nav").evaluate(nav => nav.scrollHeight > nav.clientHeight));
        } else {
            await toggle.click();
            assert.equal(await toggle.getAttribute("aria-expanded"), "false");
            await menu.locator("#stockex-nav-inventario").press("Space");
            assert.equal(await toggle.getAttribute("aria-expanded"), "true");
        }
        if (width === 390) await foto(p, "navegacion-movil");
        if (width < 992) await menu.getByRole("button", {name: "Cerrar navegación"}).click();
        for (const tema of ["light", "dark"]) {
            if (tema === "dark") await p.locator("#dark-mode-toggle").click();
            assert.equal(await p.locator("html").getAttribute("data-bs-theme"), tema);
            for (const ruta of ["/", "/estadisticas/", "/pos/", "/cotizaciones/", "/cotizaciones/crear/", rutaCotizacion]) {
                assert.equal((await p.goto(origen + ruta)).status(), 200);
                await anchoSinDesborde(p, `${width}px ${tema} ${ruta}`);
            }
        }
        if (width === 1366 && process.env.AXE_MODULE) {
            await p.addScriptTag({path: process.env.AXE_MODULE});
            const resultado = await p.evaluate(() => window.axe.run("#main-content", {
                runOnly: {type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"]},
            }));
            assert.deepEqual(resultado.violations.map(v => v.id), []);
            await foto(p, "cotizacion-detalle-oscuro");
            await p.goto(origen + "/#productos");
            await menu.getByRole("link", {name: "Productos", exact: true}).waitFor();
            assert.equal(await menu.getByRole("link", {name: "Productos", exact: true}).getAttribute("aria-current"), "location");
        }
        await ctx.close();
        console.log(`OK Chromium ${width}px · menú, teclado, ambos temas y seis pantallas`);
    }
    await pagina.goto(origen + "/cotizaciones/crear/");
    await pagina.evaluate(() => { document.documentElement.style.zoom = "2"; });
    await anchoSinDesborde(pagina, "zoom CSS 200 %");
    await pagina.evaluate(() => { document.documentElement.style.zoom = ""; });
    assert.deepEqual(errores, []);
    await salir(pagina);
    console.log("OK ampliación CSS 200 %, axe-core en detalle y cierre de sesión");
} finally {
    await browser?.close();
    if (server?.exitCode === null && server.signalCode === null) {
        const cerrada = new Promise(resolve => server.once("close", resolve));
        server.kill();
        await cerrada;
    }
    await rm(tmp, {recursive: true, force: true});
}
