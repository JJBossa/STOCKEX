import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {randomBytes} from "node:crypto";
import {mkdir, mkdtemp, readFile, readdir, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const pw = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const temporal = await mkdtemp(join(tmpdir(), "stk10e4d-navegacion-"));
const entorno = {
    ...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    SECRET_KEY: randomBytes(32).toString("hex"), DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3"),
    SOPORTE_ADJUNTOS_HABILITADOS: "false", CIERRE_CORREO_HABILITADO: "false", DOCUMENTOS_CORREO_HABILITADOS: "false",
};
const motores = (process.env.STOCKEX_MOTORES || "chromium,webkit,firefox").split(",");
const capturas = process.env.STOCKEX_CAPTURAS;
const recorrido = ["inicio", "productos", "caja", "fiados", "cotizaciones", "inicio", "pos", "ventas"];
const administrativos = [
    "estadisticas", "categorias", "clientes", "usuarios", "almacenes", "movimientos", "ajustes",
    "proveedores", "facturas", "compras", "devoluciones", "reportes", "exportaciones", "auditoria",
    "mantenimiento", "backups",
];
let django, origen;
const registroDjango = [];
const ruta = url => new URL(url).pathname;
const resultados = [];

function gestionar(...args) {
    const proceso = spawnSync(process.env.PYTHON || "python", ["manage.py", ...args], {
        cwd: raiz, env: entorno, encoding: "utf8",
    });
    assert.equal(proceso.status, 0, proceso.stderr || proceso.stdout);
}

async function iniciar() {
    if (process.env.STOCKEX_ORIGIN) {
        origen = process.env.STOCKEX_ORIGIN;
        return;
    }
    gestionar("migrate", "--noinput", "--verbosity", "0");
    gestionar("shell", "-c", `
from django.contrib.auth.models import User
from django.urls import reverse
from inventario.models import NotificacionUsuario
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
administrador = User.objects.get(username="pos-administrador")
administrador.is_superuser = True
administrador.save(update_fields=["is_superuser"])
vendedor = User.objects.get(username="pos-vendedor-a")
for cuenta, tipo, destino in ((administrador, "soporte_admin", "soporte_admin"),
                               (vendedor, "soporte_propio", "soporte_propios")):
    NotificacionUsuario.objects.create(usuario=cuenta, tipo=tipo, titulo="Aviso sintético de soporte",
        mensaje="Actualización de prueba", url_relacionada=reverse(destino))
`);
    const puerto = createServer();
    await new Promise(resolve => puerto.listen(0, "127.0.0.1", resolve));
    const direccion = "127.0.0.1:" + puerto.address().port;
    await new Promise(resolve => puerto.close(resolve));
    origen = "http://" + direccion;
    django = spawn(process.env.PYTHON || "python", ["manage.py", "runserver", "--noreload", direccion], {cwd: raiz, env: entorno});
    django.stderr.on("data", datos => registroDjango.push(String(datos)));
    for (let i = 0; i < 300 && django.exitCode === null; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Django no inició\n" + registroDjango.slice(-12).join(""));
}

async function configurar(contexto, oscuro) {
    if (process.env.POS_CDN_LOCAL) {
        const locales = new Set(await readdir(process.env.POS_CDN_LOCAL));
        await contexto.route("https://cdn.jsdelivr.net/**", route => {
            const nombre = basename(new URL(route.request().url()).pathname);
            if (!locales.has(nombre)) return route.abort();
            const contentType = nombre.endsWith(".css") ? "text/css" : nombre.endsWith(".js") ? "text/javascript" : "font/woff2";
            return route.fulfill({path: join(process.env.POS_CDN_LOCAL, nombre), contentType});
        });
    }
    await contexto.addInitScript(({noche, servidor}) => {
        if (location.origin !== servidor || window !== top) return;
        localStorage.setItem("primer_uso_favoritos", "true");
        localStorage.setItem("darkMode", String(noche));
        for (const tipo of ["pagehide", "pageshow", "visibilitychange"]) {
            window.addEventListener(tipo, e => console.info("STOCKEX_CICLO", location.pathname, tipo, e.persisted ?? document.visibilityState));
        }
    }, {noche: oscuro, servidor: origen});
}

async function evaluar(browser, motor, dispositivo, opciones, usuario) {
    const movil = Boolean(opciones.hasTouch);
    const contexto = await browser.newContext({...opciones, reducedMotion: "reduce", locale: "es-CL"});
    const admin = usuario === "administrador";
    await configurar(contexto, movil);
    const pagina = await contexto.newPage();
    pagina.setDefaultTimeout(20000);
    const errores = [], trazas = [], ciclo = [], pasos = [];
    const pulsar = elemento => movil ? elemento.tap() : elemento.click();
    const seleccionar = selector => pagina.locator(selector);
    const top = tipo => seleccionar("#stockex-" + tipo + "-panel");
    const campana = () => seleccionar("#stockex-notificaciones-toggle");
    const informe = {motor, dispositivo, usuario, pasos, errores, trazas, ciclo};
    resultados.push(informe);
    function observar(p) {
        p.on("pageerror", error => errores.push(error.name + ": " + error.message.split("\n")[0]));
        p.on("console", m => { if (m.text().startsWith("STOCKEX_CICLO ")) ciclo.push(m.text()); });
        p.on("response", async respuesta => {
            const inicial = respuesta.request();
            if (!inicial.isNavigationRequest() || !respuesta.url().startsWith(origen + "/")) return;
            const redirecciones = [];
            for (let anterior = inicial.redirectedFrom(); anterior; anterior = anterior.redirectedFrom()) {
                redirecciones.unshift(ruta(anterior.url()));
            }
            const headers = await respuesta.allHeaders();
            trazas.push({
                metodo: inicial.method(), ruta: ruta(respuesta.url()), estado: respuesta.status(), redirecciones,
                worker: respuesta.fromServiceWorker(), cache: headers["cache-control"],
            });
        });
    }
    observar(pagina);
    contexto.on("page", observar);
    async function navegar(nombre, destino, accion) {
        const desde = ruta(pagina.url());
        const documento = desde === destino
            ? pagina.waitForEvent("framenavigated", marco => marco === pagina.mainFrame())
            : null;
        await Promise.all([accion(), documento]);
        await pagina.waitForURL(u => u.pathname === destino);
        await pagina.waitForLoadState("domcontentloaded");
        pasos.push({nombre, desde, solicitada: destino, final: ruta(pagina.url())});
        assert.equal(contexto.pages().length, 1, nombre);
    }
    async function seccion(nombre) {
        if (process.env.STOCKEX_TRAZA) console.error(dispositivo, usuario, ruta(pagina.url()), nombre);
        if (movil) await pulsar(seleccionar("#stockex-nav-toggle"));
        const enlace = seleccionar(`#stockex-sidebar a[data-stockex-section="${nombre}"]`);
        if (await enlace.count() === 0) {
            if (movil) await pulsar(seleccionar(".stockex-sidebar-close"));
            return;
        }
        if (!await enlace.evaluate(elemento => elemento.closest("details")?.open ?? true)) {
            await pulsar(enlace.locator("xpath=ancestor::details[1]/summary"));
        }
        const destino = ruta(await enlace.evaluate(a => a.href));
        await navegar(nombre, destino, () => pulsar(enlace));
    }
    async function menu(tipo, enlace, nombre) {
        await pulsar(seleccionar("#stockex-" + tipo + "-toggle"));
        const link = top(tipo).locator(enlace);
        const destino = ruta(await link.evaluate(a => a.href));
        await navegar(nombre, destino, () => pulsar(link));
    }
    async function entrar() {
        await pagina.goto(origen + "/login/");
        await seleccionar("#id_username").fill("pos-" + (admin ? "administrador" : "vendedor-a"));
        await seleccionar("#id_password").fill("Prueba-local-STK04B!");
        await navegar("Ingreso", "/", () => pulsar(seleccionar('button[type="submit"]')));
    }

    async function probarCotizacion() {
        await seccion("cotizaciones");
        await navegar("Nueva cotización", "/cotizaciones/crear/",
            () => pulsar(pagina.getByRole("link", {name: "Nueva cotización"})));
        await seleccionar("#cotizacion-cliente").fill("Cliente sintético");
        await seleccionar("[data-consulta]").fill("Jugo de manzana");
        await pulsar(pagina.getByRole("option").filter({hasText: "Jugo de manzana"}));
        const [guardada] = await Promise.all([
            pagina.waitForResponse(r => r.url().endsWith("/cotizaciones/crear/") && r.request().method() === "POST"),
            pulsar(pagina.getByRole("button", {name: "Guardar cotización"})),
        ]);
        assert.equal(guardada.status(), 201);
        await pagina.getByRole("heading", {name: /Cotización COT-/}).waitFor();
        pasos.push({nombre: "Guardar cotización", final: ruta(pagina.url())});
        const [archivo] = await Promise.all([
            pagina.waitForEvent("download"),
            pulsar(pagina.getByRole("link", {name: "Descargar A4"})),
        ]);
        assert.match(archivo.suggestedFilename(), /^cotizacion_a4_.*\.pdf$/);
        assert.equal((await readFile(await archivo.path())).subarray(0, 4).toString(), "%PDF");
        pasos.push({nombre: "Descargar PDF", final: ruta(pagina.url())});
    }

    try {
        await entrar();
        informe.capacidades = await pagina.evaluate(() => ({
            worker: Boolean(navigator.serviceWorker?.controller), locks: Boolean(navigator.locks),
            plazo: Boolean(AbortSignal.timeout), combinado: Boolean(AbortSignal.any),
            indexedDB: Boolean(window.indexedDB), crypto: Boolean(crypto.subtle),
            inert: "inert" in HTMLElement.prototype, dialogo: Boolean(HTMLDialogElement.prototype.showModal),
            canal: Boolean(window.BroadcastChannel), cookieStore: Boolean(window.cookieStore),
        }));
        assert.equal(informe.capacidades.worker, false);
        assert.equal(await pagina.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length), 0);
        if (process.env.STOCKEX_CASO === "formularios") {
            await probarCotizacion();
            assert.deepEqual(errores, []);
            return;
        }
        await menu("notificaciones", "a.stockex-notification-item", "Campana desde Inicio");
        for (const nombre of recorrido) {
            if (nombre !== "inicio" || ruta(pagina.url()) !== "/") await seccion(nombre);
        }
        await seccion("pos");
        await menu("notificaciones", "a.stockex-notification-item", "Campana desde POS");
        await menu("notificaciones", "[data-notificaciones-todas]", "Ver todas");
        const detalle = seleccionar("#stockex-notificaciones a").first();
        await navegar("Centro → Ver", ruta(await detalle.evaluate(a => a.href)), () => pulsar(detalle));
        await menu("soporte", 'a[href="/ayuda/mis-reportes/"]', "Mis reportes");
        await menu("soporte", admin ? 'a[href="/ayuda/mesa/"]' : 'a[href="/ayuda/"]', "Soporte");
        await menu("cuenta", 'a[href="/favoritos/"]', "Favoritos");
        await seleccionar("#main-content").focus();
        await navegar("Atajo v", "/pos/", () => pagina.keyboard.press("v"));
        await navegar("Historial desde POS", "/ventas/", () => pulsar(seleccionar('main a[data-consulta-operativa][href="/ventas/"]').first()));
        await seccion("pos");
        await pulsar(seleccionar('label[for="pos-modo-rapida"]'));
        await seleccionar("#pos-monto").fill("740");
        await pulsar(campana());
        await pulsar(top("notificaciones").locator("a.stockex-notification-item"));
        const consulta = seleccionar("#stockex-consulta-operativa");
        await consulta.locator("[data-consulta-contenido] h1").waitFor();
        assert.equal(ruta(pagina.url()), "/pos/");
        if (capturas) {
            await mkdir(capturas, {recursive: true});
            await pagina.screenshot({path: join(capturas, `${motor}-${dispositivo}-${usuario}-consulta.png`)});
        }
        await pulsar(consulta.getByRole("button", {name: "Volver a la operación"}));
        assert.equal(await seleccionar("#pos-monto").inputValue(), "740");
        await pulsar(seleccionar('label[for="pos-modo-detallada"]'));
        await seleccionar("[data-consulta]").fill("Jugo de manzana");
        await pulsar(pagina.getByRole("option").filter({hasText: "Jugo de manzana"}));
        const cantidad = pagina.getByRole("textbox", {name: "Cantidad de Jugo de manzana"});
        await cantidad.fill("2");
        await pulsar(campana());
        await pulsar(top("notificaciones").locator("[data-notificaciones-todas]"));
        await consulta.getByRole("heading", {name: "Notificaciones"}).waitFor();
        await pulsar(consulta.getByRole("button", {name: "Volver a la operación"}));
        assert.equal(await cantidad.inputValue(), "2");
        await pulsar(pagina.getByRole("button", {name: "Quitar Jugo de manzana"}));
        await pulsar(seleccionar('label[for="pos-modo-rapida"]'));
        await seleccionar("#pos-monto").fill("");
        for (const nombre of admin ? administrativos : recorrido.slice(0, -1)) await seccion(nombre);
        for (const nombre of [...recorrido, ...recorrido.slice(0, 6).reverse()]) await seccion(nombre);
        await seccion("fiados");
        await seleccionar("#fiados-buscar").fill("sintético");
        await navegar("Filtro GET", "/fiados/", () => pulsar(seleccionar('main form[method="get"] button[type="submit"]').first()));
        await pagina.waitForURL(u => u.searchParams.get("q") === "sintético");

        await probarCotizacion();
        const secundaria = await contexto.newPage();
        await secundaria.goto(origen + "/productos/");
        assert.equal(ruta(secundaria.url()), "/productos/");
        await secundaria.close();
        assert.match(ruta(pagina.url()), /^\/cotizaciones\/\d+\/$/);
        assert.ok(pasos.length >= 30, String(pasos.length));
        assert.deepEqual(errores, []);
    } catch (error) {
        informe.estado = await pagina.evaluate(() => ({
            ruta: location.pathname, oculta: document.hidden,
            comprobacion: document.body.getAttribute("data-stockex-sesion-pendiente"),
            sinConexion: !document.querySelector("#stockex-sesion-sin-conexion")?.hidden,
        })).catch(() => null);
        throw error;
    } finally {
        await contexto.close();
    }
}

try {
    await iniciar();
    for (const motor of motores) {
        const tipo = motor === "edge" ? pw.chromium : pw[motor];
        const browser = await tipo.launch(motor === "edge" ? {
            channel: "msedge", executablePath: process.env.EDGE_PATH,
        } :
            motor === "chromium" ? {executablePath: process.env.CHROMIUM_PATH} : {});
        try {
            const perfiles = [["escritorio", {}]];
            if (motor === "chromium") perfiles.push(["android", pw.devices["Pixel 7"]]);
            if (motor === "webkit") perfiles.push(["iphone", pw.devices["iPhone 13"]]);
            for (const [dispositivo, opciones] of perfiles) {
                if (process.env.STOCKEX_DISPOSITIVO && dispositivo !== process.env.STOCKEX_DISPOSITIVO) continue;
                for (const usuario of ["administrador", "vendedor-a"]) {
                    if (process.env.STOCKEX_USUARIO && usuario !== process.env.STOCKEX_USUARIO) continue;
                    try {
                        await evaluar(browser, motor, dispositivo, opciones, usuario);
                    } catch (error) {
                        resultados.at(-1).fallo = error.stack;
                        process.exitCode = 1;
                    }
                }
            }
        } finally {
            await browser.close();
        }
    }
} finally {
    for (const informe of resultados) console.log(JSON.stringify(informe));
    if (django) {
        django.kill("SIGTERM");
        if (django.exitCode === null && django.signalCode === null) await new Promise(resolve => django.once("exit", resolve));
    }
    await rm(temporal, {recursive: true, force: true});
}
