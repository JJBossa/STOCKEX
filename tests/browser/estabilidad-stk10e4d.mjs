import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {randomBytes} from "node:crypto";
import {once} from "node:events";
import {mkdir, mkdtemp, readdir, readFile, rm, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, delimiter, dirname, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const play = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const python = process.env.PYTHON || "python";
const motores = (process.env.STOCKEX_MOTORES || "chromium,firefox,webkit").split(",");
const anteriores = {
    main: "5a5d3e7b65103d9595964794437ec6452d639c12",
    stk10e4d: "a93cf3bc680728a13f244479c076911e26186633",
};
const directorio = await mkdtemp(join(tmpdir(), "stockex-estabilidad-"));
const rutaWorker = "static/js/trabajador-sesion-web.js";
const instalado = join(directorio, rutaWorker);
const puerto = createServer();
await new Promise(resolve => puerto.listen(0, "127.0.0.1", resolve));
const direccion = "127.0.0.1:" + puerto.address().port;
await new Promise(resolve => puerto.close(resolve));
const origen = "http://" + direccion;
const entorno = {
    ...process.env, DJANGO_SETTINGS_MODULE: "estabilidad_settings", DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    SECRET_KEY: randomBytes(32).toString("hex"), DATABASE_URL: "sqlite:///" + join(directorio, "pruebas.sqlite3"),
    SOPORTE_ADJUNTOS_HABILITADOS: "false", CIERRE_CORREO_HABILITADO: "false", DOCUMENTOS_CORREO_HABILITADOS: "false",
    PYTHONPATH: [directorio, process.env.PYTHONPATH].filter(Boolean).join(delimiter),
};
if (python.includes("/")) entorno.PATH = dirname(python) + delimiter + process.env.PATH;
let django;
const registroDjango = [];

function comando(binario, argumentos) {
    const resultado = spawnSync(binario, argumentos, {cwd: raiz, env: entorno, encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.stderr);
    return resultado.stdout;
}

async function arrancar() {
    django = spawn(python, ["-m", "control_stock.arranque_web", "--bind", direccion], {
        cwd: raiz, env: entorno, stdio: ["ignore", "ignore", "pipe"],
    });
    django.stderr.on("data", datos => registroDjango.push(String(datos)));
    for (let i = 0; i < 300 && django.exitCode === null; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Gunicorn no está disponible\n" + registroDjango.slice(-12).join(""));
}

async function parar() {
    if (django?.exitCode === null && django.signalCode === null) {
        const salida = once(django, "exit");
        django.kill("SIGTERM");
        await salida;
    }
}

async function autenticar(pagina, rol) {
    if (new URL(pagina.url()).pathname !== "/login/") await pagina.goto(origen + "/login/", {waitUntil: "domcontentloaded"});
    await pagina.locator("#id_username").fill("pos-" + rol);
    await pagina.locator("#id_password").fill("Prueba-local-STK04B!");
    await pagina.locator(".stockex-login button[type=submit]").click();
    await pagina.waitForURL(url => url.pathname !== "/login/", {waitUntil: "domcontentloaded"});
}

const ruta = url => new URL(url).pathname;
const documento = {waitUntil: "domcontentloaded"};
const venta = "/pos/registrar-venta/";
const codigoWorker = await readFile(join(raiz, rutaWorker));
const trabajadores = Object.fromEntries(Object.entries(anteriores).map(([nombre, commit]) => [
    nombre, comando("git", ["show", commit + ":" + rutaWorker]),
]));

async function contextoDe(navegador, opciones) {
    const contexto = await navegador.newContext({...opciones, reducedMotion: "reduce"});
    contexto.setDefaultTimeout(18000);
    if (process.env.POS_CDN_LOCAL) {
        const archivos = new Set(await readdir(process.env.POS_CDN_LOCAL));
        await contexto.route("https://cdn.jsdelivr.net/**", route => {
            const nombre = basename(new URL(route.request().url()).pathname);
            if (!archivos.has(nombre)) return route.abort();
            const contentType = nombre.endsWith(".css") ? "text/css"
                : nombre.endsWith(".js") ? "text/javascript" : "font/woff2";
            return route.fulfill({path: join(process.env.POS_CDN_LOCAL, nombre), contentType});
        });
    }
    return contexto;
}

function activa(pagina) {
    return pagina.waitForFunction(() => !document.body.hasAttribute("data-stockex-sesion-pendiente"));
}

async function sinTrabajador(pagina) {
    assert.deepEqual(await pagina.evaluate(async () => [
        Boolean(navigator.serviceWorker.controller),
        (await navigator.serviceWorker.getRegistrations()).length,
    ]), [false, 0]);
}

async function ir(pagina, destino) {
    const respuesta = await pagina.goto(origen + destino, documento);
    assert.equal(ruta(pagina.url()), destino);
    assert.equal(respuesta.status(), 200);
    assert.match(respuesta.headers()["cache-control"], /no-store/);
    if (!await pagina.evaluate(() => document.hidden)) await activa(pagina);
}

async function recargaSinCache(pagina, motor) {
    if (["chromium", "edge"].includes(motor)) {
        const cdp = await pagina.context().newCDPSession(pagina);
        try {
            await Promise.all([pagina.waitForEvent("domcontentloaded"), cdp.send("Page.reload", {ignoreCache: true})]);
        } finally {
            await cdp.detach();
        }
    } else {
        // El enrutamiento de Playwright deshabilita la caché HTTP del motor.
        const continuar = peticion => peticion.continue();
        await pagina.route("**/*", continuar);
        try {
            assert.equal((await pagina.reload(documento)).status(), 200);
        } finally {
            await pagina.unroute("**/*", continuar);
        }
    }
}

async function salir(pagina) {
    await pagina.locator("#stockex-cuenta-toggle").click();
    await Promise.all([
        pagina.waitForURL(url => url.pathname === "/login/", documento),
        pagina.getByRole("button", {name: "Cerrar sesión"}).click(),
    ]);
}

async function cicloSesion(navegador, motor, opciones, rol, informe) {
    const contexto = await contextoDe(navegador, opciones);
    const pagina = await contexto.newPage();
    try {
        await autenticar(pagina, rol);
        await sinTrabajador(pagina);
        await ir(pagina, "/productos/");
        await ir(pagina, "/fiados/");
        assert.equal((await pagina.reload(documento)).status(), 200);
        assert.equal(ruta(pagina.url()), "/fiados/");
        await recargaSinCache(pagina, motor);
        assert.equal(ruta(pagina.url()), "/fiados/");
        informe.recargas = true;

        await pagina.goBack(documento);
        assert.equal(ruta(pagina.url()), "/productos/");
        await activa(pagina);
        await pagina.goForward(documento);
        assert.equal(ruta(pagina.url()), "/fiados/");
        await activa(pagina);
        informe.historial = true;

        const otra = await contexto.newPage();
        // Reproduce la dirección de una pestaña duplicada en un documento distinto.
        await ir(otra, ruta(pagina.url()));
        await Promise.all([ir(pagina, "/productos/"), ir(otra, "/caja/")]);
        await otra.close();
        const reabierta = await contexto.newPage();
        await ir(reabierta, "/caja/");
        await sinTrabajador(reabierta);
        informe.tabs = true;

        await pagina.bringToFront();
        await activa(pagina);
        await contexto.setOffline(true);
        try {
            await pagina.evaluate(() => {
                window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted: true}));
            });
            await pagina.locator("#stockex-sesion-sin-conexion").waitFor();
            assert.equal(ruta(pagina.url()), "/productos/");
            await pagina.locator("main").waitFor({state: "hidden", timeout: 3000});
        } finally {
            await contexto.setOffline(false);
        }
        // Según el motor, el evento online puede resolver la comprobación antes del clic.
        const boton = pagina.getByRole("button", {name: "Volver a intentar"});
        if (await boton.isVisible()) await boton.click().catch(() => {});
        await activa(pagina);
        assert.equal(ruta(pagina.url()), "/productos/");
        informe.red = true;

        await salir(reabierta);
        await pagina.bringToFront();
        await pagina.evaluate(() => window.dispatchEvent(new Event("focus"))).catch(() => {});
        await pagina.waitForURL(url => url.pathname === "/login/", documento);
        await pagina.goto(origen + "/caja/", documento);
        assert.equal(ruta(pagina.url()), "/login/");
        informe.logout = true;

        await autenticar(pagina, rol);
        await ir(pagina, "/productos/");
        await parar();
        await arrancar();
        try {
            await pagina.reload(documento);
        } catch (error) {
            // Firefox puede cancelar la navegación inicial si la revalidación
            // del documento entra al login antes de la redirección del servidor.
            if (motor !== "firefox" || !/NS_ERROR_FAILURE|NS_BINDING_ABORTED/.test(error.message)) throw error;
        }
        await pagina.locator(".stockex-login h1").waitFor();
        assert.equal(ruta(pagina.url()), "/login/");
        informe.reinicio = true;
    } finally {
        await contexto.close();
    }
}

function numeroDeVentas(rol) {
    return Number(comando(python, ["manage.py", "shell", "-c",
        `from inventario.models import Venta; print(Venta.objects.filter(usuario__username="pos-${rol}").count())`
    ]).trim().split("\n").at(-1));
}

async function migrarTrabajador(navegador, opciones, rol, nombre) {
    const contexto = await contextoDe(navegador, opciones);
    const pagina = await contexto.newPage();
    try {
        await writeFile(instalado, trabajadores[nombre]);
        await pagina.goto(origen + "/login/", documento);
        await pagina.evaluate(async () => {
            await navigator.serviceWorker.register("/stockex-sesion-worker.js");
            await navigator.serviceWorker.ready;
        });
        await pagina.waitForFunction(() => Boolean(navigator.serviceWorker.controller));

        // Registra con la interfaz normal mientras el trabajador histórico está activo.
        await autenticar(pagina, rol);
        await ir(pagina, "/pos/");
        await pagina.evaluate(() => {
            localStorage.setItem("stockex-prueba-preferencia", "preferencia-conservada");
            window.documentoAntesDelRetiro = true;
            const fetchOriginal = window.fetch;
            window.enviosAntesDelRetiro = [];
            window.fetch = async (url, opciones) => {
                const esVenta = new URL(url, location.href).pathname === "/pos/registrar-venta/";
                if (esVenta) enviosAntesDelRetiro.push(new Headers(opciones.headers).get("Idempotency-Key"));
                const respuesta = await fetchOriginal(url, opciones);
                if (esVenta && respuesta.status === 201) throw new TypeError("Confirmación perdida");
                return respuesta;
            };
        });
        const ventasAntes = numeroDeVentas(rol);
        await pagina.locator('label[for="pos-modo-rapida"]').click();
        await pagina.locator("#pos-monto").fill("742");
        await pagina.locator("#pos-registrar").click();
        await pagina.locator("#pos-confirmar").click();
        const recuperar = pagina.getByRole("button", {name: "Reintentar registro"});
        await recuperar.waitFor();
        assert.equal(numeroDeVentas(rol), ventasAntes + 1);
        const [clave] = await pagina.evaluate(() => enviosAntesDelRetiro);
        assert.ok(clave);
        const cifrado = await pagina.evaluate(() => Object.entries(localStorage)
            .find(([nombre]) => nombre.startsWith("stockex.recuperacion.v1.")));
        assert.ok(cifrado?.[1] && !cifrado[1].includes(clave));

        // Una página nueva solicita la actualización igual que en producción.
        await writeFile(instalado, codigoWorker);
        const otra = await contexto.newPage();
        await ir(otra, "/productos/");
        await otra.waitForFunction(async () => (await navigator.serviceWorker.getRegistrations()).length === 0);
        await otra.waitForFunction(async () => !(await indexedDB.databases()).some(db => db.name === "stockex-pestanas"));
        await pagina.bringToFront();
        await activa(pagina);
        // Un documento que sigue controlado tras el desregistro puede recibir la
        // capacidad nativa que consulta la versión STK-10E4D en controllerchange.
        if (nombre === "stk10e4d") {
            const capacidad = await pagina.evaluate(() => {
                const controlador = navigator.serviceWorker.controller;
                if (!controlador) return true;
                return new Promise(resolve => {
                    const canal = new MessageChannel();
                    const finalizar = resultado => {
                        clearTimeout(limite);
                        canal.port1.close();
                        resolve(resultado);
                    };
                    const limite = setTimeout(() => finalizar(false), 3000);
                    canal.port1.onmessage = evento => finalizar(evento.data.navegacionNativa);
                    controlador.postMessage({consultarNavegacion: true}, [canal.port2]);
                });
            });
            assert.equal(capacidad, true);
        }
        assert.deepEqual(await pagina.evaluate(([nombre, valor]) => [
            window.documentoAntesDelRetiro,
            window.enviosAntesDelRetiro.length,
            localStorage.getItem("stockex-prueba-preferencia"),
            localStorage.getItem(nombre),
        ], cifrado), [true, 1, "preferencia-conservada", cifrado[1]]);
        assert.equal(numeroDeVentas(rol), ventasAntes + 1);

        await otra.close();
        const recarga = await pagina.reload(documento);
        assert.equal(recarga.fromServiceWorker(), false);
        await recuperar.waitFor();
        assert.equal(numeroDeVentas(rol), ventasAntes + 1);
        const [respuesta] = await Promise.all([
            pagina.waitForResponse(r => ruta(r.url()) === venta && r.request().method() === "POST"),
            recuperar.click(),
        ]);
        assert.equal(respuesta.status(), 200);
        assert.equal(respuesta.request().headers()["idempotency-key"], clave);
        assert.equal(numeroDeVentas(rol), ventasAntes + 1);

        await pagina.close();
        const reabierta = await contexto.newPage();
        await ir(reabierta, "/pos/");
        await sinTrabajador(reabierta);
    } finally {
        await writeFile(instalado, codigoWorker);
        await contexto.close();
    }
}

try {
    await mkdir(dirname(instalado), {recursive: true});
    await writeFile(instalado, codigoWorker);
    await writeFile(join(directorio, "estabilidad_settings.py"), `
from control_stock.settings import *
from pathlib import Path
STATICFILES_DIRS = [Path(__file__).parent / "static", *STATICFILES_DIRS]
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
`);
    comando(python, ["manage.py", "migrate", "--noinput", "--verbosity", "0"]);
    comando(python, ["manage.py", "shell", "-c",
        "from tests.browser.punto_venta_django import preparar_datos; preparar_datos()"]);
    await arrancar();
    for (const motor of motores) {
        const navegador = await (motor === "edge" ? play.chromium : play[motor]).launch(
            motor === "edge" ? {channel: "msedge", executablePath: process.env.EDGE_PATH}
                : motor === "chromium" ? {executablePath: process.env.CHROMIUM_PATH} : {},
        );
        try {
            const perfiles = [["escritorio", {}]];
            if (motor === "chromium") perfiles.push(["android", play.devices["Pixel 7"]]);
            if (motor === "webkit") perfiles.push(["iphone", play.devices["iPhone 13"]]);
            for (const [dispositivo, opciones] of perfiles) {
                if (process.env.STOCKEX_DISPOSITIVO && process.env.STOCKEX_DISPOSITIVO !== dispositivo) continue;
                for (const rol of ["administrador", "vendedor-a"]) {
                    if (process.env.STOCKEX_USUARIO && process.env.STOCKEX_USUARIO !== rol) continue;
                    if (process.env.STOCKEX_CASO !== "retirada") {
                        const informe = {motor, dispositivo, rol};
                        try {
                            await cicloSesion(navegador, motor, opciones, rol, informe);
                        } catch (error) {
                            informe.fallo = error.stack;
                            process.exitCode = 1;
                        }
                        console.log(JSON.stringify(informe));
                    }
                    if (process.env.STOCKEX_CASO === "sesion") continue;
                    for (const nombre of Object.keys(trabajadores)) {
                        const retiro = {motor, dispositivo, rol, trabajador: nombre};
                        try {
                            await migrarTrabajador(navegador, opciones, rol, nombre);
                            retiro.retirado = true;
                        } catch (error) {
                            retiro.fallo = error.stack;
                            process.exitCode = 1;
                        }
                        console.log(JSON.stringify(retiro));
                    }
                }
            }
        } finally {
            await navegador.close();
        }
    }
} finally {
    await parar();
    await rm(directorio, {recursive: true, force: true});
}
