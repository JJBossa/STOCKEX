import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {randomBytes, randomUUID} from "node:crypto";
import {mkdtemp, rm} from "node:fs/promises";
import {createServer, request} from "node:http";
import {createRequire} from "node:module";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const temporal = await mkdtemp(join(tmpdir(), "stk10d1b-complemento-"));
const perfil = join(temporal, "perfil");
const nativo = process.env.STOCKEX_BROWSER_NATIVE === "1";
const python = process.env.PYTHON || "python";
const env = {...process.env, PATH: process.env.PYTHON ? join(python, "..") + ":" + process.env.PATH : process.env.PATH,
    DEBUG: "True", SECRET_KEY: randomBytes(40).toString("hex"), ALLOWED_HOSTS: "127.0.0.1",
    DATABASE_URL: "sqlite:///" + join(temporal, "stockex.sqlite3")};
const vendedor = "pos-vendedor-a";
const admin = "pos-administrador";
const clave = "Prueba-local-STK04B!";
const pos = "/pos/";
const estadoCaja = "/pos/estado-caja/";
const registrar = "/pos/registrar-venta/";
const resumen = [];
const rutas = new Map();
let pasarelaLocal, origen, puertoDjango, gunicorn, contexto;

function gestionar(...args) {
    const resultado = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env, encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.stderr || resultado.stdout);
    return resultado.stdout.trim().split("\n").at(-1);
}
const bd = codigo => gestionar("shell", "-c", codigo);
const evidencia = texto => console.log("OK " + texto);

async function escuchar(servidor) {
    await new Promise(resolve => servidor.listen(0, "127.0.0.1", resolve));
    return servidor.address().port;
}

async function iniciarDjango() {
    gunicorn = spawn(python, ["-m", "control_stock.arranque_web", "--bind",
        "127.0.0.1:" + puertoDjango, "--workers", "2", "--threads", "2", "--no-control-socket", "--access-logfile", "-",
        "--access-logformat", "%(p)s %(r)s %(s)s"],
    {cwd: raiz, env});
    for (const canal of [gunicorn.stdout, gunicorn.stderr]) canal.on("data", bytes => resumen.push(String(bytes)));
    for (let i = 0; i < 120; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        if (gunicorn.exitCode !== null) break;
        await esperar(100);
    }
    throw new Error("Gunicorn no inició");
}

async function pararDjango() {
    if (gunicorn?.exitCode === null && gunicorn.signalCode === null) {
        const terminado = new Promise(resolve => gunicorn.once("exit", resolve));
        gunicorn.kill("SIGTERM");
        await terminado;
    }
}

function desconectar(salida) {
    setTimeout(() => salida.destroy(), 20);
}

function pasarela(entrada, salida) {
    const ruta = new URL(entrada.url, "http://localhost").pathname;
    const cortar = entrada.method === "POST" && rutas.get(ruta);
    if (cortar) rutas.delete(ruta);
    if (cortar?.modo === "sin-envio") {
        salida.writeHead(503, {"Content-Type": "text/plain", "Content-Length": "64"});
        salida.flushHeaders();
        desconectar(salida);
        cortar.resolver();
        return;
    }
    const reenvio = request({hostname: "127.0.0.1", port: puertoDjango, agent: false, path: entrada.url,
        method: entrada.method, headers: entrada.headers}, respuesta => {
        if (cortar?.modo === "sin-respuesta") {
            respuesta.resume();
            respuesta.once("end", async () => {
                assert.equal(respuesta.statusCode, cortar.estado);
                cortar.resolver();
                await cortar.entregar;
                salida.writeHead(respuesta.statusCode, {...respuesta.headers, "content-length": "4096"});
                salida.write("{");
                salida.flushHeaders();
                desconectar(salida);
            });
            return;
        }
        salida.writeHead(respuesta.statusCode, respuesta.headers);
        respuesta.pipe(salida);
    });
    reenvio.on("error", () => {
        if (!salida.headersSent) salida.writeHead(503);
        salida.end();
    });
    entrada.pipe(reenvio);
}

function interrumpir(ruta, modo, estado) {
    let resolver, liberar;
    const procesada = new Promise(resolve => { resolver = resolve; });
    const entregar = new Promise(resolve => { liberar = resolve; });
    rutas.set(ruta, {modo, estado, resolver, entregar});
    return {procesada, liberar};
}

async function iniciarChromium() {
    contexto = await chromium.launchPersistentContext(perfil, {
        executablePath: process.env.CHROMIUM_PATH, headless: !nativo, locale: "es-CL", args: ["--no-sandbox", "--lang=en-US"],
    });
    contexto.setDefaultTimeout(15000);
    if (process.env.POS_CDN_LOCAL) {
        await contexto.route("https://cdn.jsdelivr.net/**", ruta => {
            const nombre = basename(new URL(ruta.request().url()).pathname);
            const tipo = nombre.endsWith(".css") ? "text/css" : nombre.endsWith(".js") ? "text/javascript" : "font/woff2";
            return ruta.fulfill({path: join(process.env.POS_CDN_LOCAL, nombre), contentType: tipo,
                headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }

}

async function login(pagina, cuenta) {
    await pagina.goto(origen + "/login/");
    await pagina.getByLabel("Usuario", {exact: true}).fill(cuenta);
    await pagina.getByLabel("Contraseña", {exact: true}).fill(clave);
    await Promise.all([pagina.waitForURL(url => url.pathname !== "/login/", {waitUntil: "domcontentloaded"}),
        pagina.getByRole("button", {name: "Iniciar sesión", exact: true}).click()]);
}

async function abrir(pagina, ruta) {
    const respuesta = await pagina.goto(origen + ruta);
    assert.equal(respuesta.status(), 200, ruta);
    assert.equal(new URL(pagina.url()).pathname, ruta);
}

async function loginVisible(pagina) {
    await pagina.getByRole("heading", {name: "Iniciar sesión", exact: true}).waitFor();
    assert.equal(await pagina.locator('meta[name="stockex-recuperacion"], [data-punto-venta]').count(), 0);
}

function caja(pagina) {
    return pagina.evaluate(async ruta => (await fetch(ruta)).json(), estadoCaja);
}

function teclado(...teclas) {
    const resultado = spawnSync("xdotool", teclas, {encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.stderr || resultado.error?.message);
    return resultado.stdout.trim();
}

try {
    gestionar("migrate", "--noinput", "--verbosity", "0");
    const cfg = JSON.parse(bd(`
import json
from django.contrib.auth.models import User
from inventario.models import Almacen, NotificacionUsuario, Producto, Proveedor, StockAlmacen
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
a = User.objects.get(username="pos-administrador")
b = User.objects.get(username="pos-vendedor-b")
o = Almacen.objects.create(nombre="Origen sintético", codigo="ORI")
d = Almacen.objects.create(nombre="Destino sintético", codigo="DES")
p = Producto.objects.get(sku="000020")
StockAlmacen.objects.create(almacen=o, producto=p, cantidad=4)
p2 = Proveedor.objects.create(nombre="Proveedor sintético")
for titulo in ("Primera sintética", "Segunda sintética"):
    NotificacionUsuario.objects.create(usuario=a, titulo=titulo, mensaje="Prueba local", tipo="stock_bajo")
NotificacionUsuario.objects.create(usuario=b, titulo="Ajena sintética", mensaje="Prueba local", tipo="stock_bajo")
print(json.dumps({"origen": str(o.pk), "destino": str(d.pk), "producto": str(p.pk), "proveedor": p2.pk}))
`));
    const reserva = createServer();
    puertoDjango = await escuchar(reserva);
    await new Promise(resolve => reserva.close(resolve));
    pasarelaLocal = createServer(pasarela);
    origen = "http://127.0.0.1:" + await escuchar(pasarelaLocal);
    await iniciarDjango();
    await iniciarChromium();
    let pagina = contexto.pages()[0];
    await login(pagina, vendedor);
    await abrir(pagina, pos);
    const idCaja = (await caja(pagina)).sesion_caja_id;
    assert.ok(idCaja);
    if (nativo) {
        await pagina.bringToFront();
        for (const tecla of ["F5", "ctrl+r", "ctrl+shift+r"]) {
            const recarga = pagina.waitForNavigation({waitUntil: "domcontentloaded"});
            teclado("key", tecla);
            await recarga;
            assert.equal(new URL(pagina.url()).pathname, pos);
            assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
        }
    } else await pagina.reload();
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    await pagina.getByRole("link", {name: "Caja", exact: true}).first().click();
    await pagina.waitForURL(origen + "/caja/");
    await pagina.goBack();
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);

    const nueva = await contexto.newPage();
    await nueva.goto(origen + pos);
    assert.equal((await caja(nueva)).sesion_caja_id, idCaja);
    assert.equal(await contexto.request.post(origen + registrar).then(r => r.status()), 403);
    await nueva.close();
    const duplicadaEvento = contexto.waitForEvent("page");
    await pagina.evaluate(() => sessionStorage.setItem("stockex-prueba-duplicada", "dato de la pestaña"));
    if (nativo) {
        await pagina.bringToFront();
        const ventana = teclado("search", "--onlyvisible", "--class", "chromium").split("\n").at(-1);
        teclado("mousemove", "--window", ventana, "120", "22", "click", "3");
        teclado("key", "d");
    } else await pagina.evaluate(ruta => open(ruta), origen + pos);
    const duplicada = await duplicadaEvento;
    await duplicada.waitForURL(origen + pos);
    assert.equal(await duplicada.evaluate(() => sessionStorage.getItem("stockex-prueba-duplicada")), "dato de la pestaña");
    assert.equal((await caja(duplicada)).sesion_caja_id, idCaja);
    await duplicada.close();
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    evidencia((nativo ? "F5, Ctrl+R y Ctrl+Mayús+R" : "Recarga de Chromium")
        + ", navegación, URL privada directa, duplicación y cierre de pestaña secundaria");

    await pagina.clock.install();
    await pagina.clock.fastForward(8 * 60 * 60 * 1000);
    assert.equal(await pagina.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length), 0);
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    await Promise.all(Array.from({length: 16}, () => caja(pagina).then(c => assert.equal(c.sesion_caja_id, idCaja))));
    const hijos = () => spawnSync("ps", ["--ppid", String(gunicorn.pid), "-o", "pid="],
        {encoding: "utf8"}).stdout.trim().split(/\s+/).map(Number);
    const trabajadores = hijos();
    assert.equal(trabajadores.length, 2);
    for (const trabajador of trabajadores) {
        process.kill(trabajador, "SIGSTOP");
        try {
            assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
        } finally {
            process.kill(trabajador, "SIGCONT");
        }
    }
    const pidLecturas = new Set([...resumen.join("").matchAll(/<(\d+)> GET \/pos\/estado-caja\/ HTTP\/1.1 200/g)]
        .map(resultado => Number(resultado[1])));
    assert.ok(trabajadores.every(pid => pidLecturas.has(pid)), "Ambos trabajadores validaron la sesión");
    process.kill(trabajadores[0], "SIGTERM");
    for (let i = 0; i < 75 && (hijos().length !== 2 || hijos().includes(trabajadores[0])); i++) await esperar(75);
    assert.equal(hijos().length, 2);
    assert.ok(!hijos().includes(trabajadores[0]));
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    evidencia("ocho horas simuladas, registro vacío de trabajadores web y reciclaje individual en Gunicorn con dos trabajadores");

    const monto = pagina.locator("#pos-monto");
    const vender = pagina.locator("#pos-registrar");
    await monto.fill("2345");
    const perdida = interrumpir(registrar, "sin-respuesta", 201);
    await vender.click();
    await pagina.locator("#pos-confirmar").click();
    await perdida.procesada;
    perdida.liberar();
    await pagina.getByText("No se pudo verificar el resultado.", {exact: false}).waitFor();
    const ventas = () => Number(bd("from inventario.models import Venta; print(Venta.objects.filter(total=2345).count())"));
    assert.equal(ventas(), 1);

    const ancla = await contexto.newPage();
    await ancla.goto("about:blank");
    await pagina.close();
    if (nativo) {
        const restauracion = contexto.waitForEvent("page");
        await ancla.bringToFront();
        teclado("key", "ctrl+shift+t");
        pagina = await restauracion;
        await pagina.waitForURL(origen + pos);
        assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
        await pagina.close();
    }
    pagina = await contexto.newPage();
    await abrir(pagina, pos);
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    await contexto.close();

    await iniciarChromium();
    pagina = contexto.pages()[0];
    await pagina.goto(origen + pos);
    if (new URL(pagina.url()).pathname !== "/login/") {
        await pagina.locator('form[action$="/logout/"]').evaluate(form => form.requestSubmit());
    }
    await loginVisible(pagina);
    await login(pagina, "pos-vendedor-b");
    await abrir(pagina, pos);
    assert.equal(await pagina.getByText("Hay una venta pendiente.", {exact: false}).isVisible(), false);
    await pagina.locator('form[action$="/logout/"]').evaluate(form => form.requestSubmit());
    await loginVisible(pagina);
    await login(pagina, vendedor);
    await abrir(pagina, pos);
    await pagina.getByText("Hay una venta pendiente.", {exact: false}).waitFor();
    assert.equal(await pagina.locator("#pos-monto").inputValue(), "2.345");
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    evidencia("cierre de última pestaña, reapertura del navegador y recuperación exclusiva por cuenta"
        + (nativo ? ", incluida la restauración con Ctrl+Mayús+T" : ""));

    await pararDjango();
    await iniciarDjango();
    const invalidada = await pagina.evaluate(async ({ruta, sesion, id}) => {
        const respuesta = await fetch(ruta, {method: "POST", headers: {
            "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content,
            "X-Stockex-Account": document.querySelector("[data-punto-venta]").dataset.usuario,
            "Content-Type": "application/json", "Idempotency-Key": id,
        }, body: JSON.stringify({modalidad: "rapida", monto: 9922, metodo_pago: "efectivo", sesion_caja_id: sesion})});
        return respuesta.redirected && new URL(respuesta.url).pathname === "/login/" ? 302 : respuesta.status;
    }, {ruta: registrar, sesion: idCaja, id: randomUUID()});
    assert.ok([302, 403].includes(invalidada));
    assert.equal(ventas(), 1);
    await pagina.reload();
    await loginVisible(pagina);
    await pagina.goBack();
    await loginVisible(pagina);
    await login(pagina, vendedor);
    await abrir(pagina, pos);
    await pagina.getByText("Hay una venta pendiente.", {exact: false}).waitFor();
    await pagina.locator("#pos-registrar").click();
    await pagina.getByText("Ya estaba registrada", {exact: false}).waitFor();
    assert.equal(ventas(), 1);
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    evidencia("reinicio integral del servicio, rechazo de escritura e historial, misma caja y venta recuperada sin duplicar");

    await contexto.setOffline(true);
    await pagina.evaluate(() => {
        for (const valor of [true, false]) {
            Object.defineProperty(document, "hidden", {value: valor, configurable: true});
            document.dispatchEvent(new Event("visibilitychange"));
        }
    });
    await pagina.locator("#stockex-sesion-sin-conexion").waitFor();
    assert.equal(await pagina.locator("main").isVisible(), false);
    await contexto.setOffline(false);
    await pagina.locator("main").waitFor();
    assert.equal((await caja(pagina)).sesion_caja_id, idCaja);
    evidencia("pérdida y recuperación de red con sesión activa");

    const gestion = await contexto.newPage();
    await abrir(gestion, pos);
    await gestion.locator('form[action$="/logout/"]').evaluate(form => form.requestSubmit());
    await loginVisible(gestion);
    await login(gestion, admin);
    const transferencia = "/almacenes/transferencia/crear/";
    await abrir(gestion, transferencia);
    await gestion.locator("#selectAlmacenOrigen").selectOption(cfg.origen);
    assert.equal(await gestion.locator(`#selectAlmacenDestino option[value="${cfg.origen}"]`).isDisabled(), true);
    await gestion.locator("#selectAlmacenDestino").selectOption(cfg.destino);
    const crear = gestion.getByRole("button", {name: "Crear Transferencia"});
    await crear.click();
    await gestion.getByText("Agrega al menos un producto a la transferencia.").waitFor();
    const producto = gestion.locator("#selectProducto");
    const unidades = gestion.locator("#inputCantidad");
    const agregar = gestion.locator("#transferencia-agregar");
    await producto.selectOption(cfg.producto);
    await unidades.fill("0");
    await agregar.click();
    await gestion.getByText("Ingresa una cantidad entera dentro del rango permitido.").waitFor();
    await unidades.fill("5");
    await agregar.click();
    await producto.selectOption(cfg.producto);
    await agregar.click();
    await gestion.getByText("El producto ya está en la lista.").waitFor();
    await gestion.getByLabel("Notas").fill("Conserva estos datos.");
    await crear.click();
    await gestion.getByText(/Stock insuficiente de Jugo de manzana/).waitFor();
    assert.equal(await gestion.getByLabel("Notas").inputValue(), "Conserva estos datos.");
    assert.match(await gestion.locator("#listaProductos").textContent(), /Jugo de manzana5/);
    evidencia("transferencia vacía, almacenes incompatibles, producto duplicado, cantidad inválida y rechazo con líneas conservadas");

    await abrir(gestion, "/proveedores/");
    const editar = gestion.getByRole("button", {name: "Editar proveedor Proveedor sintético"});
    await editar.click();
    const modal = gestion.locator(`#editarModal${cfg.proveedor}`);
    await modal.getByLabel("Nombre del Proveedor").fill("Proveedor corregido");
    await modal.getByLabel("Email").fill("inválido");
    await modal.locator("form").evaluate(form => { form.noValidate = true; });
    await modal.getByRole("button", {name: "Guardar Cambios"}).click();
    await modal.waitFor();
    const errorEmail = modal.locator(`#proveedor-${cfg.proveedor}-email_error`);
    await errorEmail.waitFor();
    assert.match(await errorEmail.textContent(), /correo/i);
    assert.equal(await modal.getByLabel("Nombre del Proveedor").inputValue(), "Proveedor corregido");
    assert.equal(await gestion.locator(":focus").getAttribute("id"), `proveedor-${cfg.proveedor}-email`);
    assert.equal(await gestion.locator("#id_nombre").inputValue(), "");
    await modal.getByLabel("Email").fill("proveedor@example.test");
    await modal.getByRole("button", {name: "Guardar Cambios"}).click();
    await gestion.getByText("Proveedor corregido", {exact: true}).waitFor();
    assert.equal(bd("from inventario.models import Proveedor; print(Proveedor.objects.count())"), "1");
    evidencia("edición rechazada reabre el diálogo, enfoca el error y corrige el mismo proveedor");

    await abrir(gestion, "/notificaciones/");
    const fila = gestion.locator(".list-group-item").filter({hasText: "Primera sintética"});
    const individual = fila.getByRole("button", {name: "Marcar Leída"});
    const rutaIndividual = await individual.getAttribute("data-notificacion-marcar");
    const duda = interrumpir(rutaIndividual, "sin-respuesta", 200);
    await individual.click();
    await duda.procesada;
    const ocupado = fila.getByRole("button", {name: "Marcando…"});
    assert.equal(await ocupado.getAttribute("aria-disabled"), "true");
    assert.equal(await fila.locator("[data-notificacion-nueva]").isVisible(), true);
    await ocupado.evaluate(boton => boton.click());
    duda.liberar();
    await gestion.getByRole("alert").filter({hasText: "No pudimos confirmar el cambio"}).waitFor();
    await individual.click();
    await fila.locator("[data-notificacion-nueva]").waitFor({state: "detached"});
    assert.equal(await gestion.locator("[data-notificacion-contador] strong").textContent(), "1");
    const todas = gestion.getByRole("button", {name: "Marcar todas como leídas"});
    const sinRed = interrumpir("/notificaciones/marcar-todas-leidas/", "sin-envio");
    await todas.click();
    await sinRed.procesada;
    await gestion.getByRole("alert").filter({hasText: "No pudimos confirmar el cambio"}).waitFor();
    assert.equal(await gestion.locator("[data-notificacion-contador] strong").textContent(), "1");
    await todas.click();
    await gestion.locator("[data-notificacion-todas]").waitFor({state: "detached"});
    assert.equal(await gestion.locator("[data-notificacion-nueva]").count(), 0);
    assert.equal(bd("from inventario.models import NotificacionUsuario; print(NotificacionUsuario.objects.get(titulo='Ajena sintética').leida)"), "False");
    evidencia("notificación individual con respuesta perdida, error de conexión masivo y reintentos aislados");

    console.log("Chromium real, dos trabajadores de Gunicorn y SQLite en archivo");
} catch (error) {
    console.error(resumen.join("").split("\n").slice(-45).join("\n"));
    throw error;
} finally {
    await contexto?.close().catch(() => {});
    await pararDjango();
    pasarelaLocal?.close();
    await rm(temporal, {recursive: true, force: true});
}
