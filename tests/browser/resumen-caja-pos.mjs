import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {randomBytes} from "node:crypto";
import {mkdir, mkdtemp, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {setTimeout as esperar} from "node:timers/promises";
import {fileURLToPath} from "node:url";

const require = createRequire(import.meta.url);
const pw = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const {expect} = require(`${process.env.PLAYWRIGHT_MODULE || "playwright"}/test`);
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const capturas = process.env.STOCKEX_CAPTURAS;
const motores = (process.env.STOCKEX_MOTORES || "chromium,firefox,webkit").split(",");
const rutaResumen = "**/pos/resumen-caja/";
const rutaVenta = "**/pos/registrar-venta/";
const moneda = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const pos = (p, sufijo) => p.locator(`#pos-${sufijo}`);
const panel = p => p.locator("[data-resumen-caja]");
const lista = p => panel(p).locator("[data-recientes] li");
const ventaNueva = p => panel(p).locator("[data-confirmada]");
const ancho = (width, height = 900) => ({width, height});

async function iniciar(temporal) {
    const env = {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
        SECRET_KEY: randomBytes(32).toString("hex"), DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3")};
    const python = process.env.PYTHON || "python";
    const gestionar = (...args) => {
        const r = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env, encoding: "utf8"});
        assert.equal(r.status, 0, r.stderr || r.stdout);
    };
    gestionar("migrate", "--noinput", "--verbosity", "0");
    gestionar("shell", "-c", `
from inventario.models import Cliente, NotificacionUsuario
from django.contrib.auth.models import User
from django.urls import reverse
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
Cliente.objects.create(nombre="Cliente sintético STK-10G")
admin = User.objects.get(username="pos-administrador")
NotificacionUsuario.objects.create(usuario=admin, tipo="soporte_admin", titulo="Aviso sintético de soporte",
    mensaje="Actualización de prueba", url_relacionada=reverse("soporte_admin"))
`);
    const listener = createServer();
    await new Promise(resolve => listener.listen(0, "127.0.0.1", resolve));
    const direccion = `127.0.0.1:${listener.address().port}`;
    await new Promise(resolve => listener.close(resolve));
    const django = spawn(python, ["manage.py", "runserver", direccion, "--noreload"], {cwd: raiz, env});
    const origen = `http://${direccion}`;
    const errores = [];
    django.stderr.on("data", data => errores.push(String(data)));
    for (let i = 0; i < 150 && django.exitCode === null; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return {django, origen};
        await esperar(100);
    }
    django.kill();
    throw new Error(errores.slice(-5).join("\n"));
}

async function contexto(browser, opciones = {}) {
    const c = await browser.newContext({viewport: ancho(1440, 960), locale: "es-CL", reducedMotion: "reduce", ...opciones});
    c.setDefaultTimeout(10_000);
    await c.addInitScript(() => {
        if (window === top && /^https?:$/.test(location.protocol)) {
            localStorage.setItem("primer_uso_favoritos", "true");
        }
    });
    if (process.env.POS_CDN_LOCAL) {
        await c.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const contentType = archivo.endsWith(".css") ? "text/css" : archivo.endsWith(".js") ? "application/javascript" : "font/woff2";
            return route.fulfill({path: join(process.env.POS_CDN_LOCAL, archivo), contentType});
        });
    }
    return c;
}

async function iniciarSesion(p, origen, usuario) {
    await p.goto(origen + "/login/");
    await p.locator("#id_username").fill(usuario);
    await p.locator("#id_password").fill("Prueba-local-STK04B!");
    await Promise.all([
        p.waitForURL(url => url.pathname === "/"),
        p.locator('form button[type="submit"]').click(),
    ]);
}

async function elegir(p, id) {
    await p.locator(`label[for="pos-${id}"]`).click();
}

async function comprobarTotal(p, importe, cantidad) {
    await expect(panel(p).locator("[data-total]")).toHaveText(moneda.format(importe));
    await expect(panel(p).locator("[data-cantidad]")).toHaveText(`${cantidad} ${cantidad === 1 ? "venta vigente" : "ventas vigentes"}`);
}

async function captura(p, nombre, guardar = true) {
    if (capturas && guardar) {
        await p.evaluate(() => window.scrollTo(0, 0));
        await p.screenshot({path: join(capturas, `${nombre}.png`), animations: "disabled"});
    }
}

async function rapida(p, monto, metodo, atajo) {
    if (metodo) await elegir(p, metodo);
    await pos(p, "monto").fill(String(monto));
    const confirmacion = p.waitForResponse(r => r.url().endsWith("/pos/registrar-venta/"));
    if (atajo) await pos(p, "monto").press("Control+Enter");
    else await pos(p, "registrar").click();
    const r = await confirmacion;
    assert.equal(r.status(), 201, await r.text());
    await expect(pos(p, "estado")).toHaveText("Venta registrada.");
    await expect(pos(p, "monto")).toBeFocused();
    return r.json();
}

async function sinDesbordes(p, medidas) {
    await p.setViewportSize(medidas);
    assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const caja = await pos(p, "registrar").boundingBox();
    assert.ok(caja.x >= 0 && caja.x + caja.width <= medidas.width);
    if (medidas.width === 950) assert.ok(caja.y + caja.height <= 510, JSON.stringify(caja));
}

async function evaluar(browser, origen, motor) {
    const guardar = motor === "chromium";
    const c = await contexto(browser);
    const p = await c.newPage();
    const errores = [];
    c.on("page", pagina => pagina.on("pageerror", error => errores.push(String(error))));
    p.on("pageerror", error => errores.push(String(error)));
    await iniciarSesion(p, origen, "pos-administrador");
    let consultas = 0;
    p.on("request", r => { if (r.url().endsWith("/pos/resumen-caja/")) consultas++; });
    await p.goto(origen + "/pos/");
    await comprobarTotal(p, 0, 0);
    await expect(panel(p).locator("[data-sin-ventas]")).toBeVisible();
    assert.equal(consultas, 0);
    await captura(p, "07-caja-sin-ventas", guardar);

    await pos(p, "recibido").fill("20000");
    const primera = await rapida(p, 10000, undefined, true);
    assert.equal(primera.cambio, 10000);
    await comprobarTotal(p, 10000, 1);
    await expect(ventaNueva(p)).toHaveAttribute("data-venta", String(primera.id));
    await expect(ventaNueva(p)).toContainText("Registrada");
    await captura(p, "03-venta-confirmada", guardar);
    const tarjeta = await rapida(p, 8000, "tarjeta");
    await rapida(p, 6000, "transferencia");
    await comprobarTotal(p, 24000, 3);
    await elegir(p, "modo-detallada");
    const buscador = pos(p, "detallada").locator("[data-consulta]");
    await elegir(p, "tarjeta");
    for (const total of [25700, 27400]) {
        await buscador.fill("Jugo de manzana");
        await p.getByRole("option", {name: /Jugo de manzana/}).first().click();
        await expect(pos(p, "lineas").locator("li")).toHaveCount(1);
        if (total === 25700) {
            await captura(p, "02-venta-detallada-escritorio", guardar);
            const campana = p.locator("#stockex-notificaciones-toggle");
            await campana.click();
            await expect(p.locator("#stockex-notificaciones-panel")).toBeVisible();
            await campana.press("Escape");
            await expect(pos(p, "lineas").locator("li")).toHaveCount(1);
        }
        await pos(p, "registrar").click();
        await expect(buscador).toBeFocused();
        await comprobarTotal(p, total, total === 25700 ? 4 : 5);
    }
    await elegir(p, "modo-rapida");
    await elegir(p, "credito");
    await pos(p, "monto").fill("4000");
    await pos(p, "cliente-buscar").fill("Cliente sintético STK-10G");
    await p.getByRole("option", {name: /Cliente sintético STK-10G/}).click();
    await pos(p, "registrar").click();
    await expect(pos(p, "fiado-confirmacion")).toBeVisible();
    await pos(p, "fiado-confirmar").click();
    await comprobarTotal(p, 31400, 6);
    await expect(lista(p)).toHaveCount(5);
    await expect(panel(p).locator('[data-metodo="credito"] [data-importe]')).toHaveText("$4.000");
    await expect(panel(p).locator('[data-metodo="efectivo"] .pos-resumen-barra > span')).toHaveCSS("width", /px$/);
    await captura(p, "04-ultimas-cinco-ventas", guardar);
    await pos(p, "monto").fill("4300");
    await panel(p).getByRole("link", {name: "Ver historial de ventas"}).click();
    const consulta = p.locator("#stockex-consulta-operativa");
    await expect(consulta).toBeVisible();
    await consulta.getByRole("button", {name: "Volver a la operación"}).click();
    await expect(pos(p, "monto")).toHaveValue(/4.?300/);
    await pos(p, "monto").fill("");

    const otra = await c.newPage();
    await otra.goto(`${origen}/ventas/${tarjeta.id}/`);
    await otra.locator("summary").filter({hasText: /^Anular venta$/}).click();
    await otra.locator("#motivo-anulacion").fill("Duplicación sintética");
    await otra.getByRole("button", {name: "Revisar anulación"}).click();
    await otra.getByRole("dialog").getByRole("button", {name: "Anular venta", exact: true}).click();
    await expect(otra.locator('[data-estado-venta="anulada"]')).toBeVisible();
    await p.bringToFront();
    await comprobarTotal(p, 23400, 5);
    await expect(lista(p).locator("[data-anulada]:visible")).toHaveText(/Anulada/);
    await captura(p, "05-venta-anulada", guardar);

    await p.route(rutaResumen, route => route.abort());
    await rapida(p, 900, "efectivo");
    await expect(panel(p).locator("[data-resumen-estado]")).toHaveText(/Datos desactualizados/);
    await comprobarTotal(p, 23400, 5);
    await captura(p, "08-resumen-desactualizado", guardar);
    await p.unroute(rutaResumen);
    await panel(p).getByRole("button", {name: "Actualizar resumen"}).click();
    await comprobarTotal(p, 24300, 6);

    const claves = [];
    await p.route(rutaVenta, async route => {
        claves.push(route.request().headers()["idempotency-key"]);
        if (claves.length === 1) {
            const real = await route.fetch();
            assert.equal(real.status(), 201);
            await route.abort();
        } else await route.continue();
    });
    await pos(p, "monto").fill("700");
    await pos(p, "registrar").click();
    await expect(pos(p, "registrar")).toHaveText("Reintentar registro");
    await comprobarTotal(p, 24300, 6);
    await pos(p, "actualizar-caja").click();
    await comprobarTotal(p, 25000, 7);
    await expect(pos(p, "registrar")).toHaveText("Reintentar registro");
    await pos(p, "registrar").click();
    await expect(pos(p, "estado")).toHaveText("Venta recuperada. Ya estaba registrada.");
    assert.deepEqual(claves, [claves[0], claves[0]]);
    await comprobarTotal(p, 25000, 7);
    await expect(ventaNueva(p)).toHaveCount(0);
    await p.unroute(rutaVenta);

    let liberar, observada, solicitudes = 0;
    const antigua = new Promise(resolve => { observada = resolve; });
    const pausa = new Promise(resolve => { liberar = resolve; });
    await p.route(rutaResumen, async route => {
        if (++solicitudes !== 1) return route.continue();
        const respuesta = await route.fetch();
        observada(await respuesta.json());
        await pausa;
        await route.fulfill({response: respuesta}).catch(() => {});
    });
    await pos(p, "actualizar-caja").click();
    assert.equal((await antigua).resumen.total, "25000");
    await rapida(p, 100);
    await comprobarTotal(p, 25100, 8);
    liberar();
    await p.unrouteAll({behavior: "wait"});
    await comprobarTotal(p, 25100, 8);
    assert.ok(solicitudes >= 2);

    await p.reload();
    await comprobarTotal(p, 25100, 8);
    if (["chromium", "edge"].includes(motor)) {
        const cdp = await c.newCDPSession(p);
        await Promise.all([p.waitForEvent("load"), cdp.send("Page.reload", {ignoreCache: true})]);
        await cdp.detach();
    }
    await comprobarTotal(p, 25100, 8);
    await captura(p, "01-venta-rapida-escritorio", guardar);
    for (const medidas of [ancho(320), ancho(390), ancho(768), ancho(950, 510), ancho(1024), ancho(1366), ancho(1920)]) {
        await sinDesbordes(p, medidas);
        if (medidas.width === 950) await captura(p, "12-950x510", guardar);
    }
    await p.setViewportSize(ancho(1440, 960));
    await p.locator("#dark-mode-toggle").click();
    await expect(p.locator("html")).toHaveAttribute("data-bs-theme", "dark");
    await captura(p, "09-tema-oscuro", guardar);
    await p.locator("#dark-mode-toggle").click();

    const {isMobile, ...dispositivo} = pw.devices[motor === "webkit" ? "iPhone 13" : "Pixel 7"];
    const movil = await contexto(browser, {...dispositivo, isMobile: motor !== "firefox" && isMobile});
    const m = await movil.newPage();
    await iniciarSesion(m, origen, "pos-vendedor-a");
    await m.goto(origen + "/pos/");
    await comprobarTotal(m, 0, 0);
    await rapida(m, 1200, "efectivo");
    await comprobarTotal(m, 1200, 1);
    await captura(m, "10-movil-plegado", guardar);
    const expandir = panel(m).getByRole("button", {name: "Ver resumen"});
    await expandir.focus();
    await expandir.press("Enter");
    await expect(panel(m).locator("[data-desplegar]")).toHaveAttribute("aria-expanded", "true");
    await expect(panel(m).locator("[data-desplegar]")).toBeFocused();
    await expect(lista(m)).toBeVisible();
    await captura(m, "11-movil-desplegado", guardar);
    await m.evaluate(() => { localStorage.setItem("fontSize", "150"); });
    await m.reload();
    await expect(m.locator("html")).toHaveCSS("font-size", "24px");
    assert.ok(await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await m.locator("#dark-mode-toggle").click();
    await expect(m.locator("html")).toHaveAttribute("data-bs-theme", "dark");
    await movil.close();

    await p.goto(origen + "/ventas/");
    await p.goBack();
    await comprobarTotal(p, 25100, 8);
    await p.goForward();
    await p.waitForURL(url => url.pathname === "/ventas/");
    await p.goBack();
    await comprobarTotal(p, 25100, 8);
    await pos(p, "monto").fill("4600");
    await otra.goto(origen + "/caja/");
    await otra.locator("#caja-contado").fill("11700");
    await otra.getByRole("button", {name: "Revisar cierre"}).click();
    await otra.locator("#caja-confirmar").click();
    await p.bringToFront();
    await expect(panel(p).locator("[data-resumen-estado]")).toHaveText("No tienes una caja abierta");
    await expect(panel(p).locator("[data-total]")).toBeHidden();
    await captura(p, "06-caja-cerrada", guardar);
    await otra.goto(origen + "/caja/");
    await otra.locator('[name="efectivo_inicial"]').fill("0");
    await otra.getByRole("button", {name: "Abrir caja", exact: true}).click();
    await otra.getByRole("dialog").getByRole("button", {name: "Confirmar apertura"}).click();
    await p.bringToFront();
    await comprobarTotal(p, 0, 0);
    await expect(pos(p, "monto")).toHaveValue(/4.?600/);
    await expect(pos(p, "registrar")).toHaveText(/Revisar para mi caja/);
    await pos(p, "registrar").click();
    await expect(pos(p, "error")).toHaveText(/Borrador revisado/);
    await comprobarTotal(p, 0, 0);
    await otra.locator("#stockex-cuenta-toggle").click();
    await otra.getByRole("button", {name: "Cerrar sesión"}).click();
    await otra.waitForURL(url => url.pathname === "/login/");
    await p.bringToFront();
    await p.evaluate(() => window.dispatchEvent(new Event("focus")));
    await p.waitForURL(url => url.pathname === "/login/");
    await expect(panel(p)).toHaveCount(0);
    assert.deepEqual(errores, []);
    await c.close();
    console.log(`${motor}: venta, foco, fallo de red, idempotencia, respuestas desordenadas, anulación, cambio de caja, historial, temas y tamaños aprobados`);
}

if (capturas) await mkdir(capturas, {recursive: true});
for (const motor of motores) {
    const temporal = await mkdtemp(join(tmpdir(), "stk10g-browser-"));
    let django, browser;
    try {
        const tipo = motor === "edge" ? "chromium" : motor;
        const opciones = motor === "edge" ? {channel: "msedge", executablePath: process.env.EDGE_PATH}
            : motor === "chromium" && process.env.CHROMIUM_PATH ? {executablePath: process.env.CHROMIUM_PATH} : {};
        browser = process.env.STOCKEX_PW_ENDPOINT
            ? await pw[tipo].connect(process.env.STOCKEX_PW_ENDPOINT, {exposeNetwork: "<loopback>"})
            : await pw[tipo].launch(opciones);
        const servidor = await iniciar(temporal);
        django = servidor.django;
        await evaluar(browser, servidor.origen, motor);
    } finally {
        await browser?.close();
        django?.kill();
        await rm(temporal, {recursive: true, force: true});
    }
}
