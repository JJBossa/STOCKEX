import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {createHmac, randomBytes, randomUUID} from "node:crypto";
import {mkdir, mkdtemp, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";
import {peticionWeb} from "./transporte-web.mjs";

const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const temporal = await mkdtemp(join(tmpdir(), "stk10e2-correo-"));
const python = process.env.PYTHON || "python";
const capturas = process.env.STOCKEX_CAPTURAS;
const vendedor = "pos-vendedor-a";
const secreto = randomBytes(32).toString("hex");
const entorno = {
    ...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    SECRET_KEY: randomBytes(48).toString("hex"), DATABASE_URL: "sqlite:///" + join(temporal, "datos.sqlite3"),
    CIERRE_CORREO_HABILITADO: "false", DOCUMENTOS_CORREO_HABILITADO: "true",
    CIERRE_CORREO_SECRETO: secreto, CIERRE_CORREO_PROXY_HTTPS: "true",
};
delete entorno.STOCKEX_WEB_BOOT_ID;
const log = [];
let django, browser, origen, direccion;

function gestionar(...args) {
    const proceso = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env: entorno, encoding: "utf8"});
    assert.equal(proceso.status, 0, proceso.stderr || proceso.stdout);
    return proceso.stdout.trim().split("\n").at(-1);
}
const bd = codigo => gestionar("shell", "-c", codigo);
const conteo = () => Number(bd("from inventario.models import EnvioCierreCaja; print(EnvioCierreCaja.objects.count())"));
const finanzas = () => bd(`
from django.core.serializers import serialize
from inventario.models import Venta, Cotizacion, ItemVenta, ItemCotizacion, SesionCaja, CuentaPorCobrar, Producto
import hashlib
datos = "".join(serialize("json", clase.objects.order_by("pk")) for clase in (
    Venta, Cotizacion, ItemVenta, ItemCotizacion, SesionCaja, CuentaPorCobrar, Producto
))
print(hashlib.sha256(datos.encode()).hexdigest())
`);

async function iniciarDjango() {
    django = spawn(python, ["manage.py", "runserver", "--noreload", direccion], {cwd: raiz, env: entorno});
    django.stderr.on("data", datos => log.push(String(datos)));
    for (let intento = 0; intento < 100; intento++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Django no inició");
}

async function pararDjango() {
    if (django?.exitCode === null && django.signalCode === null) {
        const salida = new Promise(resolve => django.once("exit", resolve));
        django.kill("SIGTERM");
        await salida;
    }
}

async function contexto(opciones = {}) {
    const perfil = await browser.newContext({locale: "es-CL", reducedMotion: "reduce", ...opciones});
    if (process.env.POS_CDN_LOCAL) {
        await perfil.route("https://cdn.jsdelivr.net/**", ruta => {
            const nombre = basename(new URL(ruta.request().url()).pathname);
            const tipo = nombre.endsWith(".css") ? "text/css" : nombre.endsWith(".js") ? "text/javascript" : "font/woff2";
            return ruta.fulfill({path: join(process.env.POS_CDN_LOCAL, nombre), contentType: tipo,
                headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    return perfil;
}

async function entrar(pagina, usuario) {
    await pagina.goto(origen + "/login/");
    await pagina.getByLabel("Usuario", {exact: true}).fill(usuario);
    await pagina.getByLabel("Contraseña", {exact: true}).fill("Prueba-local-STK04B!");
    await Promise.all([pagina.waitForURL(origen + "/"), pagina.getByRole("button", {name: "Iniciar sesión", exact: true}).click()]);
}

async function mail(operacion, datos) {
    const ruta = "/integraciones/correos-cierre/v1/" + operacion + "/";
    const fecha = String(Math.floor(Date.now() / 1000));
    const nonce = randomUUID();
    const cuerpo = JSON.stringify(datos);
    const firma = createHmac("sha256", secreto).update(["POST", ruta, fecha, nonce, cuerpo].join("\n")).digest("hex");
    return fetch(origen + ruta, {method: "POST", body: cuerpo, headers: {
        "Content-Type": "application/json", "X-Forwarded-Proto": "https",
        "X-Stockex-Timestamp": fecha, "X-Stockex-Nonce": nonce, "X-Stockex-Signature": firma,
    }});
}

async function captura(pagina, nombre) {
    if (!capturas) return;
    await mkdir(capturas, {recursive: true});
    await pagina.evaluate(() => document.fonts.ready);
    await pagina.screenshot({path: join(capturas, nombre + ".png"), animations: "disabled"});
}

async function sinDesborde(pagina) {
    assert.equal(await pagina.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
}

try {
    gestionar("migrate", "--noinput", "--verbosity", "0");
    bd(`
from django.contrib.auth.models import User, Permission
from inventario.models import Cliente
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
User.objects.get(username="pos-vendedor-a").user_permissions.add(Permission.objects.get(codename="view_cliente"))
Cliente.objects.create(nombre="Cliente sintético correo", email="ficha@example.invalid")
`);
    const puerto = createServer();
    await new Promise(resolve => puerto.listen(0, "127.0.0.1", resolve));
    direccion = "127.0.0.1:" + puerto.address().port;
    await new Promise(resolve => puerto.close(resolve));
    origen = "http://" + direccion;
    await iniciarDjango();
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    const web = await contexto({viewport: {width: 390, height: 844}});
    const pagina = await web.newPage();
    await entrar(pagina, vendedor);
    await pagina.goto(origen + "/cotizaciones/crear/");
    await pagina.getByLabel("Nombre del cliente").fill("Cliente sintético correo");
    await pagina.getByRole("button", {name: "Buscar cliente existente"}).click();
    await pagina.getByRole("button", {name: "Cliente sintético correo"}).click();
    const buscador = pagina.getByRole("combobox", {name: "Búsqueda rápida de productos"});
    await buscador.fill("000020");
    await pagina.getByRole("option", {name: /Jugo de manzana/}).click();
    await pagina.getByRole("button", {name: "Guardar cotización"}).click();
    await pagina.getByRole("status").filter({hasText: "guardada correctamente"}).getByRole("link", {name: "Ver cotización"}).click();
    await pagina.locator("summary").filter({hasText: "Impresión, descarga y correo"}).click();
    const enlaceCotizacion = pagina.getByRole("link", {name: "Enviar por correo", exact: true});
    await enlaceCotizacion.waitFor();
    const cotizacion = await enlaceCotizacion.getAttribute("href");
    await enlaceCotizacion.click();
    const destinatario = pagina.getByLabel("Correo electrónico del destinatario");
    assert.equal(await destinatario.inputValue(), "ficha@example.invalid");
    await sinDesborde(pagina);
    await captura(pagina, "cotizacion-movil");
    await destinatario.fill("dirección inválida");
    const enviar = pagina.getByRole("button", {name: "Enviar correo", exact: true});
    await enviar.click();
    assert.equal(await destinatario.evaluate(campo => campo.validity.typeMismatch), true);
    assert.equal(conteo(), 0);
    await destinatario.fill("cotizacion@example.invalid");
    const solicitud = await pagina.locator('[name="solicitud"]').inputValue();
    const antes = finanzas();
    let confirmarRegistro;
    const registro = new Promise(resolve => { confirmarRegistro = resolve; });
    const urlCorreo = origen + cotizacion;
    await web.route(urlCorreo, async ruta => {
        if (ruta.request().method() !== "POST") return ruta.continue();
        const resultado = await ruta.fetch({maxRedirects: 0});
        assert.equal(resultado.status(), 303);
        await ruta.abort("failed");
        confirmarRegistro();
    });
    const errorNavegacion = pagina.waitForEvent("framenavigated", {
        predicate: marco => marco === pagina.mainFrame() && marco.url().startsWith("chrome-error:"),
    });
    await enviar.press("Enter");
    const confirmacion = pagina.getByRole("dialog", {name: "Programar envío"});
    await confirmacion.getByText(/cotizacion@example.invalid/).waitFor();
    await confirmacion.getByRole("button", {name: "Cancelar"}).click();
    assert.equal(await destinatario.inputValue(), "cotizacion@example.invalid");
    assert.equal(conteo(), 0);
    await enviar.press("Enter");
    await confirmacion.getByRole("button", {name: "Programar envío"}).click();
    await registro;
    await errorNavegacion;
    await web.unroute(urlCorreo);
    await pagina.goto(urlCorreo);
    if (new URL(pagina.url()).pathname === "/login/") {
        await entrar(pagina, vendedor);
        await pagina.goto(urlCorreo);
    }
    await pagina.getByText("El correo quedó pendiente de envío.").waitFor();
    assert.equal(conteo(), 1);
    assert.equal(finanzas(), antes);

    const csrf = await pagina.locator('main [name="csrfmiddlewaretoken"]').inputValue();
    const repetida = await peticionWeb(pagina, "post", urlCorreo, {
        form: {solicitud, destinatario: "cotizacion@example.invalid", csrfmiddlewaretoken: csrf},
        maxRedirects: 0,
    });
    assert.equal(repetida.status(), 303);
    assert.equal(conteo(), 1);
    await pararDjango();
    await iniciarDjango();
    await pagina.goto(origen + cotizacion);
    await pagina.getByRole("heading", {name: "Iniciar sesión", exact: true}).waitFor();
    await entrar(pagina, vendedor);
    await pagina.goto(origen + cotizacion);
    await pagina.getByText("El correo quedó pendiente de envío.").waitFor();
    const reserva = await mail("reservar", {documentos: true});
    assert.equal(reserva.status, 200);
    const cotizacionCorreo = await reserva.json();
    const identidad = {id: cotizacionCorreo.id, reserva: cotizacionCorreo.reserva};
    assert.match(cotizacionCorreo.asunto, /Cotización/);
    assert.equal(Buffer.from(cotizacionCorreo.archivo.pdf, "base64").subarray(0, 5).toString(), "%PDF-");
    assert.equal((await mail("iniciar", identidad)).status, 204);
    assert.equal((await mail("confirmar", {...identidad, resultado: "enviado"})).status, 204);
    await pagina.reload();
    await pagina.getByText(/La confirmación no acredita la recepción/).waitFor();
    await pagina.setViewportSize({width: 1100, height: 820});
    await pagina.locator("#dark-mode-toggle").click();
    await pagina.waitForFunction(() => document.body.classList.contains("dark-mode"));
    await captura(pagina, "historial-oscuro");
    assert.equal(finanzas(), antes);
    console.log("OK cotización, formulario móvil y teclado, persistencia tras reinicio y confirmación idempotente");

    for (const detalle of [false, true]) {
        await pagina.goto(origen + "/pos/");
        if (detalle) {
            await pagina.locator('label[for="pos-modo-detallada"]').click();
            await pagina.locator("[data-consulta]").fill("000020");
            await pagina.getByRole("option", {name: /Jugo de manzana/}).click();
        } else await pagina.locator("#pos-monto").fill("1270");
        await pagina.locator("#pos-registrar").click();
        await pagina.locator("#pos-confirmar").click();
        await pagina.getByText("Venta registrada.", {exact: true}).waitFor();
        const correo = pagina.getByRole("link", {name: "Enviar comprobante por correo", exact: true});
        await correo.click();
        await destinatario.fill(detalle ? "detallada@example.invalid" : "rapida@example.invalid");
        const foto = finanzas();
        const previo = conteo();
        await pagina.locator("form[data-procesando]").evaluate(form => {
            const boton = form.querySelector('button[type="submit"]');
            form.requestSubmit(boton);
            form.requestSubmit(boton);
        });
        await confirmacion.getByRole("button", {name: "Programar envío"}).click();
        await pagina.getByText("El correo quedó pendiente de envío.").waitFor();
        assert.equal(conteo(), previo + 1);
        assert.equal(finanzas(), foto);
        await pagina.getByRole("link", {name: "Cancelar", exact: true}).click();
        await pagina.locator("summary").filter({hasText: "Comprobantes y correo"}).click();
        await pagina.getByRole("link", {name: "Enviar comprobante por correo", exact: true}).waitFor();
    }
    console.log("OK comprobantes opcionales tras venta rápida y detallada, doble pulsación y detalle de Mis ventas");

    const administrativo = await contexto();
    const admin = await administrativo.newPage();
    await entrar(admin, "pos-administrador");
    await admin.goto(origen + "/ventas/?periodo=todas");
    for (const menu of await admin.locator("summary").filter({hasText: "Más acciones"}).all()) await menu.click();
    assert.equal(await admin.getByRole("link", {name: /Enviar comprobante por correo de venta/}).count(), 2);
    const externo = await (await contexto()).newPage();
    await entrar(externo, "pos-vendedor-b");
    const prohibida = await externo.goto(origen + cotizacion);
    assert.equal(prohibida.status(), 404);
    assert.equal(conteo(), 3);
    console.log("OK acceso desde historial administrativo y rechazo de URL ajena");
} catch (error) {
    console.error(log.join("").split("\n").slice(-32).join("\n"));
    throw error;
} finally {
    await browser?.close();
    await pararDjango();
    await rm(temporal, {recursive: true, force: true});
}
