import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {mkdir, mkdtemp, rm} from "node:fs/promises";
import {once} from "node:events";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {setTimeout as esperar} from "node:timers/promises";
import {fileURLToPath} from "node:url";

const require = createRequire(import.meta.url);
const modulo = process.env.PLAYWRIGHT_MODULE || "playwright";
const pw = require(modulo);
const {expect: verificar} = require(modulo + "/test");
const expect = verificar.configure({timeout: 20000});
const raiz = process.env.STOCKEX_RAIZ || fileURLToPath(new URL("../../", import.meta.url));
const motores = (process.env.STOCKEX_MOTORES || "chromium,firefox,webkit").split(",");
const salida = process.env.STOCKEX_CAPTURAS;
const antes = process.env.STOCKEX_ANTES === "1";
const casos = (process.env.STOCKEX_CASOS || "notificaciones,caja,visual").split(",");
const admin = "pos-administrador";
const vendedor = "pos-vendedor-a";
const campana = p => p.locator("#stockex-notificaciones-toggle");
const contador = p => campana(p).locator(".stockex-bell-count");
const panel = p => p.locator("#stockex-notificaciones-panel");
const centro = p => p.locator("#stockex-notificaciones");
const consulta = p => p.locator("#stockex-consulta-operativa");
const caja = (p, id) => p.locator("#caja-" + id);
const boton = (p, nombre) => p.getByRole("button", {name: nombre, exact: true});
const fragmento = "**/caja/?fragmento=resumen";
const clp = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const temporales = [];
let django, origen, gestionar, fase;

function credenciales(temporal) {
    return {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
        DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3"),
        CIERRE_CORREO_HABILITADO: "false", SOPORTE_ADJUNTOS_HABILITADOS: "false"};
}

async function iniciar() {
    const temporal = await mkdtemp(join(tmpdir(), "stockex-stk10h-"));
    temporales.push(temporal);
    const env = credenciales(temporal);
    const python = process.env.PYTHON || "python";
    gestionar = (...args) => {
        const r = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env, encoding: "utf8"});
        assert.equal(r.status, 0, r.stderr || r.stdout);
        return r.stdout;
    };
    gestionar("migrate", "--noinput", "--verbosity", "0");
    gestionar("shell", "-c", `
from django.contrib.auth.models import User, Permission
from django.urls import reverse
from inventario.models import NotificacionUsuario
from tests.browser.punto_venta_django import preparar_datos
preparar_datos(con_caja=False)
admin = User.objects.get(username="pos-administrador")
admin.is_superuser = True
admin.save(update_fields=["is_superuser"])
vendedor = User.objects.get(username="pos-vendedor-a")
for usuario, tipo, destino in ((admin, "soporte_admin", "soporte_admin"), (vendedor, "soporte_propio", "soporte_propios")):
    NotificacionUsuario.objects.create(usuario=usuario, tipo="info", titulo="Aviso sin enlace", mensaje="Mensaje sintético de la tienda")
    NotificacionUsuario.objects.create(usuario=usuario, tipo=tipo, titulo="Aviso de soporte de prueba",
        mensaje="Consulta sintética de soporte", url_relacionada=reverse(destino))
limitado = User.objects.get(username="pos-consulta")
limitado.user_permissions.add(Permission.objects.get(codename="abrir_caja"))
`);
    const listener = createServer();
    await new Promise(resolve => listener.listen(0, "127.0.0.1", resolve));
    const direccion = "127.0.0.1:" + listener.address().port;
    await new Promise(resolve => listener.close(resolve));
    origen = "http://" + direccion;
    django = spawn(python, ["manage.py", "runserver", direccion, "--noreload"], {cwd: raiz, env});
    const errores = [];
    django.stderr.on("data", datos => errores.push(String(datos)));
    for (let i = 0; i < 200 && django.exitCode === null; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error(errores.slice(-8).join("\n"));
}

async function perfil(browser, opciones = {}) {
    const context = await browser.newContext({
        viewport: {width: 1366, height: 900}, reducedMotion: "reduce", locale: "es-CL", ...opciones,
    });
    context.setDefaultTimeout(25000);
    await context.addInitScript(() => localStorage.setItem("primer_uso_favoritos", "true"));
    if (process.env.POS_CDN_LOCAL) {
        await context.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const contentType = archivo.endsWith(".css") ? "text/css" : archivo.endsWith(".js") ? "text/javascript" : "font/woff2";
            return route.fulfill({path: join(process.env.POS_CDN_LOCAL, archivo), contentType,
                headers: {"Access-Control-Allow-Origin": "*"}}).catch(() => route.abort());
        });
    }
    return context;
}

async function entrar(page, cuenta, ruta) {
    await page.goto(origen + "/login/");
    await page.locator("#id_username").fill(cuenta);
    await page.locator("#id_password").fill("Prueba-local-STK04B!");
    await Promise.all([
        page.waitForURL(url => url.pathname === "/"),
        boton(page, "Iniciar sesión").click(),
    ]);
    await page.goto(origen + ruta);
}

async function foto(page, nombre, motor) {
    if (!salida || motor !== "chromium") return;
    await mkdir(salida, {recursive: true});
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({path: join(salida, nombre + ".png"), animations: "disabled"});
}

async function total(page, cantidad) {
    if (cantidad === 0) {
        await expect(contador(page)).toHaveAttribute("hidden", "");
        await expect(campana(page)).toHaveAttribute("aria-label", /0 avisos sin leer/);
    } else {
        await expect(contador(page)).toHaveText(String(cantidad));
        await expect(contador(page)).toBeVisible();
    }
}

async function abrirCampana(page) {
    if (await campana(page).getAttribute("aria-expanded") !== "true") await campana(page).click();
    await expect(panel(page).locator(".stockex-notification-item").first()).toBeVisible();
}

async function estado(page, abierta) {
    await expect(caja(page, "titulo-estado")).toHaveText(abierta ? /Caja abierta/ : "Caja cerrada");
}

async function abrirCaja(page, importe) {
    await boton(page, "Abrir caja").click();
    await caja(page, "inicial").fill(String(importe));
    await boton(page, "Confirmar apertura").click();
    await estado(page, true);
}

async function centrado(page, dialogo) {
    await expect(dialogo).toBeVisible();
    const resultado = await dialogo.evaluate(nodo => {
        const r = nodo.getBoundingClientRect();
        return {
            centrado: Math.abs((r.left + r.right) / 2 - innerWidth / 2) < 3
                && Math.abs((r.top + r.bottom) / 2 - innerHeight / 2) < 3,
            visible: r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0 && r.bottom <= innerHeight + 1,
            foco: nodo.contains(document.activeElement),
            desborde: document.documentElement.scrollWidth > innerWidth + 1 || nodo.scrollWidth > nodo.clientWidth + 1,
        };
    });
    assert.deepEqual(resultado, {centrado: true, visible: true, foco: true, desborde: false});
}

async function capturaBase(browser, motor) {
    const context = await perfil(browser);
    const page = await context.newPage();
    await entrar(page, admin, "/caja/");
    await caja(page, "inicial").fill("1000");
    await boton(page, "Abrir caja").click();
    await boton(page, "Confirmar apertura").click();
    await estado(page, true);
    await foto(page, "01-mi-caja-antes", motor);
    await page.goto(origen + "/");
    await expect(contador(page)).toHaveText("2");
    await abrirCampana(page);
    await panel(page).locator(".stockex-notification-item").first().click();
    await page.waitForURL("**/ayuda/mesa/");
    await expect(contador(page)).toHaveText("2");
    console.log("Reproducción base: abrir un aviso mantiene el contador en dos.");
    await context.close();

    const cuentaVenta = await perfil(browser);
    const venta = await cuentaVenta.newPage();
    await entrar(venta, vendedor, "/caja/");
    await caja(venta, "inicial").fill("0");
    await boton(venta, "Abrir caja").click();
    await boton(venta, "Confirmar apertura").click();
    await estado(venta, true);
    await caja(venta, "contado").fill("0");
    await boton(venta, "Revisar cierre").click();
    await venta.route(fragmento, ruta => ruta.fulfill({status: 503, body: "Consulta no disponible"}));
    await caja(venta, "confirmar").click();
    await expect(caja(venta, "error")).toContainText("Operación confirmada. Pulsa Actualizar");
    await estado(venta, true);
    console.log("Reproducción base: en vendedor, el cierre confirmado conserva Caja abierta si falla la consulta posterior.");
    await cuentaVenta.close();
}

async function notificaciones(browser, motor) {
    const context = await perfil(browser);
    const pagina = await context.newPage();
    await entrar(pagina, admin, "/notificaciones/");
    await total(pagina, 2);
    await expect(centro(pagina).getByText("Nueva", {exact: true})).toHaveCount(2);
    const otra = await context.newPage();
    await otra.goto(origen + "/notificaciones/");
    await total(otra, 2);
    await pagina.bringToFront();
    await abrirCampana(pagina);
    await total(pagina, 2);
    await foto(pagina, "10-campana-dos-sin-leer", motor);
    await panel(pagina).locator(".stockex-notification-item").first().click();
    await pagina.waitForURL(url => url.pathname === "/ayuda/mesa/");
    await total(pagina, 1);
    await abrirCampana(pagina);
    await foto(pagina, "11-campana-una-sin-leer", motor);
    await panel(pagina).locator(".stockex-notification-item").first().click();
    await total(pagina, 1);
    await otra.bringToFront();
    await total(otra, 1);
    await expect(centro(otra).getByText("Nueva", {exact: true}).filter({visible: true})).toHaveCount(1);
    await centro(otra).locator("[data-notificacion-id]").filter({hasText: "Aviso sin enlace"})
        .getByRole("link", {name: "Ver", exact: true}).click();
    await expect(otra.getByRole("heading", {name: "Aviso sin enlace"})).toBeVisible();
    await expect(otra.getByText("Mensaje sintético de la tienda")).toBeVisible();
    await total(otra, 0);
    await otra.reload();
    await total(otra, 0);
    await pagina.bringToFront();
    await total(pagina, 0);

    gestionar("shell", "-c", `
from django.contrib.auth.models import User
from inventario.models import NotificacionUsuario
usuario = User.objects.get(username="${admin}")
for titulo in ("Marcar esta", "Marcar todas"):
    NotificacionUsuario.objects.create(usuario=usuario, tipo="info", titulo=titulo, mensaje="Sintético")
`);
    await pagina.goto(origen + "/notificaciones/");
    await total(pagina, 2);
    await centro(pagina).locator("[data-notificacion-id]").filter({hasText: "Marcar esta"})
        .getByRole("button", {name: "Marcar como leída", exact: true}).click();
    await total(pagina, 1);
    await boton(pagina, "Marcar todas como leídas").click();
    await total(pagina, 0);
    await context.close();

    const ventas = await perfil(browser);
    const pos = await ventas.newPage();
    await entrar(pos, vendedor, "/caja/");
    await abrirCaja(pos, 0);
    await pos.goto(origen + "/pos/");
    await pos.locator('label[for="pos-modo-detallada"]').click();
    await pos.locator("[data-consulta]").fill("Jugo de manzana");
    await pos.getByRole("option").filter({hasText: "Jugo de manzana"}).click();
    const cantidad = pos.getByRole("textbox", {name: "Cantidad de Jugo de manzana"});
    await cantidad.fill("2");
    await total(pos, 2);
    let post = 0;
    pos.on("request", r => { if (r.method() === "POST" && r.url().includes("/marcar-leida/")) post += 1; });
    const intento = "**/ayuda/mis-reportes/?aviso_abierto=*";
    let liberar;
    const espera = new Promise(resolve => { liberar = resolve; });
    await pos.route(intento, async r => {
        await espera;
        await r.abort().catch(() => {});
    }, {times: 1});
    await abrirCampana(pos);
    await panel(pos).locator(".stockex-notification-item").first().click();
    await expect(consulta(pos).getByText("Cargando consulta…")).toBeVisible();
    await boton(pos, "Volver a la operación").click();
    liberar();
    assert.equal(post, 0);
    await total(pos, 2);
    await expect(cantidad).toHaveValue("2");

    await pos.route(intento, r => r.fulfill({status: 403, body: "Permiso denegado"}), {times: 1});
    await abrirCampana(pos);
    await panel(pos).locator(".stockex-notification-item").first().click();
    await expect(consulta(pos).getByRole("status")).toContainText("no tienes permiso");
    await boton(pos, "Volver a la operación").click();
    assert.equal(post, 0);

    await pos.route("**/marcar-leida/", r => r.abort(), {times: 1});
    await abrirCampana(pos);
    await panel(pos).locator(".stockex-notification-item").first().click();
    await expect(consulta(pos).getByRole("heading", {level: 1})).toBeVisible();
    await expect(consulta(pos).getByRole("status")).toContainText("No se pudo confirmar");
    await total(pos, 2);
    await boton(pos, "Reintentar lectura").click();
    await total(pos, 1);
    await boton(pos, "Volver a la operación").click();
    await expect(cantidad).toHaveValue("2");

    await abrirCampana(pos);
    await panel(pos).getByRole("link", {name: "Ver todas las notificaciones"}).click();
    await expect(consulta(pos).getByRole("heading", {name: "Notificaciones"})).toBeVisible();
    await total(pos, 1);
    await consulta(pos).getByRole("button", {name: "Ver", exact: true}).last().click();
    await expect(consulta(pos).getByText("Mensaje sintético de la tienda")).toBeVisible();
    await total(pos, 0);
    await boton(pos, "Volver a la operación").click();
    await expect(cantidad).toHaveValue("2");
    await ventas.close();
}

async function cierreEntrada(page, importe, observacion) {
    await boton(page, "Cerrar caja").click();
    await expect(caja(page, "contado")).toHaveValue("");
    await caja(page, "contado").fill(String(importe));
    if (observacion) await caja(page, "observaciones-cierre").fill(observacion);
}

async function operaciones(browser, motor) {
    const context = await perfil(browser);
    const pagina = await context.newPage();
    await entrar(pagina, admin, "/caja/");
    const otra = await context.newPage();
    await otra.goto(origen + "/caja/");
    const pos = await context.newPage();
    await pos.goto(origen + "/pos/");
    await pagina.bringToFront();
    await estado(pagina, false);
    let cierres = 0;
    pagina.on("request", r => { if (r.method() === "POST" && r.url().endsWith("/cerrar/")) cierres += 1; });
    await boton(pagina, "Abrir caja").click();
    await centrado(pagina, caja(pagina, "apertura"));
    await pagina.keyboard.press("Tab");
    await expect(caja(pagina, "observaciones-apertura")).toBeFocused();
    await foto(pagina, "03-abrir-caja", motor);
    await pagina.keyboard.press("Escape");
    await expect(boton(pagina, "Abrir caja")).toBeFocused();
    await abrirCaja(pagina, 1000);
    await expect(caja(pagina, "mensaje")).toHaveText("¡Caja abierta exitosamente!");
    await expect(caja(pagina, "pendientes")).toBeHidden();
    await expect(caja(pagina, "resumen").getByRole("heading", {name: "Total vendido"})).toBeVisible();
    await expect(pagina.locator("main details[open]")).toHaveCount(0);
    await foto(pagina, "02-mi-caja-abierta", motor);
    await otra.bringToFront();
    await estado(otra, true);
    await pos.bringToFront();
    await expect(pos.locator("#pos-registrar")).toBeEnabled();
    await pagina.bringToFront();

    for (const [nombre, tipo, importe, esperado] of [
        ["Ingresar dinero", "ingreso", 200, 1200], ["Retirar dinero", "retiro", 50, 1150],
    ]) {
        await boton(pagina, nombre).click();
        const modal = caja(pagina, "movimiento");
        await centrado(pagina, modal);
        await caja(pagina, "importe").pressSequentially("abc-e,");
        await expect(caja(pagina, "importe")).toHaveValue("");
        await caja(pagina, "importe").fill(String(importe));
        await caja(pagina, "motivo").fill(tipo === "ingreso" ? "Fondo de cambio" : "Retiro del turno");
        await foto(pagina, tipo === "ingreso" ? "04-ingresar-dinero" : "05-retirar-dinero", motor);
        await boton(pagina, "Confirmar " + tipo).click();
        await expect(caja(pagina, "mensaje")).toHaveText(tipo === "ingreso"
            ? "Ingreso registrado correctamente" : "Retiro registrado correctamente");
        const efectivo = caja(pagina, "resumen").getByRole("heading", {name: "Efectivo esperado en caja"}).locator("..");
        await expect(efectivo).toContainText(clp.format(esperado));
        await expect(caja(pagina, "resumen").getByText("0 ventas vigentes.", {exact: false})).toBeVisible();
    }

    await cierreEntrada(pagina, 1150);
    await expect(caja(pagina, "diferencia")).toContainText("Tu caja está cuadrada");
    await foto(pagina, "06-conteo-cuadrado", motor);
    await boton(pagina, "Revisar cierre").click();
    await centrado(pagina, caja(pagina, "confirmacion"));
    await foto(pagina, "07-confirmar-cierre", motor);
    await pagina.keyboard.press("Escape");
    await expect(caja(pagina, "contado")).toHaveValue("1.150");
    assert.equal(cierres, 0);
    await boton(pagina, "Revisar cierre").click();
    await pagina.route(fragmento, r => r.fulfill({status: 503, body: "Consulta temporalmente rechazada"}));
    await caja(pagina, "confirmar").evaluate(b => { b.click(); b.click(); });
    await estado(pagina, false);
    await centrado(pagina, caja(pagina, "exito"));
    await expect(caja(pagina, "exito-clasificacion")).toHaveText("Caja cuadrada");
    await expect(caja(pagina, "exito-estado")).toContainText("El cierre está confirmado");
    await expect(caja(pagina, "pendientes")).toBeHidden();
    await expect(pagina.locator("[data-caja-accion=apertura]")).toBeDisabled();
    const comprobante = await caja(pagina, "exito-comprobante").getAttribute("href");
    await boton(pagina, "Aceptar").click();
    await expect(caja(pagina, "recuperar-estado")).toBeVisible();
    assert.equal(cierres, 1);
    await expect(boton(pagina, "Reintentar consulta")).toBeEnabled();
    await pagina.unroute(fragmento);
    await boton(pagina, "Reintentar consulta").click();
    await expect(boton(pagina, "Abrir caja")).toBeEnabled();
    await estado(pagina, false);
    await pos.bringToFront();
    await expect(pos.locator("#pos-registrar")).toBeDisabled();
    await otra.bringToFront();
    await estado(otra, false);
    await abrirCaja(otra, 300);
    await pagina.bringToFront();
    await estado(pagina, true);
    await expect(caja(pagina, "resumen").locator("strong").filter({hasText: "$300"})).toBeVisible();
    assert.equal(cierres, 1);
    assert.equal((await pagina.request.get(origen + comprobante)).status(), 200);

    await cierreEntrada(pagina, 0);
    await expect(caja(pagina, "diferencia")).toContainText("Falta dinero en caja");
    await boton(pagina, "Revisar cierre").click();
    await expect(caja(pagina, "confirmacion")).toBeHidden();
    await expect(caja(pagina, "observaciones-cierre")).toBeFocused();
    await caja(pagina, "observaciones-cierre").fill("Conteo de turno: saldo cero");
    await foto(pagina, "08-cierre-con-faltante", motor);
    await boton(pagina, "Revisar cierre").click();
    await caja(pagina, "confirmar").click();
    await expect(caja(pagina, "exito-clasificacion")).toHaveText("Faltante");
    await foto(pagina, "09-cierre-exitoso", motor);
    await boton(pagina, "Aceptar").click();
    await estado(pagina, false);
    await expect(boton(pagina, "Abrir caja")).toBeEnabled();
    await foto(pagina, "12-mi-caja-cerrada", motor);
    await abrirCaja(pagina, 0);
    await boton(pagina, "Retirar dinero").click();
    await caja(pagina, "importe").fill("2");
    await caja(pagina, "motivo").fill("Ajuste sintético de precisión");
    await boton(pagina, "Confirmar retiro").click();
    await expect(caja(pagina, "resumen").getByRole("heading", {name: "Efectivo esperado en caja"}).locator(".."))
        .toContainText(clp.format(-2));
    await cierreEntrada(pagina, Number.MAX_SAFE_INTEGER, "Diferencia de precisión");
    await boton(pagina, "Revisar cierre").click();
    await caja(pagina, "confirmar").click();
    await expect(caja(pagina, "exito-diferencia")).toHaveText(clp.format(9007199254740993n));

    await context.close();
}

async function visual(browser, motor) {
    const context = await perfil(browser);
    const pagina = await context.newPage();
    await entrar(pagina, admin, "/caja/");
    for (const ancho of [320, 390, 768, 950, 1366, 1920]) {
        await pagina.setViewportSize({width: ancho, height: ancho === 950 ? 510 : 900});
        for (const tema of ["light", "dark"]) {
            if (await pagina.locator("html").getAttribute("data-bs-theme") !== tema) await pagina.locator("#dark-mode-toggle").click();
            await pagina.evaluate(() => { document.documentElement.style.fontSize = "125%"; });
            await boton(pagina, "Abrir caja").click();
            await centrado(pagina, caja(pagina, "apertura"));
            if (ancho === 320 && tema === "dark") await foto(pagina, "13-apertura-movil-oscuro-texto-ampliado", motor);
            await pagina.keyboard.press("Escape");
        }
    }
    await context.close();

    const equipo = motor === "webkit" ? "iPhone 13" : "Pixel 7";
    const {defaultBrowserType, isMobile, ...dispositivo} = pw.devices[equipo];
    const movil = await perfil(browser, {...dispositivo, ...(motor === "firefox" ? {} : {isMobile})});
    const page = await movil.newPage();
    await entrar(page, vendedor, "/caja/");
    if (await boton(page, "Abrir caja").isVisible()) await abrirCaja(page, 0);
    await estado(page, true);
    await page.locator("#dark-mode-toggle").click();
    await foto(page, "14-mi-caja-movil-oscuro", motor);
    await boton(page, "Cerrar caja").click();
    await centrado(page, caja(page, "cierre"));
    await page.keyboard.press("Escape");
    await expect(boton(page, "Cerrar caja")).toBeFocused();
    await movil.close();

    const limitado = await perfil(browser);
    const auxiliar = await limitado.newPage();
    await entrar(auxiliar, "pos-consulta", "/caja/");
    await abrirCaja(auxiliar, 0);
    await expect(boton(auxiliar, "Cerrar caja")).toHaveCount(0);
    await expect(boton(auxiliar, "Ingresar dinero")).toHaveCount(0);
    await expect(caja(auxiliar, "resumen").getByText("Efectivo esperado en caja")).toHaveCount(0);
    await limitado.close();
}

async function auditar(browser) {
    const context = await perfil(browser);
    const pagina = await context.newPage();
    const comunes = ["/", "/caja/", "/fiados/", "/productos/", "/cotizaciones/", "/ventas/", "/notificaciones/"];
    const administrativos = [
        "/ayuda/mesa/", "/estadisticas/", "/usuarios/", "/proveedores/", "/almacenes/", "/movimientos/",
        "/ajustes/", "/compras/", "/facturas/", "/devoluciones/", "/reportes-programados/",
        "/exportacion-avanzada/", "/logs/", "/mantenimiento/", "/backup/",
    ];
    for (const [cuenta, rutas] of [
        [admin, [...comunes, ...administrativos]], [vendedor, [...comunes, "/ayuda/mis-reportes/"]],
    ]) {
        await context.clearCookies();
        await entrar(pagina, cuenta, "/");
        for (const ruta of rutas) {
            await pagina.setViewportSize({width: 1366, height: 900});
            const respuesta = await pagina.goto(origen + ruta);
            assert.equal(respuesta.status(), 200, ruta);
            assert.notEqual(new URL(pagina.url()).pathname, "/login/", ruta);
            const titulo = (await pagina.locator("h1").first().textContent())?.trim();
            await pagina.setViewportSize({width: 390, height: 844});
            const fuera = await pagina.evaluate(() => {
                const main = document.querySelector("#main-content");
                if (!main) return null;
                return document.documentElement.scrollWidth > innerWidth + 1 || main.scrollWidth > main.clientWidth + 1;
            });
            console.log(`${cuenta} · ${ruta} · ${titulo} · desborde en 390px: ${fuera}`);
        }
    }
    await context.close();
}

try {
    for (const motor of motores) {
        await iniciar();
        const ejecutable = process.env[motor.toUpperCase() + "_PATH"];
        const browser = await pw[motor].launch(motor === "chromium" ? {executablePath: ejecutable, args: ["--no-sandbox"]} : {executablePath: ejecutable});
        try {
            if (process.env.STOCKEX_SOLO_AUDITORIA === "1") {
                fase = "auditoría de paneles";
                await auditar(browser);
            } else if (antes) {
                fase = "reproducción de la base";
                await capturaBase(browser, motor);
            } else {
                for (const [clave, nombre, prueba] of [
                    ["notificaciones", "notificaciones", notificaciones],
                    ["caja", "Mi caja", operaciones],
                    ["visual", "visual y permisos", visual],
                ]) {
                    if (!casos.includes(clave)) continue;
                    fase = nombre;
                    await prueba(browser, motor);
                    console.log(`OK ${motor} · ${nombre}`);
                }
            }
        } finally {
            await browser.close();
            if (django.exitCode === null) {
                const terminado = once(django, "exit");
                django.kill();
                await terminado;
            }
        }
    }
} catch (error) {
    console.error(fase, error);
    process.exitCode = 1;
} finally {
    if (django?.exitCode === null && !django.killed) django.kill();
    for (const temporal of temporales) await rm(temporal, {recursive: true, force: true});
}
