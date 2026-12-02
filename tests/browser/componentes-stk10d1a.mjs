import assert from "node:assert/strict";
import {randomBytes} from "node:crypto";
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
const tmp = await mkdtemp(join(tmpdir(), "stk10d1a-"));
const env = {
    ...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    SECRET_KEY: randomBytes(40).toString("hex"), DATABASE_URL: "sqlite:///" + join(tmp, "prueba.sqlite3"),
    CIERRE_CORREO_HABILITADO: "false", LIMPIEZA_DATOS_PRUEBA_HABILITADA: "false",
};
const python = process.env.PYTHON || "python";
const capturas = process.env.STOCKEX_CAPTURAS;
const rutaCotizaciones = "/cotizaciones/crear/";
const admin = "pos-administrador";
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
    django("shell", "-c", "from tests.browser.punto_venta_django import preparar_datos; "
        + "from inventario.models import Proveedor; preparar_datos(con_caja=False); "
        + "Proveedor.objects.create(nombre='Proveedor sintético STK-10D1A')");
    const puerto = createServer();
    await new Promise(resolve => puerto.listen(0, "127.0.0.1", resolve));
    const host = `127.0.0.1:${puerto.address().port}`;
    await new Promise(resolve => puerto.close(resolve));
    origen = "http://" + host;
    server = spawn(python, ["manage.py", "runserver", "--noreload", host], {cwd: repo, env, stdio: "ignore"});
    for (let intento = 0; intento < 100; intento++) {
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

async function revisarCierre(pagina) {
    await pagina.locator("#caja-contado").fill("1000");
    await pagina.getByRole("button", {name: "Revisar cierre"}).click();
    const dialogo = pagina.getByRole("dialog", {name: "Cerrar caja"});
    await dialogo.waitFor();
    return dialogo;
}

async function geometria(dialogo) {
    return dialogo.evaluate(el => {
        const {x, y, width, height} = el.getBoundingClientRect();
        const cuerpo = el.querySelector(".stockex-dialogo-cuerpo");
        const acciones = el.querySelector(".stockex-dialogo-acciones").getBoundingClientRect();
        return {
            x, y, width, height, ancho: innerWidth, alto: innerHeight,
            accionesAbajo: acciones.bottom, desplazamiento: cuerpo.scrollHeight - cuerpo.clientHeight,
            estilo: getComputedStyle(el).position,
        };
    });
}

try {
    await iniciar();
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    const escritorio = await contexto({viewport: {width: 1366, height: 850}, timezoneId: "Asia/Tokyo"});
    const pagina = await escritorio.newPage();
    await iniciarSesion(pagina, admin);
    await pagina.goto(origen + "/caja/");
    await pagina.locator("#caja-inicial").fill("1000");
    await pagina.getByRole("button", {name: "Abrir caja", exact: true}).click();
    await pagina.getByRole("dialog", {name: "Abrir caja"}).getByText(/\$1\.000/).waitFor();
    await foto(pagina, "confirmacion-apertura");
    await pagina.getByRole("button", {name: "Confirmar apertura", exact: true}).click();
    const dialogo = await revisarCierre(pagina);
    const corto = await geometria(dialogo);
    assert.equal(corto.estilo, "fixed");
    assert.ok(corto.height < 390 && corto.width <= 544, JSON.stringify(corto));
    assert.ok(Math.abs((corto.alto - corto.height) / 2 - corto.y) <= 1);
    assert.equal(corto.desplazamiento, 0);
    assert.equal(await pagina.locator(":focus").textContent(), "Cancelar");
    assert.match(await dialogo.locator("#caja-revision-sesion").textContent(), /^#\d+$/);
    assert.equal(await dialogo.locator("#caja-revision-contado").textContent(), "$1.000");
    assert.equal(await dialogo.locator("#caja-revision-esperado").textContent(), "$1.000");
    assert.equal(await dialogo.locator("#caja-revision-diferencia").textContent(), "$0");
    assert.equal(await dialogo.locator("#caja-revision-conciliacion").textContent(), "Caja cuadrada");
    assert.match(await dialogo.textContent(), /cierre es permanente/);
    await foto(pagina, "03-cierre-despues");
    await pagina.keyboard.press("Escape");
    assert.equal(await dialogo.isVisible(), false);
    assert.equal(await pagina.locator(":focus").textContent(), "Revisar cierre");

    await pagina.setViewportSize({width: 390, height: 520});
    await pagina.evaluate(() => document.getElementById("dark-mode-toggle").click());
    await revisarCierre(pagina);
    assert.equal(await pagina.locator("html").getAttribute("data-bs-theme"), "dark");
    await foto(pagina, "04-cierre-movil-oscuro");
    await pagina.setViewportSize({width: 320, height: 280});
    const cuerpo = dialogo.locator(".stockex-dialogo-cuerpo");
    await cuerpo.evaluate(el => {
        const texto = document.createElement("p");
        texto.textContent = "Explicación de prueba para verificar el desplazamiento. ".repeat(65);
        el.append(texto);
    });
    const extenso = await geometria(dialogo);
    assert.ok(extenso.desplazamiento > 200, JSON.stringify(extenso));
    assert.ok(extenso.accionesAbajo < extenso.alto && extenso.y >= 15 && extenso.x >= 15);
    const aceptar = dialogo.getByRole("button", {name: "Cerrar caja", exact: true});
    for (let paso = 0; paso < 4 && !(await aceptar.evaluate(el => el === document.activeElement)); paso++) {
        await pagina.keyboard.press("Tab");
    }
    assert.equal(await aceptar.evaluate(el => el === document.activeElement), true);
    await foto(pagina, "05-cierre-contenido-extenso");
    await dialogo.getByRole("button", {name: "Cancelar"}).click();
    assert.equal(await dialogo.isVisible(), false);
    console.log("OK cierre centrado y ajustado, foco seguro, Escape, acciones visibles en 320×280 y tema oscuro", corto.height);

    await pagina.setViewportSize({width: 1366, height: 850});
    await pagina.evaluate(() => document.getElementById("dark-mode-toggle").click());
    await pagina.clock.install({time: new Date()});
    await pagina.goto(origen + rutaCotizaciones);
    const fecha = pagina.getByLabel("Válida hasta");
    await fecha.waitFor();
    const {min, valor} = await fecha.evaluate(el => ({min: el.min, valor: el.value}));
    const siete = new Date(Date.parse(min) + 7 * 86_400_000).toISOString().slice(0, 10);
    assert.equal(valor, siete);
    assert.equal(await fecha.getAttribute("type"), "date");
    await fecha.fill(min);
    await fecha.click();
    await fecha.evaluate(el => el.showPicker());
    await pagina.keyboard.press("ArrowLeft");
    await pagina.keyboard.press("Enter");
    assert.equal(await fecha.inputValue(), min);
    await pagina.keyboard.press("Escape");
    await fecha.click();
    await fecha.evaluate(el => el.showPicker());
    await pagina.keyboard.press("ArrowRight");
    await pagina.keyboard.press("Enter");
    assert.equal(await fecha.inputValue(), new Date(Date.parse(min) + 86_400_000).toISOString().slice(0, 10));
    await fecha.fill("2020-01-01");
    const avisoFecha = pagina.locator("#cotizacion-vencimiento-error-campo");
    assert.match(await avisoFecha.textContent(), /hora de Chile/);
    assert.equal(await fecha.getAttribute("aria-invalid"), "true");
    assert.equal(await fecha.inputValue(), "2020-01-01");
    await foto(pagina, "06-cotizacion-despues");

    await pagina.getByLabel("Nombre del cliente").fill("Cliente de prueba");
    await pagina.locator("[data-consulta]").fill("000019");
    await pagina.getByRole("option").filter({hasText: "Agua con gas"}).click();
    const cantidad = pagina.getByLabel(/Cantidad de Agua con gas/);
    await cantidad.fill("1.5");
    const errorCantidad = pagina.locator(`#${await cantidad.getAttribute("id")}-error-campo`);
    assert.match(await errorCantidad.textContent(), /número entero/);
    assert.equal(await pagina.locator("#cotizacion-total").textContent(), "—");
    await cantidad.fill("1");
    const descuento = pagina.getByLabel(/Descuento autorizado/);
    await descuento.fill(String(Number(await descuento.getAttribute("max")) + 1));
    assert.match(await pagina.locator("#cotizacion-descuento-error-campo").textContent(), /superar el subtotal/);
    await descuento.fill("0");
    const posts = [];
    pagina.on("request", peticion => {
        if (peticion.method() === "POST" && peticion.url().endsWith(rutaCotizaciones)) posts.push(peticion);
    });
    await pagina.getByRole("button", {name: "Guardar cotización"}).click();
    assert.equal(posts.length, 0);
    assert.equal(await cantidad.inputValue(), "1");

    await pagina.clock.setSystemTime(new Date("2031-01-10T02:59:50Z"));
    await fecha.fill("2031-01-09");
    assert.equal(await fecha.getAttribute("min"), "2031-01-09");
    assert.equal(await avisoFecha.textContent(), "");
    await pagina.clock.fastForward(31_000);
    assert.equal(await fecha.getAttribute("min"), "2031-01-10");
    assert.equal(await fecha.inputValue(), "2031-01-09");
    assert.match(await avisoFecha.textContent(), /hora de Chile/);
    await pagina.getByRole("button", {name: "Guardar cotización"}).click();
    assert.equal(posts.length, 0);
    await fecha.fill("2031-01-10");
    assert.equal(await fecha.evaluate(el => el.validity.valid), true);
    assert.equal(await avisoFecha.textContent(), "");
    console.log("OK mínimo civil, +7 días, calendario que limita la selección, cantidad, descuento y medianoche en Santiago");

    const movil = await contexto({
        viewport: {width: 390, height: 700}, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    });
    const telefono = await movil.newPage();
    await iniciarSesion(telefono, admin);
    await telefono.goto(origen + rutaCotizaciones);
    const fechaMovil = telefono.getByLabel("Válida hasta");
    await fechaMovil.fill("2020-01-01");
    assert.equal(await fechaMovil.getAttribute("aria-invalid"), "true");
    await foto(telefono, "07-cotizacion-movil");
    await telefono.goto(origen + "/estadisticas/");
    await telefono.getByLabel("Período", {exact: true}).selectOption("personalizado");
    const inicio = telefono.getByLabel("Desde");
    const fin = telefono.getByLabel("Hasta");
    await inicio.fill("2020-01-05");
    await fin.fill("2020-01-02");
    assert.equal(await fin.getAttribute("min"), "2020-01-05");
    await telefono.getByRole("button", {name: "Aplicar filtros"}).click();
    assert.equal(telefono.url(), origen + "/estadisticas/");
    assert.match(await telefono.locator("#id_fecha_hasta-error-campo").textContent(), /igual o posterior/);
    await fin.fill("2020-01-05");
    await Promise.all([
        telefono.waitForURL("**/estadisticas/?periodo=personalizado&fecha_desde=2020-01-05&fecha_hasta=2020-01-05&*"),
        telefono.getByRole("button", {name: "Aplicar filtros"}).click(),
    ]);
    await telefono.goto(origen + "/movimientos/?fecha_desde=2020-01-05&fecha_hasta=2020-01-02").then(respuesta => {
        assert.equal(respuesta.status(), 400);
    });
    assert.match(await telefono.getByRole("alert").textContent(), /igual o posterior/);
    console.log("OK fecha móvil, rango histórico válido, rechazo preventivo y respuesta de Django a un rango directo");

    await telefono.goto(origen + "/proveedores/");
    const fila = telefono.getByRole("row").filter({hasText: "Proveedor sintético STK-10D1A"});
    const eliminar = fila.locator("[data-confirmar]");
    const confirmacion = telefono.getByRole("dialog", {name: "Eliminar proveedor"});
    await eliminar.click();
    assert.equal(await telefono.locator(":focus").textContent(), "Cancelar");
    await confirmacion.getByRole("button", {name: "Cancelar"}).press("Enter");
    assert.equal(await fila.isVisible(), true);
    assert.equal(await confirmacion.isVisible(), false);
    await eliminar.click();
    await Promise.all([
        telefono.waitForNavigation().then(respuesta => assert.equal(respuesta.status(), 200)),
        confirmacion.getByRole("button", {name: "Eliminar proveedor"}).click(),
    ]);
    await fila.waitFor({state: "detached"});
    console.log("OK confirmación compartida de eliminación, cancelación por teclado y envío confirmado por Django");

    const producto = django("shell", "-c", "from inventario.models import Producto; print(Producto.objects.get(sku='000020').pk)");
    const edicion = origen + `/editar-producto/${producto}/`;
    await telefono.goto(edicion);
    const precio = telefono.locator("#id_precio");
    const guardar = telefono.locator('form[data-confirmar-cambios] button[type="submit"]');
    const consultarPrecio = () => django("shell", "-c", "from inventario.models import Producto; print(Producto.objects.get(sku='000020').precio)");
    const cambio = telefono.getByRole("dialog", {name: "Actualizar precios o existencias"});
    await precio.fill("-1");
    await guardar.click();
    assert.match(await telefono.locator("#id_precio-error-campo").textContent(), /Ingresa un valor desde/);
    assert.equal(await cambio.isVisible(), false);
    await precio.fill("1900");
    await guardar.click();
    await cambio.getByText(/Precio de Venta.*1900/).waitFor();
    await cambio.getByRole("button", {name: "Cancelar"}).focus();
    await movil.route("**/sesion/vigente/", ruta => ruta.fulfill({status: 503}), {times: 1});
    await telefono.evaluate(() => {
        for (const value of [true, false]) {
            Object.defineProperty(document, "hidden", {value, configurable: true});
            document.dispatchEvent(new Event("visibilitychange"));
        }
    });
    await telefono.getByRole("button", {name: "Volver a intentar"}).press("Enter");
    await cambio.waitFor();
    await telefono.waitForFunction(() => document.activeElement.matches('#stockex-confirmacion-accion [value="cancelar"]'));
    await cambio.getByRole("button", {name: "Cancelar"}).click();
    assert.equal(await precio.inputValue(), "1900");
    assert.equal(consultarPrecio(), "1700");
    await guardar.click();
    await cambio.getByRole("button", {name: "Guardar cambios"}).click();
    await telefono.waitForURL(origen + "/");
    assert.equal(consultarPrecio(), "1900");
    console.log("OK validación preventiva de precio, recuperación del foco tras desconexión, cancelación y guardado");

    assert.deepEqual(errores, []);
} finally {
    await browser?.close();
    server?.kill();
    await rm(tmp, {recursive: true, force: true});
}
