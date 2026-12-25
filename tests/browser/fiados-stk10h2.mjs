import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {once} from "node:events";
import {mkdir, mkdtemp, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {basename, join, resolve} from "node:path";
import {setTimeout as esperar} from "node:timers/promises";
import {fileURLToPath} from "node:url";

const require = createRequire(import.meta.url);
const modulo = process.env.PLAYWRIGHT_MODULE || "playwright";
const {chromium} = require(modulo);
const {expect} = require(modulo + "/test");
const repo = process.env.STOCKEX_RAIZ || fileURLToPath(new URL("../../", import.meta.url));
const evidencia = process.env.STOCKEX_CAPTURAS;
const antes = process.env.STOCKEX_ANTES === "1";
const python = process.env.PYTHON || "python";
const temporal = await mkdtemp(join(resolve(process.env.STOCKEX_TEMP || repo), ".stk10h2-"));
const admin = "pos-administrador";
const vendedor = "pos-vendedor-a";
const principal = "Almacén Horizonte";
const plural = "Comercial Roble";
const abonar = "**/fiados/cuentas/*/abonar/";
const refresco = url => url.pathname === "/fiados/" && url.searchParams.get("fragmento") === "abono";
const controles = page => page.locator("#abono-confirmacion");
const fila = (page, nombre) => page.locator("#fiados-listado li").filter({hasText: nombre});
const boton = (page, nombre) => page.getByRole("button", {name: nombre, exact: true});
const enlace = (page, nombre) => page.getByRole("link", {name: nombre, exact: true});
const importe = page => page.locator("#abono-importe");
const confirmar = page => boton(page, "Confirmar abono");
const dialogoPanel = (page, nombre) => boton(page, "Registrar abono de " + nombre);
const env = {
    ...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3"),
    CIERRE_CORREO_HABILITADO: "false", SOPORTE_ADJUNTOS_HABILITADOS: "false",
};
let servidor, browser, origen;

function django(...args) {
    const r = spawnSync(python, ["manage.py", ...args], {cwd: repo, env, encoding: "utf8"});
    assert.equal(r.status, 0, r.stderr || r.stdout);
    return r.stdout;
}

async function arranque() {
    django("migrate", "--noinput", "--verbosity", "0");
    django("shell", "-c", `
from django.contrib.auth.models import User
from inventario.models import Cliente, CuentaPorCobrar
from tests.browser.punto_venta_django import preparar_datos
from tests.test_fiados import fiar, pagar
preparar_datos()
admin = User.objects.get(username="pos-administrador")
def generar(nombre, documentos):
    cliente = Cliente.objects.create(nombre=nombre)
    for documento, total, abono in documentos:
        _, cuenta = fiar(admin, cliente, total)
        CuentaPorCobrar.objects.filter(pk=cuenta.pk).update(numero_documento=documento)
        if abono:
            pagar(admin, cuenta, abono, "transferencia")
    return cliente
generar("Almacén Horizonte", [("CF-H01", 12000, 2000)])
generar("Comercial Roble", [("CF-R01", 5000, 0), ("CF-R02", 7000, 0)])
generar("Distribuidora Valle", [("CF-V01", 6000, 6000)])
Cliente.objects.create(nombre="Mercado Aurora")
`);
    const puerto = createServer().listen(0, "127.0.0.1");
    await once(puerto, "listening");
    const direccion = "127.0.0.1:" + puerto.address().port;
    await new Promise(r => puerto.close(r));
    origen = "http://" + direccion;
    servidor = spawn(python, ["manage.py", "runserver", direccion, "--noreload"], {cwd: repo, env});
    let mensajes = "";
    servidor.stderr.on("data", datos => { mensajes = (mensajes + datos).slice(-5000); });
    for (let t = 0; t < 160 && servidor.exitCode === null; t++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(125);
    }
    throw new Error(mensajes);
}

async function entrar(usuario, opciones = {}) {
    const contexto = await browser.newContext({
        viewport: {width: 1366, height: 920}, locale: "es-CL", reducedMotion: "reduce",
        ...opciones,
    });
    contexto.setDefaultTimeout(10_000);
    await contexto.addInitScript(() => localStorage.setItem("primer_uso_favoritos", "true"));
    if (process.env.POS_CDN_LOCAL) {
        await contexto.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const contentType = archivo.endsWith(".css") ? "text/css"
                : archivo.endsWith(".js") ? "text/javascript" : "font/woff2";
            return route.fulfill({
                path: join(process.env.POS_CDN_LOCAL, archivo), contentType,
                headers: {"Access-Control-Allow-Origin": "*"},
            }).catch(() => route.abort());
        });
    }
    const pagina = await contexto.newPage();
    pagina.on("pageerror", error => console.error(error));
    await pagina.goto(origen + "/login/");
    await pagina.locator("#id_username").fill(usuario);
    await pagina.locator("#id_password").fill("Prueba-local-STK04B!");
    await Promise.all([pagina.waitForURL(origen + "/"), boton(pagina, "Iniciar sesión").click()]);
    await pagina.goto(origen + "/fiados/");
    return pagina;
}

async function foto(pagina, nombre) {
    if (!evidencia) return;
    await mkdir(evidencia, {recursive: true});
    await pagina.evaluate(() => document.fonts.ready);
    await pagina.screenshot({path: join(evidencia, nombre + ".png"), animations: "disabled"});
}

async function tema(pagina, nombre) {
    if (await pagina.locator("html").getAttribute("data-bs-theme") !== nombre) {
        await pagina.locator("#dark-mode-toggle").click();
    }
}

async function abrirDialogo(pagina, nombre = principal) {
    if (antes) {
        await pagina.locator("li").filter({hasText: principal}).locator("a[href*='/fiados/gestion/clientes/']").click();
        await pagina.getByRole("link", {name: /Registrar abono/}).click();
    } else {
        await dialogoPanel(pagina, nombre).click();
    }
    await expect(controles(pagina)).toBeVisible();
    await expect(pagina.locator("#abono-cancelar")).toBeVisible();
    if (nombre === plural) await expect(pagina.locator("#abono-cuenta")).toBeEnabled();
    else await expect(importe(pagina)).toBeEnabled();
}

async function visual() {
    for (const usuario of [vendedor, admin]) {
        const rol = usuario === admin ? "administrador" : "vendedor";
        const pagina = await entrar(usuario, {hasTouch: true});
        for (const ancho of (antes ? [390, 1366] : [320, 390, 768, 950, 1366])) {
            await pagina.setViewportSize({width: ancho, height: ancho === 950 ? 510 : 920});
            for (const color of (antes ? ["light"] : ["light", "dark"])) {
                await tema(pagina, color);
                const capturar = color === "light" && (ancho === 390 || ancho === 1366);
                await pagina.evaluate(pct => { document.documentElement.style.fontSize = pct; }, capturar ? "100%" : "125%");
                if (capturar) await foto(pagina, `panel-${rol}-${ancho}`);
                await abrirDialogo(pagina);
                if (capturar) await foto(pagina, `abono-${rol}-${ancho}`);
                if (antes) {
                    await pagina.goto(origen + "/fiados/");
                    continue;
                }
                await importe(pagina).fill("1200");
                await expect(pagina.locator("#abono-proyectado")).toHaveText(/8.800/);
                if (ancho === 320) {
                    await expect(importe(pagina)).toBeFocused();
                    await pagina.setViewportSize({width: ancho, height: 392});
                    await expect(confirmar(pagina)).toBeInViewport();
                    await expect(importe(pagina)).toBeInViewport({ratio: .9});
                    if (color === "dark" && usuario === vendedor) await foto(pagina, "abono-vendedor-320-oscuro-125");
                    await pagina.setViewportSize({width: ancho, height: 920});
                }
                if (capturar) await pagina.evaluate(() => { document.documentElement.style.fontSize = "125%"; });
                const anchos = await pagina.evaluate(() => {
                    const modal = document.getElementById("abono-confirmacion");
                    const cuerpo = modal.querySelector(".stockex-dialogo-cuerpo");
                    return [
                        [document.documentElement.scrollWidth, innerWidth],
                        [modal.scrollWidth, modal.clientWidth],
                        [cuerpo.scrollWidth, cuerpo.clientWidth],
                    ];
                });
                assert(anchos.every(([contenido, visible]) => contenido <= visible + 1),
                    `Desborde en ${rol}, ${ancho}px, ${color}: ${JSON.stringify(anchos)}`);
                await boton(pagina, "Cancelar").click();
                await expect(controles(pagina)).not.toBeVisible();
                await expect(dialogoPanel(pagina, principal)).toBeFocused();
                await enlace(pagina, "Ver historial de " + principal).click();
                await pagina.evaluate(() => { document.documentElement.style.fontSize = "125%"; });
                assert(await pagina.locator(".paneles-fiados").evaluate(ficha => ficha.scrollWidth <= ficha.clientWidth + 1),
                    `Desborde en el historial de ${rol}, ${ancho}px, ${color}`);
                await enlace(pagina, "Volver a Fiados").click();
                await pagina.evaluate(() => window.scrollTo(0, 0));
            }
        }
        await pagina.context().close();
    }
    console.log(antes ? "Comparativas de main capturadas en ambos perfiles." : "20 combinaciones de perfil, ancho y tema validadas.");
}

async function vendedorAbona() {
    const pagina = await entrar(vendedor, {viewport: {width: 390, height: 844}});
    await expect(fila(pagina, "Distribuidora Valle")).toHaveCount(0);
    await expect(pagina.locator("#fiados-total-clientes")).toHaveText("2");

    await abrirDialogo(pagina, plural);
    const selector = pagina.locator("#abono-cuenta");
    await expect(selector.locator("option")).toHaveCount(3);
    await expect(selector).toHaveValue("");
    await selector.selectOption({label: await selector.locator("option").filter({hasText: "CF-R01"}).textContent()});
    await expect(pagina.locator("#abono-saldo")).toHaveText(/5.000/);
    await boton(pagina, "Cancelar").click();

    await pagina.locator("#fiados-buscar").fill("Horizonte");
    await boton(pagina, "Filtrar").click();
    await abrirDialogo(pagina);
    let escrituras = 0;
    pagina.on("request", req => { if (req.method() === "POST" && req.url().endsWith("/abonar/")) escrituras++; });
    await importe(pagina).fill("11000");
    await confirmar(pagina).click();
    await expect(pagina.locator("#abono-importe-error-campo")).toHaveText(/no puede superar/);
    assert.equal(escrituras, 0);

    await importe(pagina).fill("1000");
    await pagina.locator("#abono-metodo").selectOption("transferencia");
    await pagina.route(refresco, r => r.abort(), {times: 1});
    await confirmar(pagina).dblclick();
    await expect(pagina.locator("#abono-error")).toHaveText(/está confirmado/);
    await expect(fila(pagina, principal)).toContainText(/10.000/);
    assert.equal(escrituras, 1);
    await enlace(pagina, "Reintentar actualización del listado").click();
    await expect(fila(pagina, principal)).toContainText(/9.000/);
    await expect(pagina.locator("#fiados-total-deuda")).toHaveText(/21.000/);
    assert.equal(escrituras, 1);
    assert.match(pagina.url(), /q=Horizonte/);

    await abrirDialogo(pagina);
    await boton(pagina, "Pagar saldo completo").click();
    await expect(importe(pagina)).toHaveValue("9000");
    await pagina.route(abonar, async r => {
        const guardado = await r.fetch();
        assert.equal(guardado.status(), 201);
        await r.abort();
    }, {times: 1});
    await confirmar(pagina).click();
    await expect(pagina.locator("#abono-error")).toHaveText(/sin confirmar/);
    await expect(fila(pagina, principal)).toBeVisible();
    const antesDeRecargar = escrituras;
    await pagina.reload();
    await expect(boton(pagina, "Reintentar abono pendiente")).toBeVisible();
    assert.equal(escrituras, antesDeRecargar);
    await boton(pagina, "Reintentar abono pendiente").click();
    await expect(pagina.locator("#abono-estado")).toHaveText(/Abono recuperado/);
    await expect(fila(pagina, principal)).toHaveCount(0);
    await expect(pagina.locator("#fiados-total-clientes")).toHaveText("1");
    await pagina.locator("#fiados-vista").selectOption("saldados");
    await boton(pagina, "Filtrar").click();
    await enlace(pagina, "Ver historial de " + principal).click();
    await expect(pagina.locator("#cuentas").locator("..")).toContainText("CF-H01");
    await expect(pagina.getByRole("list", {name: "Historial de abonos"}).locator("li")).toHaveCount(3);
    await expect(enlace(pagina, "Eliminar cliente")).toHaveCount(0);
    assert.equal(escrituras, 3);
    await pagina.context().close();
    console.log("Vendedor: cuenta explícita, abono parcial, refresco de solo lectura, pérdida de respuesta y recuperación.");
}

async function adminGestiona() {
    const pagina = await entrar(admin);
    await pagina.locator("#fiados-vista").selectOption("saldados");
    await boton(pagina, "Filtrar").click();
    await enlace(pagina, "Ver historial de " + principal).click();
    await enlace(pagina, "Eliminar cliente").click();
    await expect(pagina.getByText(/tiene historial financiero/)).toBeVisible();
    await enlace(pagina, "Archivar en Fiados").click();
    await boton(pagina, "Confirmar archivo").click();
    await expect(fila(pagina, principal)).toHaveCount(0);
    await pagina.locator("#fiados-vista").selectOption("archivados");
    await boton(pagina, "Filtrar").click();
    await expect(fila(pagina, principal)).toContainText("Archivado");
    await foto(pagina, "archivados-administrador-1366");
    await enlace(pagina, "Ver historial de " + principal).click();
    await enlace(pagina, "Restaurar en Fiados").click();
    await boton(pagina, "Confirmar restauración").click();
    await expect(fila(pagina, principal)).toHaveCount(0);

    await pagina.locator("#fiados-vista").selectOption("todos");
    await boton(pagina, "Filtrar").click();
    await enlace(pagina, "Ver historial de Mercado Aurora").click();
    await enlace(pagina, "Eliminar cliente").click();
    await boton(pagina, "Confirmar eliminación").click();
    await expect(fila(pagina, "Mercado Aurora")).toHaveCount(0);

    await abrirDialogo(pagina, plural);
    await pagina.locator("#abono-cuenta").selectOption({index: 1});
    await importe(pagina).fill("50");
    django("shell", "-c", `
from django.contrib.auth.models import User
from inventario.models import SesionCaja
from tests.test_fiados import cerrar
from tests.test_caja import abrir
admin=User.objects.get(username="pos-administrador")
cerrar(admin, SesionCaja.objects.get(propietario=admin, cerrada_en__isnull=True), 0)
abrir(admin)
`);
    await confirmar(pagina).click();
    await expect(pagina.locator("#abono-error")).toHaveText(/caja.*cambi/i);
    django("shell", "-c", `
from django.contrib.auth.models import User
from inventario.models import SesionCaja
from tests.test_fiados import cerrar
admin=User.objects.get(username="pos-administrador")
cerrar(admin, SesionCaja.objects.get(propietario=admin, cerrada_en__isnull=True), 0)
`);
    await dialogoPanel(pagina, plural).click();
    await expect(pagina.locator("#abono-consulta")).toHaveText(/Abre Mi caja/);
    await expect(confirmar(pagina)).toBeDisabled();
    await pagina.context().close();
    console.log("Administrador: archivo, restauración, eliminación controlada y cambio concurrente de caja.");
}

try {
    await arranque();
    browser = await chromium.launch({
        executablePath: process.env.CHROMIUM_PATH,
        args: ["--no-sandbox"],
    });
    await visual();
    if (!antes) {
        await vendedorAbona();
        await adminGestiona();
    }
} finally {
    await browser?.close();
    if (servidor && servidor.exitCode === null) {
        const detenido = once(servidor, "exit");
        servidor.kill();
        await detenido;
    }
    await rm(temporal, {recursive: true, force: true});
}
