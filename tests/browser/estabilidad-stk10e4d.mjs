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
const anterior = process.env.STOCKEX_REVISION_ANTERIOR || "2f58a8f6f3c253ef0f486b4745f1801243a82b17";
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

function comando(binario, argumentos) {
    const resultado = spawnSync(binario, argumentos, {cwd: raiz, env: entorno, encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.stderr);
    return resultado.stdout;
}

async function arrancar() {
    django = spawn(python, ["-m", "control_stock.arranque_web", "--bind", direccion], {
        cwd: raiz, env: entorno, stdio: ["ignore", "ignore", "pipe"],
    });
    django.stderr.resume();
    for (let i = 0; i < 100; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Gunicorn no está disponible");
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

async function comprobar(navegador, motor, rol) {
    const perfil = motor === "webkit" && rol === "vendedor-a" ? play.devices["iPhone 13"] : {};
    const contexto = await navegador.newContext({...perfil, reducedMotion: "reduce"});
    const resultados = {motor, rol, dispositivo: perfil.hasTouch ? "iPhone emulado" : "escritorio"};
    try {
        if (process.env.POS_CDN_LOCAL) {
            const archivos = new Set(await readdir(process.env.POS_CDN_LOCAL));
            await contexto.route("https://cdn.jsdelivr.net/**", route => {
                const nombre = basename(new URL(route.request().url()).pathname);
                if (!archivos.has(nombre)) return route.abort();
                const contentType = nombre.endsWith(".css") ? "text/css" : nombre.endsWith(".js") ? "text/javascript" : "font/woff2";
                return route.fulfill({path: join(process.env.POS_CDN_LOCAL, nombre), contentType});
            });
        }
        await contexto.addInitScript(servidor => {
            if (location.origin !== servidor || window !== top) return;
            localStorage.setItem("primer_uso_favoritos", "true");
        }, origen);
        const pagina = await contexto.newPage();
        pagina.setDefaultTimeout(20000);
        const errores = [];
        pagina.on("pageerror", error => errores.push(error.message));
        if (process.env.STOCKEX_TRAZA) pagina.on("framenavigated", marco => {
            if (marco === pagina.mainFrame()) console.error(motor, rol, new URL(marco.url()).pathname);
        });
        const click = locator => perfil.hasTouch ? locator.tap() : locator.click();
        const cuenta = () => click(pagina.locator("#stockex-cuenta-toggle"));
        const accionActualizar = pagina.getByRole("button", {name: "Actualizar página"});
        const cambios = pagina.getByRole("dialog", {name: "Descartar cambios"});
        const entrarMenu = async tipo => {
            const boton = pagina.locator(`#stockex-${tipo}-toggle`);
            if (await boton.getAttribute("aria-expanded") !== "true") await click(boton);
        };
        const ir = async seccion => {
            if (perfil.hasTouch) await click(pagina.locator("#stockex-nav-toggle"));
            const enlace = pagina.locator(`#stockex-sidebar [data-stockex-section="${seccion}"]`);
            if (!await enlace.evaluate(el => el.closest("details")?.open ?? true)) {
                await click(enlace.locator("xpath=ancestor::details[1]/summary"));
            }
            const destino = await enlace.evaluate(el => el.href);
            await Promise.all([pagina.waitForURL(destino, {waitUntil: "domcontentloaded"}), click(enlace)]);
        };
        const refrescar = async ({confirmar = false} = {}) => {
            const url = pagina.url();
            await entrarMenu("cuenta");
            if (confirmar) {
                await click(accionActualizar);
                await cambios.waitFor();
            }
            await Promise.all([
                pagina.waitForEvent("framenavigated", f => f === pagina.mainFrame()),
                click(confirmar ? cambios.getByRole("button", {name: "Descartar cambios"}) : accionActualizar),
            ]);
            await pagina.waitForURL(url, {waitUntil: "domcontentloaded"});
        };
        const informeNativo = accion => accion().then(
            respuesta => ({ruta: new URL(pagina.url()).pathname, estado: respuesta?.status() ?? null}),
            error => { throw new Error("Navegación del navegador: " + error.message.split("\n")[0]); },
        );

        await writeFile(instalado, workerAnterior);
        await autenticar(pagina, rol);
        await pagina.evaluate(async () => { await (await navigator.serviceWorker.getRegistration()).update(); });
        await writeFile(instalado, workerActual);
        await pagina.evaluate(async () => {
            const sw = navigator.serviceWorker;
            const control = new AbortController();
            try {
                const cambio = new Promise((resolve, reject) => {
                    sw.addEventListener("controllerchange", resolve, {once: true, signal: control.signal});
                    control.signal.addEventListener("abort", () => reject(new Error("Sin cambio de controlador")), {once: true});
                });
                const limite = setTimeout(() => control.abort(), 10000);
                try {
                    await Promise.all([cambio, sw.getRegistration().then(registro => registro.update())]);
                } finally {
                    clearTimeout(limite);
                }
            } finally {
                control.abort();
            }
        });
        await ir("productos");
        resultados.trabajadorAnterior = true;

        // La respuesta de capacidad queda retenida durante el primer clic del siguiente documento.
        await pagina.addInitScript(servidor => {
            if (location.origin !== servidor || !new URLSearchParams(location.search).has("capacidad_lenta")) return;
            const post = ServiceWorker.prototype.postMessage;
            ServiceWorker.prototype.postMessage = function (mensaje, puertos) {
                if (mensaje.consultarNavegacion) return;
                if (mensaje.prepararNavegacion) console.info("STOCKEX_PRUEBA_PREPARACION");
                return post.call(this, mensaje, puertos);
            };
        }, origen);
        await pagina.evaluate(() => stockexNavegar("/productos/?capacidad_lenta=1", {traspaso: true}));
        await pagina.waitForURL(u => u.searchParams.get("capacidad_lenta") === "1", {waitUntil: "domcontentloaded"});
        const relevo = [];
        const registrar = mensaje => {
            if (mensaje.text() === "STOCKEX_PRUEBA_PREPARACION") relevo.push(true);
        };
        pagina.on("console", registrar);
        await Promise.all([
            pagina.waitForURL(origen + "/fiados/", {waitUntil: "domcontentloaded"}),
            pagina.evaluate(() => {
                const enlace = document.querySelector('#stockex-sidebar [data-stockex-section="fiados"]');
                enlace.click();
                enlace.click();
            }),
        ]);
        pagina.off("console", registrar);
        assert.equal(relevo.length, 1);
        resultados.clicTemprano = true;

        const busqueda = pagina.locator("#fiados-buscar");
        await busqueda.fill("sintético");
        await Promise.all([
            pagina.waitForURL(u => u.searchParams.get("q") === "sintético", {waitUntil: "domcontentloaded"}),
            click(pagina.locator('main form[method="get"] button[type="submit"]').first()),
        ]);
        await refrescar();
        assert.equal(await busqueda.inputValue(), "sintético");
        resultados.actualizarConFiltro = true;

        for (const cambio of ["visibilitychange", "controllerchange"]) {
            await pagina.evaluate(() => {
                const post = ServiceWorker.prototype.postMessage;
                ServiceWorker.prototype.postMessage = function (mensaje, puertos) {
                    if (!mensaje.prepararNavegacion) return post.call(this, mensaje, puertos);
                    ServiceWorker.prototype.postMessage = post;
                    window.probarPreparacion = () => post.call(this, mensaje, puertos);
                };
            });
            const url = pagina.url();
            await entrarMenu("cuenta");
            await click(accionActualizar);
            await pagina.waitForFunction(() => typeof window.probarPreparacion === "function");
            await pagina.evaluate(tipo => {
                const destino = tipo === "visibilitychange" ? document : navigator.serviceWorker;
                destino.dispatchEvent(new Event(tipo));
                window.probarPreparacion();
                delete window.probarPreparacion;
            }, cambio);
            await pagina.locator("#stockex-error-navegacion").waitFor();
            assert.equal(pagina.url(), url);
            await refrescar();
        }
        resultados.preparacionInterrumpida = true;

        await ir("caja");
        await cuenta();
        assert.equal(await accionActualizar.isVisible(), false);
        await pagina.keyboard.press("Escape");

        await ir("pos");
        await click(pagina.locator('label[for="pos-modo-rapida"]'));
        const monto = pagina.locator("#pos-monto");
        await monto.fill("742");
        await pagina.evaluate(() => {
            const original = window.fetch;
            window.fetch = async (url, opciones) => {
                const respuesta = await original(url, opciones);
                if (!new URL(url, location.href).pathname.startsWith("/ayuda/")) return respuesta;
                const pagina = await respuesta.text();
                return new Response(pagina.replace("</main>", `
                    <a href="/logout/" data-bs-toggle="modal" onclick="">Enlace fuera de consulta</a>
                    <form action="/logout/" method="post"><button>Control fuera de consulta</button></form>
                    <iframe src="/sesion/navegar/?marcador=consulta"></iframe>
                    </main>`), {headers: {"Content-Type": "text/html"}, status: respuesta.status});
            };
        });
        let recursosInactivos = 0;
        pagina.on("request", solicitud => {
            if (new URL(solicitud.url()).searchParams.get("marcador") === "consulta") recursosInactivos++;
        });
        await entrarMenu("notificaciones");
        await click(pagina.locator("#stockex-notificaciones-panel a.stockex-notification-item").first());
        const consulta = pagina.locator("#stockex-consulta-operativa");
        await consulta.locator("[data-consulta-contenido] h1").waitFor();
        assert.equal(await consulta.locator("form:not([method=dialog]), a[href], [onclick], [data-bs-toggle]").count(), 0);
        assert.equal(await consulta.getByText("Control fuera de consulta").count(), 0);
        await consulta.getByText("Enlace fuera de consulta").waitFor();
        await click(consulta.getByRole("button", {name: "Volver a la operación"}));
        for (const aviso of ["Aviso antiguo", "Aviso sin destino"]) {
            await entrarMenu("notificaciones");
            await click(pagina.locator("#stockex-notificaciones-panel").getByRole("link", {name: new RegExp(aviso)}));
            await consulta.getByText("Sin destino disponible").waitFor();
            await click(consulta.getByRole("button", {name: "Volver a la operación"}));
        }
        assert.equal(recursosInactivos, 0);
        assert.equal(await monto.inputValue(), "742");
        await entrarMenu("cuenta");
        await click(accionActualizar);
        await click(cambios.getByRole("button", {name: "Cancelar"}));
        assert.equal(await monto.inputValue(), "742");

        await pagina.evaluate(() => {
            const original = window.fetch;
            window.fetch = async (url, opciones) => {
                const respuesta = await original(url, opciones);
                if (String(url).endsWith("/pos/registrar-venta/") && respuesta.status === 201) throw new TypeError("Respuesta perdida");
                return respuesta;
            };
        });
        const envios = [];
        pagina.on("request", solicitud => {
            if (new URL(solicitud.url()).pathname === "/pos/registrar-venta/" && solicitud.method() === "POST") {
                envios.push(solicitud.headers()["idempotency-key"]);
            }
        });
        await click(pagina.locator("#pos-registrar"));
        const reintentar = pagina.getByRole("button", {name: "Reintentar registro"});
        await reintentar.waitFor();
        await refrescar({confirmar: true});
        await reintentar.waitFor();
        assert.equal(envios.length, 1);
        await click(reintentar);
        await pagina.getByRole("button", {name: "Registrar venta"}).waitFor();
        assert.equal(envios.length, 2);
        assert.ok(envios[0]);
        assert.equal(envios[0], envios[1]);
        resultados.operacionPendiente = true;

        await ir("productos");
        resultados.recargaNativa = await informeNativo(() => pagina.reload({waitUntil: "domcontentloaded"}));
        if (resultados.recargaNativa.ruta === "/login/") await autenticar(pagina, rol);

        for (let i = 0; i < 2; i++) {
            const secundaria = await contexto.newPage();
            await secundaria.goto(origen + "/productos/", {waitUntil: "domcontentloaded"});
            assert.equal(new URL(secundaria.url()).pathname, "/login/");
            await secundaria.close();
            await pagina.bringToFront();
            await pagina.waitForFunction(() => !document.body.hasAttribute("data-stockex-sesion-pendiente"));
        }
        resultados.pestanaIndependienteYReapertura = true;
        await parar();
        await arrancar();
        await irTrasReinicio();
        resultados.reinicioGunicorn = true;

        assert.deepEqual(errores, []);
        if (process.env.STOCKEX_HISTORIAL !== "0") {
            await autenticar(pagina, rol);
            await ir("fiados");
            await ir("caja");
            resultados.atras = await informeNativo(() => pagina.goBack({waitUntil: "load"}));
            await pagina.locator("#main-content").waitFor();
            await pagina.waitForFunction(() => !document.body.hasAttribute("data-stockex-sesion-pendiente"));
            resultados.adelante = await informeNativo(() => pagina.goForward({waitUntil: "load"}));
            assert.deepEqual(errores, []);
        }

        async function irTrasReinicio() {
            if (perfil.hasTouch) await click(pagina.locator("#stockex-nav-toggle"));
            await click(pagina.locator('#stockex-sidebar [data-stockex-section="caja"]'));
            await pagina.waitForURL(u => u.pathname === "/login/", {waitUntil: "domcontentloaded"});
            assert.equal(new URL(pagina.url()).searchParams.get("next"), "/caja/");
        }
    } catch (error) {
        resultados.fallo = error.message;
        process.exitCode = 1;
    } finally {
        console.log(JSON.stringify(resultados));
        await contexto.close();
    }
}

const workerAnterior = comando("git", ["show", anterior + ":" + rutaWorker]);
const workerActual = await readFile(join(raiz, rutaWorker));
try {
    await mkdir(dirname(instalado), {recursive: true});
    await writeFile(join(directorio, "estabilidad_settings.py"), `
from control_stock.settings import *
from pathlib import Path
STATICFILES_DIRS = [Path(__file__).parent / "static", *STATICFILES_DIRS]
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
`);
    comando(python, ["manage.py", "migrate", "--noinput", "--verbosity", "0"]);
    comando(python, ["manage.py", "shell", "-c", `
from django.contrib.auth.models import User
from django.urls import reverse
from inventario.models import NotificacionUsuario
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
for nombre, tipo, destino in [
    ("administrador", "soporte_admin", "soporte_admin"),
    ("vendedor-a", "soporte_propio", "soporte_propios"),
]:
    cuenta = User.objects.get(username=f"pos-{nombre}")
    NotificacionUsuario.objects.create(usuario=cuenta, tipo="info", titulo="Aviso sin destino")
    NotificacionUsuario.objects.create(usuario=cuenta, tipo="info", titulo="Aviso antiguo", url_relacionada="/producto/999999/")
    NotificacionUsuario.objects.create(usuario=cuenta, tipo=tipo, titulo="Reporte sintético", url_relacionada=reverse(destino))
`]);
    await arrancar();
    for (const motor of motores) {
        const navegador = await play[motor].launch(motor === "chromium" ? {executablePath: process.env.CHROMIUM_PATH} : {});
        try {
            for (const rol of ["administrador", "vendedor-a"]) {
                if (!process.env.STOCKEX_USUARIO || process.env.STOCKEX_USUARIO === rol) await comprobar(navegador, motor, rol);
            }
        } finally {
            await navegador.close();
        }
    }
} finally {
    await parar();
    await rm(directorio, {recursive: true, force: true});
}
