import {peticionWeb, leerIntento} from "./transporte-web.mjs";
import assert from "node:assert/strict";
import {createHmac, randomUUID} from "node:crypto";
import {spawn, spawnSync} from "node:child_process";
import {createWriteStream, existsSync} from "node:fs";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const raiz = fileURLToPath(new URL("../../", import.meta.url));
const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const python = process.env.PYTHON || (existsSync(join(raiz, "venv/bin/python")) ? join(raiz, "venv/bin/python") : "python");
const temporal = await mkdtemp(join(tmpdir(), "stockex-caja-browser-"));
const secretoCorreo = createHmac("sha256", "Chromium local").update("STK08").digest("hex");
const env = {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    DATABASE_URL: "sqlite:///" + join(temporal, "caja.sqlite3"),
    CIERRE_CORREO_HABILITADO: "true", CIERRE_CORREO_PROXY_HTTPS: "true",
    CIERRE_CORREO_DESTINATARIOS: "caja@example.invalid", CIERRE_CORREO_SECRETO: secretoCorreo,
    CIERRE_CORREO_MAX_INTENTOS: "1"};

const admin = "pos-administrador", vendedor = "pos-vendedor-a";
const claveCaja = "stockex.caja.pendiente.v1.";
const rutaAbrir = "**/caja/abrir/";
const rutaMov = "**/caja/*/movimientos/";
const rutaCerrar = "**/caja/*/cerrar/";
const rutaVenta = "**/pos/registrar-venta/";
let navegador, django, origen;
const errores = [];

async function prueba(nombre, fn) {
    await fn();
    console.log("OK " + nombre);
}

async function iniciarDjango() {
    for (const args of [
        ["migrate", "--noinput", "--verbosity", "0"],
        ["shell", "-c", "from tests.browser.punto_venta_django import preparar_datos; preparar_datos(con_caja=False)"],
    ]) {
        const proceso = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env, encoding: "utf8"});
        assert.equal(proceso.status, 0, proceso.stderr);
    }
    const puerto = createServer();
    await new Promise(resolve => puerto.listen(0, "127.0.0.1", resolve));
    const direccion = "127.0.0.1:" + puerto.address().port;
    await new Promise(resolve => puerto.close(resolve));
    origen = "http://" + direccion;
    django = spawn(python, ["manage.py", "runserver", "--noreload", direccion], {cwd: raiz, env});
    const log = createWriteStream(join(temporal, "django.log"));
    django.stdout.pipe(log, {end: false});
    django.stderr.pipe(log);
    for (let i = 0; i < 250 && django.exitCode === null; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Django no inició.\n" + await readFile(join(temporal, "django.log"), "utf8"));
}

async function procesarCorreo(operacion, datos = {}) {
    const ruta = `/integraciones/correos-cierre/v1/${operacion}/`;
    const fecha = String(Math.floor(Date.now() / 1000));
    const nonce = randomUUID();
    const body = JSON.stringify(datos);
    const firma = createHmac("sha256", secretoCorreo).update(["POST", ruta, fecha, nonce, body].join("\n")).digest("hex");
    return fetch(origen + ruta, {
        method: "POST", body, redirect: "error", headers: {
            "Content-Type": "application/json", "X-Forwarded-Proto": "https",
            "X-Stockex-Timestamp": fecha, "X-Stockex-Nonce": nonce, "X-Stockex-Signature": firma,
        },
    });
}

async function contexto(opciones = {}) {
    const context = await navegador.newContext({
        viewport: {width: 1366, height: 900}, locale: "es-CL", ignoreHTTPSErrors: true, ...opciones,
    });
    context.setDefaultTimeout(25_000);
    if (process.env.POS_CDN_LOCAL) {
        await context.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = new URL(route.request().url()).pathname.split("/").at(-1);
            const path = join(process.env.POS_CDN_LOCAL, archivo);
            if (!existsSync(path)) return route.abort();
            const contentType = archivo.endsWith(".css") ? "text/css"
                : archivo.endsWith(".js") ? "application/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    context.on("page", page => page.on("pageerror", error => errores.push(String(error))));
    return context;
}

async function entrar(page, cuenta, ruta, javaScriptEnabled = true, borrar = true) {
    if (!borrar) return page.goto(origen + ruta);
    await page.context().clearCookies({name: "sessionid"});
    await page.goto(origen + "/login/");
    await page.locator("#id_username").fill(cuenta);
    await page.locator("#id_password").fill("Prueba-local-STK04B!");
    await Promise.all([
        page.waitForURL(url => url.pathname === "/"),
        page.locator('form button[type="submit"]').click(),
    ]);
    return page.goto(origen + ruta);
}

const el = (page, id) => page.locator("#caja-" + id);
const btn = (page, name) => page.getByRole("button", {name, exact: true});
const confirmarApertura = page => btn(page, "Confirmar apertura").click();
async function abrirCaja(page, importe) {
    await btn(page, "Abrir caja").click();
    await el(page, "inicial").fill(String(importe));
    await confirmarApertura(page);
}
const dialogoCierre = page => el(page, "confirmacion");
const confirmarCierre = page => el(page, "confirmar").click();
const exito = page => el(page, "exito");
async function comprobante(page) {
    await exito(page).getByRole("link", {name: "Ver comprobante"}).click();
    await page.waitForURL(/\/caja\/historial\/\d+\/$/);
}
const aceptarCierre = page => exito(page).getByRole("button", {name: "Aceptar"}).click();
async function registrarMovimiento(page) {
    await el(page, "movimiento").locator("button[type=submit]").click();
}
async function detalleCaja(page, titulo) {
    const seccion = el(page, "resumen").locator("details").filter({has: page.getByText(titulo, {exact: true})});
    if ((await seccion.getAttribute("open")) === null) await seccion.locator("summary").click();
    return seccion;
}
const texto = (loc, valor) => loc.getByText(valor, {exact: typeof valor === "string"}).waitFor();
const postUI = (page, patron, disparar) => Promise.all([
    page.waitForResponse(response => response.url().match(patron) && response.request().method() === "POST"),
    disparar(),
]).then(([response]) => response);

async function esperarEstado(page, abierto) {
    await texto(el(page, "resumen"), abierto ? /Caja abierta/ : "Caja cerrada");
}

const envio = request => ({clave: request.headers()["idempotency-key"], cuerpo: request.postData()});
function observar(page, patron) {
    const envios = [];
    page.context().on("request", request => {
        if (request.method() === "POST" && request.url().match(patron)) envios.push(envio(request));
    });
    return envios;
}

async function perderTrasGuardar(page, ruta) {
    await page.context().route(ruta, async route => {
        const respuesta = await route.fetch();
        assert.equal(respuesta.status(), 201, await respuesta.text());
        await route.abort("failed");
    }, {times: 1});
}

async function csrf(page) {
    return page.locator('meta[name="csrf-token"]').getAttribute("content");
}

async function escribir(page, ruta, data) {
    if (ruta === "/pos/registrar-venta/" || ruta.endsWith("/abonar/")) {
        const respuesta = await peticionWeb(page, "get", origen + "/pos/estado-caja/");
        data = {...data, sesion_caja_id: (await respuesta.json()).sesion_caja_id};
    }
    return peticionWeb(page, "post", origen + ruta, {
        data, headers: {"X-CSRFToken": await csrf(page), "Idempotency-Key": crypto.randomUUID()},
    });
}

async function revisar(page, importe, observaciones = "") {
    if (!(await el(page, "cierre").isVisible())) await btn(page, "Cerrar caja").click();
    await el(page, "contado").fill(String(importe));
    await el(page, "observaciones-cierre").fill(observaciones);
    await btn(page, "Revisar cierre").click();
}

async function verificarAnchos(page, guardar) {
    for (const oscuro of [false, true]) {
        if (oscuro) {
            const antes = await page.locator("[data-gestion-caja] .card:visible").first()
                .evaluate(card => getComputedStyle(card).backgroundColor);
            await page.locator("#dark-mode-toggle").click();
            await page.waitForFunction(({color}) => [...document.querySelectorAll("[data-gestion-caja] .card")]
                .find(card => card.getClientRects().length)
                && getComputedStyle([...document.querySelectorAll("[data-gestion-caja] .card")]
                    .find(card => card.getClientRects().length)).backgroundColor !== color, {color: antes});
        }
        for (const width of [320, 390, 768, 950, 1366, 1920]) {
            await page.setViewportSize({width, height: width === 950 ? 510 : 940});
            const fuera = await page.locator("[data-gestion-caja]").evaluate(raiz => {
                if (document.documentElement.scrollWidth > innerWidth) return true;
                return [...raiz.querySelectorAll("input, textarea, button, a")].some(el => {
                    const r = el.getBoundingClientRect();
                    return el.getClientRects().length && (r.left < 0 || r.right > innerWidth + 1);
                });
            });
            assert.equal(fuera, false, `${width}px · oscuro=${oscuro}`);
            if (guardar && (width === 390 || width === 1366)) {
                await page.screenshot({path: join(guardar, `caja-${width}-${oscuro}.png`), fullPage: true});
            }
        }
    }
    await page.locator("#dark-mode-toggle").click();
}

try {
    await iniciarDjango();
    navegador = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    console.log(`Chromium ${navegador.version()} · Django real · SQLite temporal`);
    const gestion = await (await contexto()).newPage();
    const otraCaja = await (await contexto()).newPage();
    const pos = await (await contexto()).newPage();
    await entrar(gestion, admin, "/caja/");
    await entrar(otraCaja, admin, "/caja/");
    await entrar(pos, vendedor, "/pos/");
    const cuenta = await gestion.locator("[data-gestion-caja]").getAttribute("data-cuenta");
    const apertura = observar(gestion, /\/caja\/abrir\/$/);
    const movimientos = observar(gestion, /\/caja\/\d+\/movimientos\/$/);
    const cierres = observar(gestion, /\/caja\/\d+\/cerrar\/$/);
    const ventas = observar(pos, /\/pos\/registrar-venta\/$/);
    const pendiente = operacion => leerIntento(gestion,
        claveCaja + cuenta + "." + operacion);

    let primerCierre;
    await prueba("apertura cero, doble clic, respuesta perdida, recarga y aislamiento por cuenta", async () => {
        await esperarEstado(gestion, false);
        assert.equal(await pos.locator("#pos-registrar").isDisabled(), true);
        assert.equal(await pos.getByRole("link", {name: "Abrir caja", exact: true}).isVisible(), true);
        assert.equal(await peticionWeb(pos, "get", origen + "/pos/estado-caja/").then(r => r.json()).then(r => r.abierta), false);
        assert.equal((await peticionWeb(pos, "get", origen + "/caja/")).status(), 200);
        const abrir = btn(gestion, "Abrir caja");
        await abrir.click();
        const dialogo = gestion.getByRole("dialog", {name: "Abrir caja"});
        assert.equal(await gestion.locator(":focus").getAttribute("id"), "caja-inicial");
        for (const importe of ["-1", "1,5", "1000000000000"]) {
            await el(gestion, "inicial").fill(importe);
            assert.equal(await el(gestion, "inicial").inputValue(), "");
        }
        await el(gestion, "inicial").fill("0");
        await dialogo.getByRole("button", {name: "Cancelar"}).click();
        assert.equal(await abrir.evaluate(n => n === document.activeElement), true);
        assert.equal(await el(gestion, "inicial").inputValue(), "0");
        assert.equal(apertura.length, 0);
        await perderTrasGuardar(gestion, rutaAbrir);
        await abrir.evaluate(boton => { boton.click(); boton.click(); });
        await confirmarApertura(gestion);
        await texto(el(gestion, "error"), /Resultado sin confirmar/);
        const intento = await pendiente("apertura");
        assert.equal(apertura.length, 1);
        assert.deepEqual(apertura[0], {clave: intento.clave, cuerpo: intento.cuerpo});
        await gestion.reload();
        await btn(gestion, "Reintentar").waitFor();
        assert.equal(apertura.length, 1);
        assert.equal((await entrar(gestion, "pos-administrador-b", "/caja/")).status(), 200);
        await esperarEstado(gestion, false);
        assert.equal(await btn(gestion, "Reintentar").count(), 0);
        assert.equal(await pendiente("apertura"), null);
        const cifrado = await gestion.evaluate(clave => localStorage.getItem(clave),
            `stockex.recuperacion.v1.stockex.caja.pendiente.v1.${cuenta}.apertura`);
        assert.ok(cifrado && !cifrado.includes(intento.clave) && !cifrado.includes(intento.cuerpo));
        await entrar(gestion, admin, "/caja/");
        await btn(gestion, "Reintentar").waitFor();
        assert.deepEqual(await pendiente("apertura"), intento);

        await otraCaja.reload();
        await revisar(otraCaja, 0);
        await confirmarCierre(otraCaja);
        await comprobante(otraCaja);
        await texto(otraCaja.locator("main"), "Caja cuadrada");
        primerCierre = new URL(otraCaja.url()).pathname;


        const repetida = await postUI(gestion, /\/caja\/abrir\/$/, () => btn(gestion, "Reintentar").click());
        assert.equal(repetida.status(), 200);
        assert.deepEqual(apertura[1], apertura[0]);
        await esperarEstado(gestion, false);
        assert.equal(await pendiente("apertura"), null);
        assert.equal(await btn(gestion, "Abrir caja").isEnabled(), true);
        await abrirCaja(gestion, "1.000");
        await esperarEstado(gestion, true);
        await texto(el(gestion, "mensaje"), /¡Caja abierta exitosamente!/);
        await gestion.getByRole("link", {name: "Ir al punto de venta"}).waitFor();
    });

    await prueba("ingreso con 503, retiro confirmado con respuesta perdida y texto escapado", async () => {
        await btn(gestion, "Ingresar dinero").click();
        await el(gestion, "importe").fill("200");
        await el(gestion, "motivo").fill("Fondo extra");
        await gestion.context().route(rutaMov, route => route.fulfill({status: 503, json: {error: "base_ocupada"}}), {times: 1});
        await registrarMovimiento(gestion);
        await btn(gestion, "Reintentar").waitFor();
        assert.equal(await btn(gestion, "Ingresar dinero").isDisabled(), true);
        await btn(gestion, "Reintentar").click();
        await texto(el(gestion, "mensaje"), "Ingreso registrado correctamente");
        assert.deepEqual(movimientos[1], movimientos[0]);
        await texto(await detalleCaja(gestion, "Ingresos y retiros"), "Ingresos (1)");
        await btn(gestion, "Retirar dinero").click();
        await el(gestion, "importe").fill("50");
        await el(gestion, "motivo").fill("<b data-prueba-caja>Retiro</b>");
        await perderTrasGuardar(gestion, rutaMov);
        await registrarMovimiento(gestion);
        await texto(el(gestion, "error"), /Resultado sin confirmar/);
        await gestion.reload();
        await btn(gestion, "Reintentar").click();
        await texto(el(gestion, "mensaje"), /Retiro registrado correctamente/);
        assert.deepEqual(movimientos[3], movimientos[2]);
        await detalleCaja(gestion, "Movimientos de caja");
        const movimientosUrl = await gestion.getByRole("link", {name: "Ver movimientos"}).getAttribute("href");
        await gestion.goto(new URL(movimientosUrl, origen).href);
        await texto(gestion.locator("main"), "<b data-prueba-caja>Retiro</b>");
        assert.equal(await gestion.locator("[data-prueba-caja]").count(), 0);
        await gestion.getByRole("link", {name: "Caja actual"}).click();
        await esperarEstado(gestion, true);
    });

    await entrar(pos, admin, "/pos/");
    const posAntesDeCerrar = await pos.context().newPage();
    await prueba("POS refresca con un GET mínimo, sin consultas de caja durante la edición", async () => {
        const consultas = [];
        pos.on("request", request => {
            if (request.url().endsWith("/pos/estado-caja/")) consultas.push(request.method());
        });
        const consulta = pos.waitForResponse(r => r.url().endsWith("/pos/estado-caja/") && r.status() === 200);
        await pos.locator("#pos-actualizar-caja").click();
        const estadoPOS = await (await consulta).json();
        assert.equal(estadoPOS.abierta, true);
        assert(Number.isSafeInteger(estadoPOS.sesion_caja_id));
        const detallada = pos.locator('label[for="pos-modo-detallada"]');
        await detallada.click();
        await pos.getByText(/^Catálogo listo ·/).waitFor();
        await pos.locator("[data-consulta]").fill("000019");
        await pos.getByRole("option").filter({hasText: "Agua con gas"}).click();
        await pos.locator("#pos-lineas input[data-cantidad]").fill("2");
        assert.deepEqual(consultas, ["GET"]);
        await pos.locator('label[for="pos-modo-rapida"]').click();
        // Conserva la vista obsoleta para comprobar el rechazo autorizado del servidor.
        await posAntesDeCerrar.route("**/pos/resumen-caja/", route => route.abort());
        await entrar(posAntesDeCerrar, admin, "/pos/", true, false);
        await pos.locator("#pos-monto").fill("1000");
        await perderTrasGuardar(pos, rutaVenta);
        await pos.locator("#pos-registrar").click();
        await pos.locator("#pos-confirmar").click();
        await texto(pos.locator("#pos-error"), /No se pudo verificar/);
        assert.equal(await posAntesDeCerrar.locator("#pos-registrar").isEnabled(), true);
    });

    await prueba("cierre explícito, reconfirmación con nueva huella y recuperación tras cerrar", async () => {
        await el(gestion, "actualizar").click();
        await texto(el(gestion, "resumen"), "$2.150");
        await verificarAnchos(gestion, process.env.CAJA_CAPTURAS);
        await revisar(gestion, 2151);
        assert.equal(await el(gestion, "observaciones-cierre").evaluate(c => c.validity.valueMissing), true);
        assert.equal(await dialogoCierre(gestion).isVisible(), false);
        await texto(el(gestion, "diferencia").locator(".."), /Sobra dinero/);
        await revisar(gestion, 2150, "Conteo de turno");
        await dialogoCierre(gestion).waitFor();
        assert.equal(await gestion.locator(":focus").getAttribute("id"), "caja-volver");
        assert.equal(cierres.length, 0);
        await gestion.keyboard.press("Escape");
        await dialogoCierre(gestion).waitFor({state: "hidden"});
        await btn(gestion, "Revisar cierre").click();
        await otraCaja.goto(origen + "/caja/");
        const {sesion} = await peticionWeb(otraCaja, "get", origen + "/caja/activa/").then(r => r.json());
        assert.equal((await escribir(otraCaja, `/caja/${sesion.id}/movimientos/`, {
            tipo: "ingreso", importe: 100, motivo: "Cambio durante la conciliación",
        })).status(), 201);
        const rechazo = await postUI(gestion, /\/caja\/\d+\/cerrar\/$/, () => confirmarCierre(gestion));
        assert.equal(rechazo.status(), 409);
        assert.equal((await rechazo.json()).error, "resumen_cambiado");
        await texto(el(gestion, "cambios"), /Efectivo esperado pasó de .* a /);
        await texto(el(gestion, "diferencia").locator(".."), /Falta dinero/);
        assert.equal(await el(gestion, "contado").inputValue(), "2.150");
        assert.equal(await el(gestion, "observaciones-cierre").inputValue(), "Conteo de turno");
        assert.equal(cierres.length, 1);
        assert.equal(await dialogoCierre(gestion).isVisible(), false);
        await btn(gestion, "Revisar cierre").click();
        await perderTrasGuardar(gestion, rutaCerrar);
        await confirmarCierre(gestion);
        await texto(el(gestion, "error"), /Resultado sin confirmar/);
        assert.notEqual(JSON.parse(cierres[0].cuerpo).huella, JSON.parse(cierres[1].cuerpo).huella);
        await gestion.reload();
        await esperarEstado(gestion, false);
        await btn(gestion, "Reintentar").click();
        await comprobante(gestion);
        await texto(gestion.locator("main"), "Faltante");
        assert.deepEqual(cierres[2], cierres[1]);
        assert.equal(await pendiente("cierre"), null);
        await gestion.getByRole("link", {name: "Ver movimientos"}).click();
        await texto(gestion.locator("main"), "Cambio durante la conciliación");
    });

    await prueba("venta pendiente recuperable con caja cerrada y venta nueva rechazada conserva el borrador", async () => {
        await pos.reload();
        await texto(pos.locator("main"), "Caja cerrada");
        await pos.getByRole("button", {name: "Reintentar registro"}).click();
        await texto(pos.locator("#pos-estado").locator(".."), /Venta recuperada/);
        assert.deepEqual(ventas[1], ventas[0]);
        await posAntesDeCerrar.locator("#pos-monto").fill("620");
        const r = await postUI(posAntesDeCerrar, /\/pos\/registrar-venta\/$/, () => confirmarVenta(posAntesDeCerrar));
        assert.equal(r.status(), 409);
        assert.equal((await r.json()).error, "caja_no_abierta");
        await texto(posAntesDeCerrar.locator("main"), "Caja cerrada");
        assert.equal(await posAntesDeCerrar.locator("#pos-monto").inputValue(), "620");
        assert.equal(await posAntesDeCerrar.locator("#pos-registrar").isDisabled(), true);
        assert.equal(await posAntesDeCerrar.evaluate(() =>
            Object.keys(localStorage).some(k => k.startsWith("stockex.recuperacion.v1.stockex.pos.pendiente."))), false);
    });

    await prueba("respuesta incompleta, CSRF y sesión vencida mantienen el intento exacto", async () => {
        await gestion.goto(origen + "/caja/");
        await abrirCaja(gestion, 300);
        await esperarEstado(gestion, true);
        await btn(gestion, "Ingresar dinero").click();
        await el(gestion, "importe").fill("30");
        await el(gestion, "motivo").fill("Validación de sesión");
        await gestion.context().route(rutaMov, route => route.fulfill({status: 200, json: {id: 2}}), {times: 1});
        await registrarMovimiento(gestion);
        await texto(el(gestion, "error"), /Resultado sin confirmar/);
        const original = await pendiente("ingreso");
        await gestion.context().route(rutaMov, route => route.continue({
            headers: {...route.request().headers(), "x-csrftoken": "invalido"},
        }), {times: 1});
        const csrfRechazado = await postUI(gestion, /\/caja\/\d+\/movimientos\/$/, () => btn(gestion, "Reintentar").click());
        assert.equal(csrfRechazado.status(), 403);
        await texto(el(gestion, "error"), /misma cuenta/);
        await gestion.context().clearCookies({name: "sessionid"});
        await btn(gestion, "Reintentar").click();
        await texto(el(gestion, "error"), /misma cuenta/);
        assert.deepEqual(await pendiente("ingreso"), original);
        await entrar(gestion, admin, "/caja/");
        await btn(gestion, "Reintentar").click();
        await texto(el(gestion, "mensaje"), "Ingreso registrado correctamente");
        assert.deepEqual(movimientos.slice(-4), Array(4).fill({clave: original.clave, cuerpo: original.cuerpo}));
    });

    await prueba("cierre sobrante y consultas nativas sin JavaScript", async () => {
        await revisar(gestion, 340, "Sobrante contado");
        await confirmarCierre(gestion);
        await comprobante(gestion);
        await texto(gestion.locator("main"), "Sobrante");
        const sinJs = await (await contexto({javaScriptEnabled: false})).newPage();
        await entrar(sinJs, admin, "/caja/", false);
        assert.equal(await btn(sinJs, "Abrir caja").isDisabled(), true);
        await texto(sinJs.locator("main"), /Habilita JavaScript/);
        await sinJs.getByRole("link", {name: "Historial de cierres"}).press("Enter");
        await sinJs.waitForURL(/\/caja\/historial\/$/);
        const clasificacion = sinJs.getByLabel("Clasificación");
        await clasificacion.press("Home");
        await clasificacion.press("ArrowDown");
        await clasificacion.press("ArrowDown");
        assert.equal(await clasificacion.inputValue(), "faltante");
        await btn(sinJs, "Filtrar").press("Enter");
        await sinJs.waitForURL(/clasificacion=faltante/);
        assert.equal(await sinJs.locator("tbody tr").count(), 1);
        await sinJs.locator("tbody a").press("Enter");
        await sinJs.waitForURL(/\/caja\/historial\/\d+\/$/);
        await texto(sinJs.locator("main"), "Faltante");
        await sinJs.getByRole("link", {name: "Ver movimientos"}).press("Enter");
        await sinJs.waitForURL(/\/caja\/\d+\/movimientos\/listado\/$/);
        await texto(sinJs.locator("main"), "Cambio durante la conciliación");
    });

    await prueba("conflicto de clave exige conciliación y la diferencia conserva el entero exacto", async () => {
        await gestion.goto(origen + "/caja/");
        await abrirCaja(gestion, 0);
        await esperarEstado(gestion, true);
        await btn(gestion, "Retirar dinero").click();
        await el(gestion, "importe").fill("2");
        await el(gestion, "motivo").fill("Revisión de efectivo");
        await gestion.context().route(rutaMov, async route => {
            const datos = {...route.request().postDataJSON(), importe: 1};
            assert.equal((await route.fetch({postData: JSON.stringify(datos)})).status(), 201);
            await route.continue();
        }, {times: 1});
        await registrarMovimiento(gestion);
        await texto(el(gestion, "pendientes"), /Clave en conflicto/);
        assert.equal(await btn(gestion, "Reintentar").count(), 0);
        assert.equal((await pendiente("retiro")).conflicto, true);
        await gestion.reload();
        await texto(el(gestion, "pendientes"), /Clave en conflicto/);
        await btn(gestion, "Resolver tras revisar").click();
        await btn(gestion, "Confirmar revisión").click();
        await el(gestion, "pendientes").waitFor({state: "hidden"});
        assert.equal(await pendiente("retiro"), null);
        await btn(gestion, "Cerrar caja").click();
        await el(gestion, "contado").fill("9007199254740991");
        await texto(el(gestion, "diferencia").locator(".."), /9\.007\.199\.254\.740\.992/);
        await gestion.keyboard.press("Escape");
    });

    await prueba("un abono aparece en Caja y obliga a reconfirmar sin duplicar la venta fiada", async () => {
        const respuesta = await peticionWeb(gestion, "get", origen + "/fiados/clientes/?q=sintético");
        const {clientes: [deudor]} = await respuesta.json();
        const venta = await escribir(gestion, "/pos/registrar-venta/", {
            modalidad: "rapida", metodo_pago: "credito", monto: 500, cliente_id: deudor.id,
        });
        assert.equal(venta.status(), 201);
        const {cuenta_id: deuda} = await venta.json();
        await el(gestion, "actualizar").click();
        await texto(await detalleCaja(gestion, "Detalle de ventas y cobros"), /Fiados \$500/);
        await revisar(gestion, 119, "Conteo verificado");
        const abono = await escribir(gestion, `/fiados/cuentas/${deuda}/abonar/`, {
            importe: 120, metodo_pago: "efectivo",
        });
        assert.equal(abono.status(), 201);
        const rechazo = await postUI(gestion, /\/caja\/\d+\/cerrar\/$/, () => confirmarCierre(gestion));
        assert.equal((await rechazo.json()).error, "resumen_cambiado");
        await texto(el(gestion, "cambios"), /Abonos recibidos pasó de \$0 a \$120/);
        await texto(el(gestion, "diferencia").locator(".."), /caja está cuadrada/);
        await btn(gestion, "Revisar cierre").click();
        await confirmarCierre(gestion);
        await comprobante(gestion);
        await texto(gestion.locator("main"), /Abonos \$120/);
        await texto(gestion.locator("main"), "1 venta vigente");
    });

    const rutaAbono = "**/fiados/cuentas/*/abonar/";
    const abonos = observar(otraCaja, /\/fiados\/cuentas\/\d+\/abonar\/$/);
    const fiadosPos = observar(gestion, /\/pos\/registrar-venta\/$/);
    const posCampo = nombre => gestion.locator("#pos-" + nombre);
    const elegirFiado = () => gestion.locator('label[for="pos-credito"]').click();
    let idCuenta, idCliente, rutaCuenta;

    async function cambiarCliente(page, activo) {
        const url = origen + `/clientes/${idCliente}/editar/`;
        const respuesta = await peticionWeb(page, "post", url, {
            form: {nombre: "Cliente <em>Alta fiado</em>", limite_credito: "1200", activo: activo ? "on" : ""},
            headers: {"X-CSRFToken": await csrf(page)}, maxRedirects: 0,
        });
        assert.equal(respuesta.status(), 302);
    }

    async function abrirParaFiados() {
        await gestion.goto(origen + "/caja/");
        await abrirCaja(gestion, 0);
        await esperarEstado(gestion, true);
        await gestion.goto(origen + "/pos/");
        await elegirFiado();
    }

    await prueba("fiado rápido con clientes homónimos, búsqueda fuera de orden y alta que conserva el borrador", async () => {
        await pos.goto(origen + "/pos/");
        assert.equal(await pos.locator("#pos-credito").count(), 1);
        await abrirParaFiados();
        await posCampo("monto").fill("1000");
        const modoFiado = gestion.locator('label[for="pos-credito"]');
        await gestion.locator('label[for="pos-efectivo"]').click();
        await modoFiado.click();
        const consulta = posCampo("cliente-buscar");
        let soltarVieja, terminoVieja, iniciarVieja;
        const emitida = new Promise(resolve => { iniciarVieja = resolve; });
        const vieja = new Promise(resolve => { soltarVieja = resolve; });
        const viejaTerminada = new Promise(resolve => { terminoVieja = resolve; });
        const busquedaAnterior = url => url.pathname === "/fiados/clientes/" && url.searchParams.get("q") === "anterior";
        await gestion.context().route(busquedaAnterior, async route => {
            iniciarVieja();
            await vieja;
            await route.fulfill({json: {clientes: [{id: 901, nombre: "Resultado anterior", rut: null}]}}).catch(() => {});
            terminoVieja();
        }, {times: 1});
        await consulta.fill("anterior");
        await emitida;
        await consulta.fill("Coincidente");
        const opciones = gestion.getByRole("option");
        await opciones.first().waitFor();
        assert.equal(await opciones.count(), 2);
        soltarVieja();
        await viejaTerminada;
        assert.equal(await gestion.getByText("Resultado anterior").count(), 0);
        assert.equal(await opciones.count(), 2);
        assert.equal(await gestion.locator("#pos-clientes em").count(), 0);
        await consulta.press("ArrowDown");
        await consulta.press("ArrowDown");
        const segunda = await opciones.nth(1).textContent();
        await consulta.press("Enter");
        assert.equal(await posCampo("cliente-nombre").textContent(), segunda.replace(/ · (Exacta|Parcial|Aproximada)$/, ""));
        await btn(gestion, "Quitar cliente").click();
        await btn(gestion, "Crear cliente").click();
        await gestion.locator("#alta-nombre").fill("Cliente <em>Alta fiado</em>");
        await gestion.locator("#alta-limite").fill("1200");
        const altas = observar(gestion, /\/clientes\/crear\/$/);
        const respuesta = await postUI(gestion, /\/clientes\/crear\/$/, () =>
            btn(gestion, "Crear y seleccionar").evaluate(boton => { boton.click(); boton.click(); }));
        assert.equal(respuesta.status(), 201);
        idCliente = (await respuesta.json()).id;
        await texto(posCampo("cliente-nombre").locator(".."), /Alta fiado.*#/);
        assert.equal(altas.length, 1);
        assert.equal(await posCampo("monto").inputValue(), "1.000");
        assert.equal(await posCampo("caja").isVisible(), false);
        assert.equal(await posCampo("cliente-nombre").locator("em").count(), 0);

        await posCampo("fiado-vencimiento").fill("2024-01-01");
        await posCampo("fiado-notas").fill("Vale del turno");
        await posCampo("registrar").click();
        const dialogo = gestion.getByRole("dialog", {name: "Confirmar venta"});
        await texto(dialogo, /Saldo proyectado \$1\.000/);
        await texto(dialogo, "No se recibe dinero en esta operación.");
        assert.equal(fiadosPos.length, 0);
        await gestion.context().route(rutaVenta, async route => {
            const registrada = await route.fetch();
            idCuenta = (await registrada.json()).cuenta_id;
            assert.equal(registrada.status(), 201);
            await route.abort("failed");
        }, {times: 1});
        await btn(gestion, "Confirmar venta").click();
        await texto(posCampo("error"), /No se pudo verificar/);
        assert.equal(JSON.parse(fiadosPos[0].cuerpo).cliente_id, idCliente);
        rutaCuenta = `/fiados/gestion/cuentas/${idCuenta}/`;
    });

    await prueba("abono parcial y pago total sobre deuda vencida, con borrador y respuesta recuperable", async () => {
        await otraCaja.goto(origen + rutaCuenta);
        assert.match(await otraCaja.locator("#fiados-datos").innerText(), /Pendiente\s*·\s*Vencida/);
        await cambiarCliente(otraCaja, false);
        const inactivo = await peticionWeb(otraCaja, "get", origen + "/fiados/clientes/?q=Alta%20fiado");
        assert.deepEqual((await inactivo.json()).clientes, []);
        await btn(otraCaja, "Registrar abono").click();
        await otraCaja.locator("#abono-importe").fill("1001");
        await btn(otraCaja, "Revisar abono").click();
        await texto(otraCaja.locator("#abono-importe-error-campo"), /no puede superar el saldo pendiente/);
        assert.equal(abonos.length, 0);
        await otraCaja.locator("#abono-importe").fill("350");
        await otraCaja.getByText("Referencia y observaciones opcionales").click();
        await otraCaja.locator("#abono-referencia").fill("<img src=x>");
        await otraCaja.locator("#abono-observaciones").fill("<script>x</script>");
        await btn(otraCaja, "Revisar abono").click();
        await texto(otraCaja.locator("#abono-saldo-revision"), "$650");
        await btn(otraCaja, "Confirmar abono").evaluate(boton => { boton.click(); boton.click(); });
        await texto(otraCaja.locator("#abono-estado"), "Abono confirmado.");
        await texto(otraCaja.locator("#fiados-pagos"), "<img src=x>");
        assert.equal(abonos.length, 1);
        assert.equal(await otraCaja.locator("#fiados-pagos img, #fiados-pagos script").count(), 0);
        await btn(otraCaja, "Registrar abono").click();
        await btn(otraCaja, "Pagar saldo completo").click();
        assert.equal(await otraCaja.locator("#abono-importe").inputValue(), "650");
        assert.equal(abonos.length, 1);
        await otraCaja.locator("#abono-metodo").selectOption("transferencia");
        await btn(otraCaja, "Revisar abono").click();
        await perderTrasGuardar(otraCaja, rutaAbono);
        await btn(otraCaja, "Confirmar abono").click();
        await texto(otraCaja.locator("#abono-error"), /Abono sin confirmar/);
        assert.equal(abonos.length, 2);
        await entrar(otraCaja, "pos-administrador-b", rutaCuenta);
        assert.equal(await btn(otraCaja, "Reintentar abono pendiente").isVisible(), false);
        await entrar(otraCaja, admin, rutaCuenta);

        const controlCaja = await (await contexto()).newPage();
        await entrar(controlCaja, admin, "/caja/");
        await texto(await detalleCaja(controlCaja, "Abonos recibidos"), "$1.000");
        await texto(el(controlCaja, "resumen"), /^1 venta vigente/);
        await revisar(controlCaja, 350);
        await confirmarCierre(controlCaja);
        await comprobante(controlCaja);
        await texto(controlCaja.locator("main"), "Caja cuadrada");
        await otraCaja.reload();
        await texto(otraCaja.locator("#fiados-datos"), /Caja cerrada/);
        await btn(otraCaja, "Reintentar abono pendiente").click();
        await texto(otraCaja.locator("#abono-estado"), /Abono recuperado/);
        assert.deepEqual(abonos[2], abonos[1]);
        assert.equal(await btn(otraCaja, "Registrar abono").isDisabled(), true);
        await gestion.reload();
        await texto(gestion.locator("#pos-estado-caja"), "Caja cerrada");
        await btn(gestion, "Reintentar registro").click();
        await texto(posCampo("estado"), /Venta recuperada/);
        assert.deepEqual(fiadosPos[1], fiadosPos[0]);
    });

    await prueba("fiado detallado, límite excedido y consultas nativas del panel", async () => {
        await cambiarCliente(otraCaja, true);
        await abrirParaFiados();
        await gestion.locator('label[for="pos-modo-detallada"]').click();
        await gestion.getByText(/^Catálogo listo ·/).waitFor();
        await gestion.locator("[data-consulta]").fill("000019");
        await gestion.getByRole("option").filter({hasText: "Agua con gas"}).click();
        await posCampo("cliente-buscar").fill("Alta fiado");
        await gestion.getByRole("option").filter({hasText: "Alta fiado"}).click();
        await gestion.locator("#pos-lineas input[data-cantidad]").fill("1201");
        await texto(posCampo("cliente-saldo"), /supera el límite de crédito/);
        await posCampo("registrar").click();
        assert.equal(await btn(gestion, "Confirmar venta").isVisible(), false);
        await texto(posCampo("error"), /supera el límite de crédito/);
        await gestion.locator("#pos-lineas input[data-cantidad]").fill("10");
        await posCampo("registrar").click();
        await btn(gestion, "Confirmar venta").click();
        await texto(posCampo("estado"), "Venta registrada.");
        await texto(posCampo("venta-metodo"), "Fiado");
        const sinJs = await (await contexto({javaScriptEnabled: false})).newPage();
        await entrar(sinJs, admin, "/fiados/?deuda=1&orden=saldo", false);
        await sinJs.locator("summary").filter({hasText: "Resumen de saldos y abonos"}).click();
        await texto(sinJs.locator("main"), "Abonos del día en Chile");
        await sinJs.getByRole("link", {name: /Alta fiado/}).press("Enter");
        await sinJs.waitForURL(/\/fiados\/gestion\/clientes\//);
        await texto(sinJs.locator("main"), "Historial de abonos");
        const regreso = await sinJs.getByRole("link", {name: "Volver a Fiados"}).getAttribute("href");
        assert.match(regreso, /deuda=1/);
        assert.match(regreso, /orden=saldo/);
    });

    await prueba("CSRF, sesión vencida y refresco fallido tras un abono confirmado", async () => {
        const deuda = (await posCampo("venta-cuenta").textContent()).replace("#", "");
        const url = `/fiados/gestion/cuentas/${deuda}/`;
        await otraCaja.goto(origen + url);
        await btn(otraCaja, "Registrar abono").click();
        await otraCaja.locator("#abono-importe").fill("5");
        await btn(otraCaja, "Revisar abono").click();
        await otraCaja.context().route(rutaAbono, route => route.continue({
            headers: {...route.request().headers(), "x-csrftoken": "invalido"},
        }), {times: 1});
        const csrfRechazado = await postUI(otraCaja, /\/abonar\/$/, () => btn(otraCaja, "Confirmar abono").click());
        assert.equal(csrfRechazado.status(), 403);
        await texto(otraCaja.locator("#abono-error"), /misma cuenta/);
        await otraCaja.context().clearCookies({name: "sessionid"});
        await btn(otraCaja, "Reintentar abono pendiente").click();
        await texto(otraCaja.locator("#abono-error"), /misma cuenta/);
        await entrar(otraCaja, admin, url);
        await otraCaja.context().route("**/*fragmento=abono", route => route.fulfill({status: 503}), {times: 1});
        await btn(otraCaja, "Reintentar abono pendiente").click();
        await texto(otraCaja.locator("#abono-estado"), "Abono confirmado.");
        await texto(otraCaja.locator("#abono-error"), /El abono está confirmado/);
        assert.equal(await btn(otraCaja, "Reintentar abono pendiente").isVisible(), false);
        assert.deepEqual(abonos.at(-1), abonos.at(-2));
        assert.deepEqual(abonos.at(-2), abonos.at(-3));
        await otraCaja.getByRole("link", {name: "Reintentar actualización de saldo e historial"}).click();
        await texto(otraCaja.locator("#fiados-pagos"), "$5");
        assert.equal(await btn(otraCaja, "Registrar abono").isEnabled(), true);
    });

    await prueba("Fiados, abonos y POS en modo claro y oscuro a 390/768/1366/1920 px", async () => {
        for (const ruta of ["/fiados/", rutaCuenta, "/pos/"]) {
            await gestion.setViewportSize({width: 1366, height: 900});
            await gestion.goto(origen + ruta);
            if (ruta === "/pos/") await elegirFiado();
            for (const oscuro of [false, true]) {
                const estaOscuro = await gestion.locator("body").evaluate(body => body.classList.contains("dark-mode"));
                if (estaOscuro !== oscuro) await gestion.locator("#dark-mode-toggle").click();
                for (const width of [320, 390, 768, 950, 1366, 1920]) {
                    await gestion.setViewportSize({width, height: 900});
                    await gestion.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth + 1);
                }
            }
        }
    });

    await prueba("correo de cierre, protección del formulario y conciliación sin JavaScript", async () => {
        const sinJs = await (await contexto({javaScriptEnabled: false, viewport: {width: 390, height: 900}})).newPage();
        const detalle = await entrar(sinJs, admin, primerCierre, false);
        assert.match(detalle.headers()["cache-control"], /no-store/);
        const correo = sinJs.getByRole("region", {name: "Correo de cierre"});
        await texto(correo, "Pendiente");
        const reserva = await procesarCorreo("reservar");
        assert.equal(reserva.status, 200);
        const {id, reserva: token, asunto, html, texto: plano} = await reserva.json();
        assert.match(asunto, new RegExp(`#${primerCierre.split("/").at(-2)} - `));
        assert.match(plano, /Total de abonos: 0 · \$0/);
        const vistaCorreo = await (await contexto()).newPage();
        await vistaCorreo.setContent(html);
        await vistaCorreo.getByText("STOCKEX", {exact: true})
            .or(vistaCorreo.getByRole("img", {name: "STOCKEX", exact: true})).waitFor();
        await texto(vistaCorreo.locator("body"), "Caja cuadrada");
        const recibido = vistaCorreo.getByRole("table", {name: "Abonos y dinero recibido por medio de pago"});
        assert.equal(await recibido.getByRole("row", {name: /^Total recibido/}).count(), 3);
        for (const width of [320, 390, 620]) {
            await vistaCorreo.setViewportSize({width, height: 900});
            assert(await vistaCorreo.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        }
        if (process.env.STOCKEX_EMAIL_SCREENSHOT) {
            await vistaCorreo.screenshot({path: process.env.STOCKEX_EMAIL_SCREENSHOT, fullPage: true});
        }
        await sinJs.reload();
        await texto(correo, "En procesamiento");
        assert.equal((await procesarCorreo("iniciar", {id, reserva: token})).status, 204);
        assert.equal((await procesarCorreo("confirmar", {id, reserva: token, resultado: "proveedor"})).status, 204);
        await sinJs.reload();
        await texto(correo, "Requiere revisión");
        const ruta = await correo.locator("form").getAttribute("action");
        const datos = new URLSearchParams({accion: "conciliar", evidencia: "confirmada"});
        const tipo = {"Content-Type": "application/x-www-form-urlencoded"};
        assert.equal((await peticionWeb(sinJs, "post", origen + ruta, {data: datos.toString(), headers: tipo})).status(), 403);
        await entrar(pos, vendedor, "/pos/");
        const csrfVendedor = (await pos.context().cookies()).find(cookie => cookie.name === "csrftoken");
        const prohibido = await peticionWeb(pos, "post", origen + ruta, {
            data: datos.toString(), headers: {...tipo, "X-CSRFToken": csrfVendedor.value},
        });
        assert.equal(prohibido.status(), 403);
        await correo.getByRole("checkbox").check();
        assert.equal(await correo.getByRole("checkbox").isChecked(), true);
        const confirmarCorreo = btn(sinJs, "Registrar confirmación");
        assert(await confirmarCorreo.evaluate(boton => boton.form.checkValidity()));
        const [aplicada] = await Promise.all([
            sinJs.waitForNavigation({url: origen + primerCierre}),
            confirmarCorreo.press("Enter"),
        ]);
        assert.equal(aplicada.status(), 200);
        await texto(correo, "Enviado");
        assert.equal(await correo.getByRole("button").count(), 0);
        const despues = await peticionWeb(sinJs, "get", origen + primerCierre);
        assert.match(await despues.text(), /Caja cuadrada/);

        const otro = await procesarCorreo("reservar").then(r => r.json());
        assert.equal((await procesarCorreo("confirmar", {id: otro.id, reserva: otro.reserva, resultado: "cuota"})).status, 204);
        const segundoCierre = otro.asunto.match(/#([0-9]+)/)[1];
        await sinJs.goto(origen + `/caja/historial/${segundoCierre}/`);
        await texto(correo, "Fallido");
        await texto(correo, /Cuota de correo agotada/);
        await btn(sinJs, "Programar un reintento").press("Enter");
        await texto(correo, "Pendiente");
    });

    await prueba("jornada de vendedor y recuperación del alta POS con Django real", async () => {
        await gestion.goto(origen + "/caja/");
        const activa = JSON.parse(await el(gestion, "datos-estado").textContent());
        if (activa.abierta) {
            const cierre = await escribir(gestion, `/caja/${activa.id}/cerrar/`, {
                efectivo_contado: Number(activa.esperado), huella: activa.huella,
            });
            assert.equal(cierre.status(), 201);
        }

        const campo = id => pos.locator("#pos-" + id);
        const rutaAlta = "**/pos/clientes/alta/";
        const altas = observar(pos, /\/pos\/clientes\/alta\/$/);
        const capturas = process.env.STOCKEX_CAPTURAS;
        async function verificarPantalla(nombre, selector = "main") {
            for (const oscuro of [false, true]) {
                const tema = await pos.locator("body").evaluate(body => body.classList.contains("dark-mode"));
                if (tema !== oscuro) await pos.locator("#dark-mode-toggle").evaluate(boton => boton.click());
                await pos.waitForFunction(oscuro => document.body.classList.contains("dark-mode") === oscuro, oscuro);
                for (const width of [390, 1366]) {
                    await pos.setViewportSize({width, height: 900});
                    await pos.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth + 1);
                    const rect = await pos.locator(selector).boundingBox();
                    assert(rect && rect.x >= 0 && rect.x + rect.width <= width + 1);
                    if (selector === "#pos-cliente-alta") assert(rect.height < 450);
                    if (capturas && ((oscuro && width === 390) || (!oscuro && width === 1366))) {
                        await pos.screenshot({
                            path: join(capturas, `${nombre}-${width}-${oscuro ? "oscuro" : "claro"}.png`),
                            animations: "disabled",
                        });
                    }
                }
            }
        }

        await entrar(pos, vendedor, "/");
        await texto(pos.locator("main"), "Caja cerrada");
        const avisoInicio = btn(pos, "Cerrar aviso");
        await avisoInicio.waitFor({timeout: 2500}).catch(() => {});
        if (await avisoInicio.isVisible()) await avisoInicio.click();
        await verificarPantalla("inicio-vendedor");
        await pos.getByRole("link", {name: "Abrir caja", exact: true}).click();
        await abrirCaja(pos, "1000");
        await esperarEstado(pos, true);
        await pos.goto(origen + "/pos/");
        await campo("monto").fill("900");
        await campo("registrar").click();
        await pos.locator("#pos-confirmar").click();
        await texto(campo("estado"), "Venta registrada.");
        await pos.locator('label[for="pos-modo-detallada"]').click();
        await pos.getByText(/^Catálogo listo ·/).waitFor();
        await pos.locator("[data-consulta]").fill("000020");
        await pos.getByRole("option").filter({hasText: "Jugo de manzana"}).click();
        await pos.locator("#pos-lineas input[data-cantidad]").fill("2");
        await pos.locator('label[for="pos-credito"]').click();
        await campo("fiado-vencimiento").fill("2030-01-15");
        await campo("fiado-notas").fill("Turno sintético");
        await campo("cliente-buscar").fill("Cliente sintético para fiado");
        await pos.getByRole("option").filter({hasText: "Cliente sintético para fiado"}).waitFor();
        await btn(pos, "Fiado rápido").click();
        await pos.getByRole("button", {name: /Cliente sintético para fiado · Cliente #[0-9]{4,}/}).click();
        await texto(campo("cliente-saldo"), /Sin tope de crédito/);
        await btn(pos, "Quitar cliente").click();

        await btn(pos, "Fiado rápido").click();
        await pos.locator("#alta-nombre").fill("Apodo recuperación sintética");
        await verificarPantalla("fiado-rapido", "#pos-cliente-alta");
        await perderTrasGuardar(pos, rutaAlta);
        await btn(pos, "Crear y seleccionar").click();
        await texto(campo("cliente-alta-error"), /Alta sin confirmar/);
        const cuentaOriginal = await pos.locator("[data-punto-venta]").getAttribute("data-usuario");
        const claveAlta = "stockex.pos.alta-cliente.v1." + cuentaOriginal;
        const almacenada = () => leerIntento(pos, claveAlta);
        const {operacion} = await almacenada();
        assert.deepEqual(altas[0], {clave: operacion.clave, cuerpo: operacion.cuerpo});
        await pos.reload();
        await btn(pos, "Recuperar alta pendiente").waitFor();
        assert.equal(altas.length, 1);
        assert.equal(await pos.locator("#pos-lineas input[data-cantidad]").inputValue(), "2");
        assert.equal(await campo("fiado-notas").inputValue(), "Turno sintético");

        await entrar(pos, "pos-vendedor-b", "/pos/");
        assert.equal(await btn(pos, "Recuperar alta pendiente").count(), 0);
        assert.equal(await campo("monto").inputValue(), "");
        assert.equal(await pos.locator("#pos-lineas input[data-cantidad]").count(), 0);
        await entrar(pos, vendedor, "/pos/");
        await btn(pos, "Recuperar alta pendiente").click();
        const recuperada = await postUI(pos, /\/pos\/clientes\/alta\/$/, () => btn(pos, "Reintentar alta").click());
        assert.equal(recuperada.status(), 200);
        const {id: idCliente} = await recuperada.json();
        await texto(campo("cliente-nombre"), /Apodo recuperación sintética/);
        assert.equal((await almacenada()).operacion, null);
        assert.deepEqual(altas[1], altas[0]);
        const clientes = await peticionWeb(pos, "get", origen + "/fiados/clientes/?q=Apodo%20recuperaci%C3%B3n");
        assert.equal((await clientes.json()).clientes.length, 1);

        await pos.reload();
        await texto(campo("cliente-nombre"), /Apodo recuperación sintética/);
        assert.equal(await campo("fiado-vencimiento").inputValue(), "2030-01-15");
        const ultimasVentas = observar(pos, /\/pos\/registrar-venta\/$/);
        await campo("registrar").click();
        await texto(pos.getByRole("dialog", {name: "Confirmar venta"}), "$3.400");
        assert.equal(ultimasVentas.length, 0);
        await perderTrasGuardar(pos, rutaVenta);
        await btn(pos, "Confirmar venta").click();
        await texto(campo("error"), /No se pudo verificar/);
        await pos.reload();
        await btn(pos, "Reintentar registro").click();
        await texto(campo("estado"), /Venta recuperada/);
        assert.equal(await almacenada(), null);
        assert.deepEqual(ultimasVentas[1], ultimasVentas[0]);
        const cuentas = await peticionWeb(pos, "get", origen + `/fiados/clientes/${idCliente}/cuentas/`);
        const [cuenta, ...otras] = (await cuentas.json()).cuentas;
        assert.equal(otras.length, 0);
        assert.equal(cuenta.monto_total, 3400);

        await btn(pos, "Fiado rápido").click();
        await pos.locator("#alta-nombre").fill("Ficha opcional sintética");
        await pos.getByText("Agregar datos opcionales", {exact: true}).click();
        await pos.locator("#alta-rut").fill("12.345.678-5");
        await pos.locator("#alta-direccion").fill("Dirección sintética");
        await pos.locator("#alta-email").fill("prueba@example.invalid");
        assert.equal(await pos.locator("#alta-limite").count(), 0);
        await btn(pos, "Crear y seleccionar").click();
        await texto(campo("cliente-nombre"), /Ficha opcional sintética.*12345678-5/);

        await pos.goto(origen + `/fiados/gestion/cuentas/${cuenta.id}/`);
        await verificarPantalla("abono-vendedor");
        await btn(pos, "Registrar abono").click();
        await pos.locator("#abono-importe").fill("500");
        await btn(pos, "Revisar abono").click();
        await btn(pos, "Confirmar abono").click();
        await texto(pos.locator("#abono-estado"), "Abono confirmado.");
        await btn(pos, "Registrar abono").click();
        await btn(pos, "Pagar saldo completo").click();
        await pos.locator("#abono-metodo").selectOption("tarjeta");
        await btn(pos, "Revisar abono").click();
        await btn(pos, "Confirmar abono").click();
        await texto(pos.locator("#abono-estado"), "Abono confirmado.");
        await pos.goto(origen + "/caja/");
        await revisar(pos, 2395, "Diferencia sintética");
        await confirmarCierre(pos);
        await exito(pos).waitFor();
        await verificarPantalla("cierre-vendedor", "#caja-exito");
        await aceptarCierre(pos);
        await el(pos, "confirmado").locator("summary").click();
        await el(pos, "confirmado").locator("[data-instantanea-caja]").waitFor();
        assert.equal((await peticionWeb(pos, "get", origen + "/caja/historial/")).status(), 403);
        await pos.goto(origen + "/pos/");
        await texto(campo("estado-caja"), "Caja cerrada");
        assert.equal(await campo("registrar").isDisabled(), true);
    });

    await prueba("dos cajas, supervisión y rechazo de borradores preparados en una sesión anterior", async () => {
        const contextoA = await contexto();
        const contextoB = await contexto();
        const cajaA = await contextoA.newPage();
        const cajaB = await contextoB.newPage();
        await entrar(cajaA, vendedor, "/caja/");
        await entrar(cajaB, "pos-vendedor-b", "/caja/");
        async function abrir(page, importe) {
            await esperarEstado(page, false);
            await abrirCaja(page, importe);
            await esperarEstado(page, true);
            return (await peticionWeb(page, "get", origen + "/pos/estado-caja/").then(r => r.json())).sesion_caja_id;
        }
        const [sa, sb] = await Promise.all([abrir(cajaA, 1100), abrir(cajaB, 2200)]);
        assert.notEqual(sa, sb);
        const posA = await contextoA.newPage();
        const posB = await contextoB.newPage();
        await Promise.all([entrar(posA, vendedor, "/pos/", true, false), entrar(posB, "pos-vendedor-b", "/pos/", true, false)]);
        await posA.route("**/pos/resumen-caja/", route => route.abort());
        await posA.locator("#pos-monto").fill("725");
        await posB.locator("#pos-monto").fill("575");
        const respuestaB = await postUI(posB, /\/pos\/registrar-venta\/$/, () => confirmarVenta(posB));
        assert.equal((await respuestaB.json()).sesion_caja_id, sb);

        const supervisor = await (await contexto()).newPage();
        await entrar(supervisor, admin, "/caja/supervision/");
        await texto(supervisor.locator("main"), vendedor);
        await texto(supervisor.locator("main"), "pos-vendedor-b");
        const detalle = await peticionWeb(supervisor, "get", origen + `/caja/supervision/${sb}/`);
        assert.equal(detalle.status(), 200);
        assert.match(await detalle.text(), /\$2\.775/);
        await supervisor.reload();
        async function comprobarPantalla(page, nombre) {
            for (const oscuro of [false, true]) {
                if ((await page.locator("body").evaluate(b => b.classList.contains("dark-mode"))) !== oscuro) {
                    await page.locator("#dark-mode-toggle").click();
                }
                for (const width of [390, 1366]) {
                    await page.setViewportSize({width, height: 900});
                    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth + 1);
                    const directorio = process.env.STK09B1C_CAPTURAS;
                    if (directorio && ((oscuro && width === 390) || (!oscuro && width === 1366))) {
                        await page.screenshot({path: join(directorio, `${nombre}-${width}.png`), animations: "disabled"});
                    }
                }
            }
        }
        await comprobarPantalla(supervisor, "supervision");
        await comprobarPantalla(cajaB, "mi-caja");
        assert.equal((await peticionWeb(cajaA, "get", origen + `/caja/${sb}/movimientos/listado/`)).status(), 404);
        assert.equal((await peticionWeb(cajaB, "get", origen + `/caja/supervision/${sa}/`)).status(), 403);

        const {clientes: [titular]} = await peticionWeb(cajaB, "get", origen + "/fiados/clientes/?q=sintético").then(r => r.json());
        const deuda = await escribir(cajaB, "/pos/registrar-venta/", {
            modalidad: "rapida", monto: 500, metodo_pago: "credito", cliente_id: titular.id,
        });
        assert.equal(deuda.status(), 201);
        const {cuenta_id: cuentaDeuda} = await deuda.json();
        const abonoA = await contextoA.newPage();
        await entrar(abonoA, vendedor, `/fiados/gestion/cuentas/${cuentaDeuda}/`, true, false);
        await btn(abonoA, "Registrar abono").click();
        await abonoA.locator("#abono-importe").fill("100");
        await btn(abonoA, "Revisar abono").click();
        await texto(abonoA.getByRole("dialog"), new RegExp(`Sesión #${sa}`));

        await cajaA.bringToFront();
        await revisar(cajaA, 1100);
        await confirmarCierre(cajaA);
        await exito(cajaA).waitFor();
        await aceptarCierre(cajaA);
        const siguiente = await abrir(cajaA, 3300);
        assert.notEqual(siguiente, sa);
        const envio = await postUI(posA, /\/pos\/registrar-venta\/$/, () => confirmarVenta(posA));
        assert.equal((await envio.json()).error, "sesion_cambiada");
        assert.equal(await posA.locator("#pos-monto").inputValue(), "725");
        await comprobarPantalla(posA, "pos-sesion-obsoleta");
        const intentos = observar(posA, /\/pos\/registrar-venta\/$/);
        await btn(posA, `Revisar para mi caja #${siguiente}`).click();
        assert.equal(intentos.length, 0);
        const nueva = await postUI(posA, /\/pos\/registrar-venta\/$/, () => confirmarVenta(posA));
        assert.equal((await nueva.json()).sesion_caja_id, siguiente);

        const abonoViejo = await postUI(abonoA, /\/abonar\/$/, () => btn(abonoA, "Confirmar abono").click());
        assert.equal((await abonoViejo.json()).error, "sesion_cambiada");
        assert.equal(await abonoA.locator("#abono-importe").inputValue(), "100");
        await btn(abonoA, "Registrar abono").click();
        await btn(abonoA, "Revisar abono").click();
        await texto(abonoA.getByRole("dialog"), new RegExp(`Sesión #${siguiente}`));
        const abonoNuevo = await postUI(abonoA, /\/abonar\/$/, () => btn(abonoA, "Confirmar abono").click());
        assert.equal((await abonoNuevo.json()).sesion_caja_id, siguiente);
        assert.equal((await peticionWeb(cajaB, "get", origen + "/caja/activa/").then(r => r.json())).resumen.efectivo_esperado, 2775);
        assert.equal((await peticionWeb(cajaA, "get", origen + "/caja/activa/").then(r => r.json())).resumen.efectivo_esperado, 4125);
        await contextoA.close();
        await contextoB.close();
    });

    await prueba("identificación POS, revisión y consolidación de clientes", async () => {
        const semilla = spawnSync(python, ["manage.py", "shell", "-c",
            "from inventario.models import Cliente; "
            + "a, b = Cliente.objects.bulk_create([Cliente(nombre='Márina    Sotre', rut='87.654.321-4', telefono='+56923546789'), "
            + "Cliente(nombre='Marina Soter', rut='87654321-4', limite_credito=1800)]); print(f'{a.pk},{b.pk}')",
        ], {cwd: raiz, env, encoding: "utf8"});
        assert.equal(semilla.status, 0, semilla.stderr);
        const [principal, duplicado] = semilla.stdout.trim().split("\n").at(-1).split(",").map(Number);
        assert.ok(principal && duplicado);
        const id = pk => `Cliente #${String(pk).padStart(4, "0")}`;
        const operador = await contexto();
        const venta = await operador.newPage();
        const gestionClientes = await contexto();
        const ficha = await gestionClientes.newPage();
        const directorio = process.env.STK09B1D_CAPTURAS;

        async function comprobar(page, nombre) {
            await page.waitForLoadState("load");
            for (const oscuro of [false, true]) {
                await page.setViewportSize({width: 1366, height: 900});
                if (await page.locator("body").evaluate(b => b.classList.contains("dark-mode")) !== oscuro) {
                    await page.locator("#dark-mode-toggle").click();
                }
                await page.waitForFunction(oscuro => document.body.classList.contains("dark-mode") === oscuro, oscuro);
                for (const width of [390, 1366]) {
                    await page.setViewportSize({width, height: 900});
                    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth + 1);
                    if (directorio && ((oscuro && width === 390) || (!oscuro && width === 1366))) {
                        const tema = oscuro ? "oscuro" : "claro";
                        await page.screenshot({path: join(directorio, `${nombre}-${width}-${tema}.png`), animations: "disabled"});
                    }
                }
            }
        }

        try {
            await entrar(venta, vendedor, "/pos/");
            assert.equal((await peticionWeb(venta, "get", origen + "/clientes/duplicados/")).status(), 403);
            await venta.locator('label[for="pos-credito"]').click();
            const campo = venta.locator("#pos-cliente-buscar");
            const consultas = [];
            venta.on("request", req => {
                const ruta = new URL(req.url()).pathname;
                if (ruta.startsWith("/fiados/clientes/")) consultas.push(ruta);
            });
            await campo.fill("Mar");
            await campo.fill("MARINA    SOTRE");
            const opciones = venta.getByRole("option");
            await texto(opciones.first(), /Exacta/);
            await texto(opciones.nth(1), /Aproximada/);
            assert.match(await opciones.first().textContent(), new RegExp(id(principal)));
            assert.match(await opciones.nth(1).textContent(), new RegExp(id(duplicado)));
            assert.deepEqual(consultas, ["/fiados/clientes/"]);
            await campo.press("Enter");
            assert.equal(await venta.locator("#pos-cliente-elegido").isVisible(), false);
            await comprobar(venta, "pos-busqueda");
            await opciones.first().click();
            await texto(venta.locator("#pos-cliente-saldo"), /Saldo anterior/);
            assert.deepEqual(consultas, ["/fiados/clientes/", `/fiados/clientes/${principal}/saldo/`]);

            await entrar(ficha, admin, "/clientes/");
            await ficha.getByRole("link", {name: "Posibles duplicados"}).click();
            const par = ficha.locator("article").filter({hasText: id(principal)}).filter({hasText: id(duplicado)});
            await texto(par, "Coincidencia fuerte");
            await comprobar(ficha, "clientes-duplicados");
            await par.getByRole("link", {name: "Revisar fichas"}).click();
            await texto(ficha.locator("main"), /Saldo conjunto/);
            await comprobar(ficha, "clientes-comparar");
            await ficha.getByLabel("Límite de crédito aplicable").selectOption("1800");
            await ficha.getByLabel("Motivo de la consolidación").fill("Verificación sintética");
            await ficha.getByRole("checkbox", {name: /Confirmo que las fichas/}).check();
            const [confirmada] = await Promise.all([
                ficha.waitForNavigation({url: origen + `/clientes/${principal}/`}),
                btn(ficha, "Consolidar fichas").click(),
            ]);
            assert.equal(confirmada.status(), 200);
            await texto(ficha.locator("main"), "Fichas vinculadas");
            await ficha.getByRole("link", {name: new RegExp(id(duplicado))}).click();
            await texto(ficha.locator(".alert-info"), /Ficha de solo lectura vinculada/);
            await comprobar(ficha, "clientes-ficha-vinculada");

            await venta.locator("#pos-quitar-cliente").click();
            await campo.fill(id(duplicado));
            await texto(opciones.first(), new RegExp(id(principal)));
            assert.equal(await opciones.count(), 1);
            await opciones.first().click();
            await venta.locator("#pos-monto").fill("350");
            await venta.locator("#pos-registrar").click();
            const respuesta = await postUI(venta, /\/pos\/registrar-venta\/$/, () => btn(venta, "Confirmar venta").click());
            assert.equal(respuesta.status(), 201);
            assert.equal((await respuesta.json()).cliente_id, principal);
        } finally {
            await operador.close();
            await gestionClientes.close();
        }
    });

    assert.deepEqual(errores, []);
} catch (error) {
    const log = await readFile(join(temporal, "django.log"), "utf8").catch(() => "");
    if (log) console.error(log.split("\n").slice(-20).join("\n"));
    throw error;
} finally {
    await navegador?.close();
    if (django?.exitCode === null && django.signalCode === null) {
        django.kill();
        await new Promise(resolve => django.once("exit", resolve));
    }
    await rm(temporal, {recursive: true, force: true});
}

async function confirmarVenta(pagina) {
    await pagina.locator("#pos-registrar").click();
    await pagina.locator("#pos-confirmar").click();
}
