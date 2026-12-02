import {peticionWeb, respuestaWeb} from "./transporte-web.mjs";
import assert from "node:assert/strict";
import {randomBytes} from "node:crypto";
import {spawn, spawnSync} from "node:child_process";
import {mkdir, mkdtemp, readFile, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const raiz = fileURLToPath(new URL("../../", import.meta.url));
const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const python = process.env.PYTHON || "python";
const temporal = await mkdtemp(join(tmpdir(), "stockex-sesiones-"));
const env = {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    SECRET_KEY: randomBytes(48).toString("hex"),
    DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3"),
    LIMPIEZA_DATOS_PRUEBA_HABILITADA: "true", CIERRE_CORREO_HABILITADO: "false"};
const verificar = "**/sesion/vigente/";
const meta = 'meta[name="csrf-token"]';
const password = "Prueba-local-STK04B!";
let navegador, django, origen;
const registro = [];
const capturas = process.env.STOCKEX_CAPTURAS;

async function captura(tab, nombre) {
    if (!capturas) return;
    await mkdir(capturas, {recursive: true});
    await tab.screenshot({path: join(capturas, `${nombre}.png`), animations: "disabled"});
}

function gestionar(...args) {
    const resultado = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env, encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.stderr || resultado.stdout);
    return resultado.stdout.trim().split("\n").at(-1);
}
const bd = codigo => gestionar("shell", "-c", codigo);
const estado = () => bd("import json; from tests.browser.sesiones_stk10c_django import instantanea; print(json.dumps(instantanea()))");

async function iniciar() {
    gestionar("migrate", "--noinput", "--verbosity", "0");
    bd("from tests.browser.sesiones_stk10c_django import preparar_escenarios; preparar_escenarios(" + JSON.stringify(temporal) + ")");
    const puerto = createServer();
    await new Promise(resolve => puerto.listen(0, "127.0.0.1", resolve));
    const direccion = "127.0.0.1:" + puerto.address().port;
    await new Promise(resolve => puerto.close(resolve));
    origen = "http://" + direccion;
    django = spawn(python, ["manage.py", "runserver", "--noreload", direccion], {cwd: raiz, env});
    django.stderr.on("data", datos => registro.push(datos.toString()));
    for (let intento = 0; intento < 100; intento++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Django no inició");
}

async function entrar(tab, username) {
    try {
        await tab.goto(origen + "/login/");
    } catch (error) {
        if (!String(error).includes("net::ERR_ABORTED")) throw error;
        await tab.waitForURL(url => url.pathname === "/login/");
        await tab.reload();
    }
    await tab.locator("#id_username").fill(username);
    await tab.locator("#id_password").fill(password);
    await Promise.all([tab.waitForURL(url => url.pathname !== "/login/"),
        tab.locator("form button[type=submit]").click()]);
}

async function salir(tab) {
    await tab.goto(origen + "/");
    const respuesta = await peticionWeb(tab, "post", origen + "/logout/", {
        headers: {"X-CSRFToken": await tab.locator(meta).getAttribute("content")}, maxRedirects: 0,
    });
    assert.equal(respuesta.status(), 302);
    await tab.waitForURL(url => url.pathname === "/login/");
}

async function preparar(tab, caso, cuenta) {
    const documento = await tab.goto(origen + caso.vista);
    assert.equal(documento.status(), 200, caso.nombre);
    const datos = {...caso.datos};
    for (const nombre of caso.campos || []) {
        datos[nombre] = await tab.locator(`main [name="${nombre}"]`).first().inputValue();
    }
    return {...caso, datos, cuenta: String(cuenta), token: await tab.locator(meta).getAttribute("content")};
}

async function enviar(tab, caso) {
    return tab.evaluate(async ({destino, datos, clave, cuenta, token, excel}) => {
        const headers = {"X-CSRFToken": token};
        let body;
        if (clave) {
            Object.assign(headers, {
                "Content-Type": "application/json", "Idempotency-Key": clave, "X-Stockex-Account": cuenta,
            });
            body = JSON.stringify(datos);
        } else {
            body = new FormData();
            for (const [nombre, dato] of Object.entries(datos)) body.set(nombre, dato);
            if (excel) body.set("archivo", new File([Uint8Array.from(excel)], "sintetico.xlsx"));
        }
        const respuesta = await fetch(destino, {method: "POST", body, headers, redirect: "manual"});
        const json = respuesta.headers.get("Content-Type")?.includes("application/json");
        return {estado: respuesta.status, datos: json ? await respuesta.json() : null};
    }, caso);
}

const cambioVisibilidad = (tab, hidden) => tab.evaluate(valor => {
    Object.defineProperty(document, "hidden", {value: valor, configurable: true});
    document.dispatchEvent(new Event("visibilitychange"));
}, hidden);

const intentarSalida = tab => tab.evaluate(async () => {
    const respuesta = await fetch("/logout/", {method: "POST", headers: {
        "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
    }});
    return [respuesta.status, (await respuesta.json()).codigo];
});

async function verificarMarca(tab, estadoSesion) {
    const resultado = await tab.evaluate(async () => {
        const leer = ruta => fetch(ruta, {cache: "reload"});
        const manifiesto = await leer(document.querySelector('link[rel="manifest"]').href);
        const iconos = (await manifiesto.json()).icons;
        const rutas = [
            ...iconos.map(icono => icono.src),
            ...Array.from(document.querySelectorAll('link[rel="icon"], link[rel="apple-touch-icon"]'), n => n.href),
        ];
        const png = await Promise.all(rutas.map(async ruta => {
            const respuesta = await leer(ruta);
            return [respuesta.status, respuesta.headers.get("Content-Type")];
        }));
        // Playwright trata /favicon.ico sin consulta como una petición interna del navegador.
        const favicon = await leer("/favicon.ico?prueba=marca");
        const referencia = document.querySelector('meta[name="stockex-session"]')?.content;
        const sesion = await fetch("/sesion/vigente/", {
            cache: "no-store",
            headers: referencia ? {"X-Stockex-Session": referencia} : {},
        });
        return {
            manifiesto: [manifiesto.status, manifiesto.headers.get("Content-Type")],
            iconos: iconos.map(icono => icono.sizes),
            png,
            favicon: [favicon.status, new URL(favicon.url).pathname],
            sesion: sesion.status,
        };
    });
    assert.deepEqual(resultado.manifiesto, [200, "application/manifest+json"]);
    assert.deepEqual(resultado.iconos, ["192x192", "512x512"]);
    assert.deepEqual(resultado.png, Array.from({length: 5}, () => [200, "image/png"]));
    assert.deepEqual(resultado.favicon, [200, "/static/branding/stk-brand-01/stockex-favicon.ico"]);
    assert.equal(resultado.sesion, estadoSesion);
}

try {
    await iniciar();
    const cfg = JSON.parse(await readFile(join(temporal, "config.json"), "utf8"));
    const excel = Array.from(await readFile(join(temporal, "excel.xlsx")));
    navegador = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    const contexto = await navegador.newContext();
    if (process.env.POS_CDN_LOCAL) {
        await contexto.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, archivo);
            const contentType = archivo.endsWith(".css") ? "text/css" : archivo.endsWith(".js")
                ? "application/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    const anterior = await contexto.newPage();
    const actual = await contexto.newPage();
    const [a, b] = cfg.cuentas;
    await anterior.goto(origen + "/login/");
    await anterior.waitForFunction(() => Boolean(navigator.serviceWorker.controller));
    await verificarMarca(anterior, 403);
    await entrar(actual, a);
    await verificarMarca(actual, 204);
    assert.ok((await contexto.cookies()).some(cookie => cookie.name === "sessionid"));
    await verificarMarca(anterior, 403);
    const recargaMarca = await contexto.newCDPSession(anterior);
    await Promise.all([
        anterior.waitForEvent("domcontentloaded"),
        recargaMarca.send("Page.reload", {ignoreCache: true}),
    ]);
    await anterior.waitForLoadState("load");
    await verificarMarca(anterior, 403);
    await recargaMarca.detach();
    console.log("OK marca pública sin sesión, con pestaña autorizada y con cookie sola tras recarga sin caché");
    await entrar(anterior, a);
    await anterior.goto(origen + "/pos/");
    await anterior.locator('label[for="pos-modo-rapida"]').click();
    await anterior.locator("#pos-monto").fill("742");
    const posicion = await anterior.evaluate(() => {
        scrollTo({top: 80, behavior: "instant"});
        return scrollY;
    });
    let observada, liberar;
    const consultaOrdinaria = new Promise(resolve => { observada = resolve; });
    const entregarOrdinaria = new Promise(resolve => { liberar = resolve; });
    await contexto.route(verificar, async ruta => {
        const respuesta = await ruta.fetch();
        assert.equal(respuesta.status(), 204);
        observada();
        await entregarOrdinaria;
        await ruta.fulfill({response: respuesta});
    }, {times: 1});
    await cambioVisibilidad(anterior, true);
    await cambioVisibilidad(anterior, false);
    await consultaOrdinaria;
    try {
        assert.equal(await anterior.locator("main").isVisible(), true);
        assert.equal(await anterior.locator(".stockex-shell").evaluate(n => n.inert), true);
        assert.equal(await anterior.locator("#stockex-verificacion-sesion").isVisible(), false);
        assert.deepEqual(await intentarSalida(anterior), [403, "sesion_web"]);
        await anterior.locator("#stockex-sesion-comprobando").waitFor();
        assert.equal(await anterior.locator("main").isVisible(), true);
        assert.equal(await anterior.evaluate(() => scrollY), posicion);
        await captura(anterior, "sesion-revalidacion-demora");
    } finally {
        liberar();
    }
    await anterior.waitForFunction(() => !document.body.hasAttribute("data-stockex-sesion-pendiente")
        && document.activeElement.id === "pos-monto");
    assert.equal(await anterior.locator("#pos-monto").inputValue(), "742");
    assert.equal(await anterior.evaluate(() => scrollY), posicion);
    console.log("OK revalidación ordinaria, estado y foco conservados, escritura bloqueada y aviso solo tras demora");
    const pendientes = [];
    let urlRecibo;
    for (const caso of cfg.casos) {
        if (caso.nombre === "importación Excel") {
            await anterior.goto(origen + caso.vista);
            await anterior.locator("#archivo").setInputFiles(join(temporal, "excel.xlsx"));
            await anterior.getByRole("button", {name: "Ver vista previa"}).click();
            const enlace = anterior.getByRole("link", {name: "Consultar comprobante"});
            urlRecibo = origen + await enlace.getAttribute("href");
            pendientes.push({...caso, excel, datos: {
                ...caso.datos, vista_previa: await anterior.locator('[name="vista_previa"]').inputValue(),
            }, token: await anterior.locator(meta).getAttribute("content")});
        } else {
            pendientes.push(await preparar(anterior, caso, cfg.ids[0]));
        }
    }
    const inicial = estado();

    await cambioVisibilidad(anterior, true);
    await salir(actual);
    await entrar(actual, b);
    await actual.goto(origen + "/");
    const tokenB = await actual.locator(meta).getAttribute("content");
    assert.notEqual(tokenB, pendientes.at(-1).token);
    // Prueba un envío mientras la comprobación sigue pendiente y los demás tras un 503.
    let liberarFallo, solicitudEnCurso;
    const enCurso = new Promise(resolve => { solicitudEnCurso = resolve; });
    const fallo = new Promise(resolve => { liberarFallo = resolve; });
    await anterior.context().route(verificar, async route => {
        solicitudEnCurso();
        await fallo;
        await route.fulfill({status: 503});
    }, {times: 1});
    await cambioVisibilidad(anterior, false);
    await enCurso;
    try {
        assert.equal((await enviar(anterior, pendientes[0])).estado, 403);
    } finally {
        liberarFallo();
    }
    await anterior.locator("#stockex-sesion-sin-conexion").waitFor();
    assert.equal(await anterior.locator("main").isVisible(), false);
    for (const caso of pendientes) {
        const respuesta = await enviar(anterior, caso);
        assert.equal(respuesta.estado, 403, caso.nombre);
        const firmados = {"alta de cliente": 0, "consolidación": 409,
            "mantenimiento": 403, "importación Excel": 403};
        const esperado = caso.clave ? 403 : firmados[caso.nombre];
        if (esperado !== undefined) {
            // El servidor coteja la cuenta del intento incluso con CSRF vigente.
            assert.equal((await enviar(anterior, {...caso, token: tokenB})).estado, 403);
            const actualizada = await enviar(actual, {...caso, token: tokenB});
            assert.equal(actualizada.estado, esperado, caso.nombre);
        }
        console.log("OK cambio de cuenta y rechazo de escritura · " + caso.nombre);
    }
    assert.equal(estado(), inicial);
    assert.equal((await peticionWeb(actual, "get", urlRecibo)).status(), 404);

    await salir(actual);
    await entrar(actual, a);
    assert.equal((await peticionWeb(actual, "get", urlRecibo)).status(), 200);
    await anterior.context().unroute(verificar);
    await entrar(anterior, a);
    const ingreso = pendientes.find(caso => caso.nombre === "ingreso");
    const vigente = await anterior.locator(meta).getAttribute("content");
    const respuesta = await enviar(anterior, {...ingreso, token: vigente});
    assert.equal(respuesta.estado, 200);
    assert.equal(respuesta.datos.id, cfg.movimiento);
    assert.equal(respuesta.datos.repetida, true);
    assert.equal(estado(), inicial);
    console.log("OK recuperación del ingreso y aislamiento del comprobante de Excel");

    const edicion = pendientes.find(caso => caso.nombre === "edición de cliente");
    bd(`from django.contrib.auth.models import Group, Permission; Group.objects.get(pk=${cfg.permisos}).permissions.remove(Permission.objects.get(codename="change_cliente"))`);
    assert.equal((await enviar(anterior, {...edicion, token: vigente})).estado, 403);
    bd("from django.contrib.sessions.models import Session; from django.utils import timezone; Session.objects.update(expire_date=timezone.now())");
    const vencida = await enviar(anterior, {...ingreso, token: vigente});
    assert.ok([0, 403].includes(vencida.estado), "Una sesión vencida debe redirigir o denegar");
    assert.equal(estado(), inicial);
    console.log("OK permiso revocado y sesión vencida sin escrituras");

    await entrar(actual, a);
    await entrar(anterior, a);
    await anterior.setViewportSize({width: 390, height: 720});
    await anterior.evaluate(() => {
        const abierto = document.createElement("div");
        abierto.id = "contenido-sintetico-visible";
        abierto.style.visibility = "visible";
        abierto.textContent = "Contenido autorizado durante la sesión";
        document.body.append(abierto);
    });
    await anterior.context().route(verificar, route => route.abort("internetdisconnected"), {times: 1});
    await cambioVisibilidad(anterior, true);
    await cambioVisibilidad(anterior, false);
    const aviso = anterior.locator("#stockex-sesion-sin-conexion");
    const reintentar = anterior.getByRole("button", {name: "Volver a intentar"});
    await aviso.waitFor();
    assert.equal(await anterior.locator("main").isVisible(), false);
    assert.equal(await anterior.locator("#contenido-sintetico-visible").isVisible(), false);
    const devtools = await contexto.newCDPSession(anterior);
    await devtools.send("ServiceWorker.enable");
    await devtools.send("ServiceWorker.stopAllWorkers");
    assert.deepEqual(await intentarSalida(anterior), [403, "sesion_web"]);
    await devtools.detach();
    await captura(anterior, "sesion-sin-conexion");
    await anterior.context().route(verificar, route => route.fulfill({status: 503}), {times: 1});
    await reintentar.click();
    await aviso.waitFor();
    await anterior.evaluate(() => window.dispatchEvent(new Event("online")));
    await anterior.locator("main").waitFor();
    console.log("OK desconexión, HTTP 503, bloqueo tras reciclar el trabajador y recuperación sin mostrar datos privados");

    let soltar, confirmarSolicitud;
    const demorada = new Promise(resolve => { confirmarSolicitud = resolve; });
    const continuar = new Promise(resolve => { soltar = resolve; });
    let indicarEntrega;
    const entrega = new Promise(resolve => { indicarEntrega = resolve; });
    await anterior.context().route(verificar, async route => {
        const respuesta = await route.fetch();
        assert.equal(respuesta.status(), 204);
        confirmarSolicitud();
        await continuar;
        await route.fulfill({response: respuesta}).catch(() => {});
        indicarEntrega();
    }, {times: 1});
    await anterior.evaluate(() => {
        window.dispatchEvent(new PageTransitionEvent("pagehide", {persisted: true}));
        window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted: true}));
    });
    await demorada;
    await cambioVisibilidad(anterior, true);
    await salir(actual);
    await entrar(actual, b);
    soltar();
    await entrega;
    assert.equal(await anterior.locator("main").isVisible(), false);
    await Promise.all([
        respuestaWeb(anterior, r => r.url().endsWith("/sesion/vigente/") && r.status() === 403),
        cambioVisibilidad(anterior, false),
    ]);
    console.log("OK restauración y respuesta tardía de una sesión anterior descartada");
} catch (error) {
    console.error(registro.slice(-18).join(""));
    throw error;
} finally {
    await navegador?.close();
    if (django && django.exitCode === null) {
        django.kill();
        await new Promise(resolve => django.once("exit", resolve));
    }
    await rm(temporal, {recursive: true, force: true});
}
