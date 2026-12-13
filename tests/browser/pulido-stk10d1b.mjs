import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {randomBytes} from "node:crypto";
import {mkdtemp, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const temporal = await mkdtemp(join(tmpdir(), "stk10d1b-"));
const python = process.env.PYTHON || "python";
const entorno = {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    SECRET_KEY: randomBytes(40).toString("hex"), DATABASE_URL: "sqlite:///" + join(temporal, "stockex.sqlite3")};
let django, navegador, origen;

function ejecutarDjango(...args) {
    const resultado = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env: entorno, encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.stderr);
}

async function abrir(pagina, ruta) {
    const respuesta = await pagina.goto(origen + ruta);
    assert.equal(respuesta.status(), 200, ruta);
}

async function comprobarAncho(pagina) {
    const desborde = await pagina.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    assert.ok(desborde <= 1, `${pagina.url()} · ${desborde}px de desbordamiento`);
}

try {
    ejecutarDjango("migrate", "--noinput", "--verbosity", "0");
    ejecutarDjango("shell", "-c", `
from django.utils import timezone
from inventario.models import Factura, Producto
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
Producto.objects.filter(sku="000020").update(precio=123456789, imagen="productos/imagen-sintetica-ausente.png")
Factura.objects.bulk_create([
    Factura(numero_factura=f"SINT-{i:02}", archivo="facturas/sintetica.pdf", fecha_emision=timezone.localdate(), total=123456789)
    for i in range(21)
])
`);
    const reserva = createServer();
    await new Promise(resolve => reserva.listen(0, "127.0.0.1", resolve));
    const host = `127.0.0.1:${reserva.address().port}`;
    await new Promise(resolve => reserva.close(resolve));
    origen = "http://" + host;
    django = spawn(python, ["manage.py", "runserver", "--noreload", host],
        {cwd: raiz, env: entorno, stdio: "ignore"});
    for (let intento = 0; intento < 100; intento++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) break;
        await esperar(100);
    }

    navegador = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    const contexto = await navegador.newContext({viewport: {width: 320, height: 420}, reducedMotion: "reduce", hasTouch: true});
    if (process.env.POS_CDN_LOCAL) {
        await contexto.route("https://cdn.jsdelivr.net/**", ruta => {
            const archivo = basename(new URL(ruta.request().url()).pathname);
            const tipo = archivo.endsWith(".css") ? "text/css" : archivo.endsWith(".js") ? "text/javascript" : "font/woff2";
            return ruta.fulfill({path: join(process.env.POS_CDN_LOCAL, archivo), contentType: tipo,
                headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    const pagina = await contexto.newPage();
    await abrir(pagina, "/login/");
    await pagina.getByLabel("Usuario", {exact: true}).fill("pos-administrador");
    await pagina.getByLabel("Contraseña", {exact: true}).fill("Prueba-local-STK04B!");
    await Promise.all([pagina.waitForURL(origen + "/"), pagina.getByRole("button", {name: "Iniciar sesión", exact: true}).click()]);

    await abrir(pagina, "/almacenes/");
    assert.ok(await pagina.getByRole("heading", {level: 1, name: "Almacenes"}).isVisible());
    assert.ok(await pagina.getByLabel("Estado", {exact: true}).isVisible());
    await comprobarAncho(pagina);
    await pagina.getByRole("button", {name: /Cuenta de/}).click();
    const atajos = pagina.getByRole("checkbox", {name: "Atajos con una sola letra"});
    assert.ok(await atajos.isChecked());
    await atajos.uncheck();
    await pagina.reload();
    await pagina.keyboard.press("g");
    assert.equal(new URL(pagina.url()).pathname, "/almacenes/");

    await abrir(pagina, "/facturas/?estado=pendiente");
    await pagina.getByRole("link", {name: "Siguiente"}).click();
    await pagina.getByText("Página 2 de 2").waitFor();
    const tabla = pagina.getByRole("region", {name: "Facturas", exact: true});
    await tabla.focus();
    await pagina.keyboard.press("ArrowRight");
    await pagina.waitForFunction(() => document.querySelector('[aria-label="Facturas"]').scrollLeft > 0);
    assert.match(await tabla.innerText(), /\$123\.456\.789/);
    await tabla.getByRole("link", {name: /Ver factura/}).click();
    await pagina.getByRole("link", {name: "Volver a facturas"}).click();
    assert.equal(new URL(pagina.url()).searchParams.get("estado"), "pendiente");
    await pagina.getByText("Página 2 de 2").waitFor();

    await abrir(pagina, "/producto/2/");
    await pagina.getByRole("img", {name: "Imagen de producto no disponible"}).waitFor();
    assert.ok(await pagina.getByRole("heading", {level: 1, name: "Jugo de manzana"}).isVisible());
    await comprobarAncho(pagina);
    await pagina.setViewportSize({width: 950, height: 510});
    await abrir(pagina, "/pos/");
    const monto = pagina.getByLabel("Monto de la venta");
    await monto.fill("1500");
    await monto.press("Escape");
    assert.equal(await monto.inputValue(), "1500");
    let responderModulo;
    const demora = new Promise(resolve => { responderModulo = resolve; });
    const esBuscador = url => url.pathname === "/static/js/buscador-productos.js";
    await pagina.route(esBuscador, async ruta => {
        await demora;
        await ruta.continue();
    }, {times: 1});
    const moduloSolicitado = pagina.waitForRequest(peticion => esBuscador(new URL(peticion.url())));
    await pagina.locator('label[for="pos-modo-detallada"]').click();
    const buscador = pagina.getByRole("combobox", {name: "Búsqueda rápida de productos"});
    await moduloSolicitado;
    try {
        await buscador.pressSequentially("000020");
    } finally {
        responderModulo();
    }
    await pagina.getByRole("option", {name: /Jugo de manzana/}).waitFor();
    await buscador.press("ArrowDown");
    await buscador.press("Enter");
    assert.match(await pagina.locator("#pos-total").innerText(), /123\.456\.789/);
    const solicitudes = [];
    pagina.on("request", r => solicitudes.push(r.url()));
    await buscador.pressSequentially("000020");
    await pagina.getByRole("option", {name: /Jugo de manzana/}).waitFor();
    await buscador.press("Escape");
    assert.deepEqual(solicitudes, []);
    await pagina.evaluate(() => scrollTo(0, 0));
    const transferencia = pagina.locator('label[for="pos-transferencia"]');
    assert.equal(await transferencia.evaluate(nodo => {
        const texto = document.createRange();
        texto.selectNode(nodo.lastChild);
        return texto.getClientRects().length;
    }), 1);
    const registrar = await pagina.getByRole("button", {name: "Registrar venta"}).boundingBox();
    assert.ok(registrar.y + registrar.height <= pagina.viewportSize().height);
    await comprobarAncho(pagina);
    console.log("OK navegación y preferencias, facturas filtradas, desplazamiento por teclado, foto ausente y POS");
} finally {
    await navegador?.close();
    if (django) {
        const salida = new Promise(resolve => django.once("exit", resolve));
        django.kill();
        if (django.exitCode === null) await salida;
    }
    await rm(temporal, {recursive: true, force: true});
}
