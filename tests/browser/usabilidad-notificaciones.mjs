import {peticionWeb, prepararSinJavaScript, respuestaWeb} from "./transporte-web.mjs";
import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {existsSync} from "node:fs";
import {mkdir, mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const raiz = fileURLToPath(new URL("../../", import.meta.url));
const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const python = process.env.PYTHON || (existsSync(join(raiz, "venv/bin/python")) ? join(raiz, "venv/bin/python") : "python");
const temporal = await mkdtemp(join(tmpdir(), "stockex-stk10a-"));
const entorno = {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3"), CIERRE_CORREO_HABILITADO: "false"};
const salida = process.env.STOCKEX_CAPTURAS;
const usuario = "pos-administrador";
const contrasena = "Prueba-local-STK04B!";
let django, browser;
const log = [];

function gestionar(...args) {
    const proceso = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env: entorno, encoding: "utf8"});
    assert.equal(proceso.status, 0, proceso.stderr || args.join(" ") + " falló");
    return proceso.stdout;
}

async function iniciar() {
    gestionar("migrate", "--noinput", "--verbosity", "0");
    gestionar("shell", "-c", `
from pathlib import Path
from tests.browser.punto_venta_django import preparar_datos
from tests.test_importacion_productos_excel import archivo_excel
preparar_datos()
carpeta = Path(${JSON.stringify(temporal)})
archivos = {
    'productos': [
        ('STK10A-NUEVO', 'Agua sintética', 'Bebidas frías', 1750),
        ('000019', 'Agua con gas', 'Bebidas frías', 1900),
        ('000020', 'Jugo de manzana', 'Bebidas frías', 1700),
    ],
    'advertencias': [('STK10A-AVISO', 'Agua de prueba', None, 1)],
    'rechazado': [('STK10A-RECHAZADO', 'Agua inválida', None, 0)],
    'perdido': [('STK10A-PERDIDO', 'Respuesta perdida', 'Bebidas frías', 1800)],
    'sin-js': [('STK10A-SIN-JS', 'Importación sin script', 'Bebidas frías', 1900)],
}
for nombre, filas in archivos.items():
    (carpeta / f'{nombre}.xlsx').write_bytes(archivo_excel(filas))
`);
    await writeFile(join(temporal, "texto.txt"), "Formato inválido");
    const socket = createServer();
    await new Promise(resolve => socket.listen(0, "127.0.0.1", resolve));
    const direccion = "127.0.0.1:" + socket.address().port;
    await new Promise(resolve => socket.close(resolve));
    django = spawn(python, ["manage.py", "runserver", "--noreload", direccion], {cwd: raiz, env: entorno});
    django.stdout.on("data", datos => log.push(datos.toString()));
    django.stderr.on("data", datos => log.push(datos.toString()));
    const origen = "http://" + direccion;
    for (let intento = 0; intento < 120; intento++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return origen;
        await esperar(250);
    }
    throw new Error("Django no inició.");
}

async function contexto(configuracion = {}) {
    const context = await browser.newContext({viewport: {width: 1366, height: 950},
        locale: "es-CL", ignoreHTTPSErrors: true, reducedMotion: "reduce", ...configuracion});
    context.setDefaultTimeout(20000);
    if (process.env.POS_CDN_LOCAL) {
        await context.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, archivo);
            if (!existsSync(path)) return route.abort();
            const contentType = archivo.endsWith(".css") ? "text/css"
                : archivo.endsWith(".js") ? "application/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    return context;
}

async function entrar(page, origen, cuenta = usuario, clave = contrasena) {
    await page.goto(origen + "/login/");
    await page.locator("#id_username").fill(cuenta);
    await page.locator("#id_password").fill(clave);
    const enviar = page.getByRole("button", {name: "Iniciar sesión", exact: true});
    if (clave === contrasena) {
        await Promise.all([page.waitForURL(url => url.pathname !== "/login/"), enviar.click()]);
    } else await enviar.click();
}

async function captura(page, nombre) {
    if (!salida) return;
    await mkdir(salida, {recursive: true});
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({path: join(salida, nombre + ".png"), fullPage: true});
}

async function sinDesborde(page) {
    const [ancho, ventana] = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    assert.ok(ancho <= ventana + 1, `Desborde a ${ventana} px: ${ancho} px`);
}

async function contrasteAvisos(page) {
    const resultados = await page.locator("main .alert:visible").evaluateAll(avisos => {
        function luminancia(color) {
            const canales = color.match(/\d+/g).slice(0, 3).map(Number).map(canal => {
                const n = canal / 255;
                return n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
            });
            return 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2];
        }
        return avisos.map(aviso => {
            const estilos = getComputedStyle(aviso);
            const a = luminancia(estilos.color), b = luminancia(estilos.backgroundColor);
            return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        });
    });
    assert.ok(resultados.length > 0 && resultados.every(valor => valor >= 4.5), resultados.join(", "));
}

const confirmacion = "Confirmar importación";
const rutaImportacion = "/productos/importar-excel/";

async function vistaPrevia(page, origen, nombre, valida = true) {
    await page.goto(origen + rutaImportacion);
    const archivo = page.getByLabel("Archivo Excel (obligatorio)");
    await archivo.setInputFiles(join(temporal, nombre + ".xlsx"));
    await page.getByRole("button", {name: "Ver vista previa"}).click();
    await page.getByRole("heading", {name: "Vista previa"}).waitFor();
    if (valida) await archivo.setInputFiles(join(temporal, nombre + ".xlsx"));
}

function comprobarBD(codigo) {
    gestionar("shell", "-c", "from inventario.models import Cliente, HistorialPrecio, ImportacionProductos, Producto; " + codigo);
}

try {
    const origen = await iniciar();
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    const admin = await contexto();
    let page = await admin.newPage();
    await entrar(page, origen, usuario, "clave incorrecta");
    await page.getByText(/usuario o la contraseña son incorrectos/i).first().waitFor();
    assert.equal(await page.locator("#id_username").inputValue(), usuario);
    await entrar(page, origen);
    assert.equal(new URL(page.url()).pathname, "/");
    console.log("OK inicio de sesión incorrecto y acceso administrativo");

    await vistaPrevia(page, origen, "productos");
    comprobarBD("assert not Producto.objects.filter(sku='STK10A-NUEVO').exists()");
    let confirmaciones = 0;
    page.on("request", solicitud => {
        if (solicitud.method() === "POST" && solicitud.url().endsWith(rutaImportacion)) confirmaciones++;
    });
    let continuar, interceptada;
    const pausa = new Promise(resolve => { continuar = resolve; });
    const recibida = new Promise(resolve => { interceptada = resolve; });
    await page.context().route("**" + rutaImportacion, async route => {
        interceptada();
        await pausa;
        await route.continue();
    }, {times: 1});
    await page.getByRole("button", {name: confirmacion}).click();
    await recibida;
    assert.equal(await page.getByRole("button", {name: "Importando productos…"}).isDisabled(), true);
    await page.getByText(/Estamos importando los productos/).waitFor();
    const seguimiento = await page.getByRole("link", {name: "Consultar comprobante"}).getAttribute("href");
    const otraPestana = await admin.newPage();
    await entrar(otraPestana, origen);
    await otraPestana.goto(origen + seguimiento);
    await otraPestana.getByText("Importación pendiente.", {exact: true}).waitFor();
    assert.equal(await page.getByRole("heading", {name: "Importación completada"}).count(), 0);
    await page.locator("#importacion-formulario").evaluate(formulario => formulario.requestSubmit());
    continuar();
    await page.getByRole("heading", {name: "Importación completada"}).waitFor();
    assert.deepEqual(await page.locator("dl dd").allTextContents(), ["3", "1", "1", "1", "0", "0"]);
    assert.equal(await page.locator("form#importacion-formulario").count(), 0);
    assert.equal(await page.getByRole("link", {name: "Ver productos", exact: true}).getAttribute("href"), "/productos/");
    comprobarBD(`assert Producto.objects.get(sku='STK10A-NUEVO').stock == 0;
assert Producto.objects.get(sku='000019').precio == 1900;
assert Producto.objects.get(sku='000020').stock == 5`);
    const comprobante = page.url();
    await otraPestana.reload();
    await otraPestana.getByRole("heading", {name: "Importación completada"}).waitFor();
    await otraPestana.close();
    await captura(page, "01-importacion-completada");
    await page.reload();
    await page.getByRole("heading", {name: "Importación completada"}).waitFor();
    assert.deepEqual(await page.locator("dl dd").allTextContents(), ["3", "1", "1", "1", "0", "0"]);
    await page.getByRole("link", {name: "Ver productos", exact: true}).click();
    await page.getByLabel("Buscar productos").fill("STK10A-NUEVO");
    await page.getByRole("link", {name: "Agua sintética", exact: true}).waitFor();
    await page.goBack();
    assert.equal(page.url(), comprobante);
    await page.getByRole("heading", {name: "Importación completada"}).waitFor();
    assert.equal(confirmaciones, 1);
    comprobarBD("assert Producto.objects.filter(sku='STK10A-NUEVO').count() == 1; assert HistorialPrecio.objects.filter(producto__sku='000019').count() == 1");
    console.log("OK importación, conteos, procesamiento, confirmación única, recarga y regreso");

    await vistaPrevia(page, origen, "advertencias");
    await page.getByRole("button", {name: confirmacion}).click();
    await page.getByRole("heading", {name: "Importación completada"}).waitFor();
    await page.getByText("Importación con advertencias.").waitFor();
    assert.deepEqual(await page.locator("dl dd").allTextContents(), ["1", "1", "0", "0", "1", "1"]);
    await page.getByText("Revisar filas con precio de $1").click();
    await page.getByText(/SKU STK10A-AVISO/).waitFor();
    await contrasteAvisos(page);
    await captura(page, "02-importacion-advertencias");
    const oscuro = page.locator("#dark-mode-toggle");
    await oscuro.click();
    assert.equal(await page.locator("html").getAttribute("data-bs-theme"), "dark");
    await contrasteAvisos(page);
    const cuenta = page.getByRole("button", {name: "Cuenta de " + usuario});
    await cuenta.click();
    const altoContraste = page.getByRole("button", {name: "Alto contraste"});
    await altoContraste.press("Space");
    assert.equal(await altoContraste.getAttribute("aria-pressed"), "true");
    await contrasteAvisos(page);
    await altoContraste.press("Space");
    await cuenta.click();
    for (const width of [320, 390, 768, 1366]) {
        await page.setViewportSize({width, height: 900});
        await sinDesborde(page);
        await page.getByRole("link", {name: "Ver productos", exact: true}).waitFor();
        if (width === 390) await captura(page, "06-importacion-movil-oscura");
    }
    await oscuro.click();
    assert.equal(await page.locator("html").getAttribute("data-bs-theme"), "light");
    await vistaPrevia(page, origen, "rechazado", false);
    await page.getByText("Archivo rechazado.").waitFor();
    assert.equal(await page.getByRole("button", {name: confirmacion}).count(), 0);
    comprobarBD("assert not Producto.objects.filter(sku='STK10A-RECHAZADO').exists()");
    await page.getByLabel("Archivo Excel (obligatorio)").setInputFiles(join(temporal, "texto.txt"));
    const invalido = respuestaWeb(page, r => r.url().endsWith(rutaImportacion) && r.request().method() === "POST");
    await page.getByRole("button", {name: "Ver vista previa"}).click();
    assert.equal((await invalido).status(), 400);
    await page.getByText("No se pudo importar.").waitFor();
    console.log("OK advertencias, rechazo de filas y rechazo de formato");

    await vistaPrevia(page, origen, "perdido");
    const campos = await page.locator("#importacion-formulario").evaluate(formulario => ({
        csrfmiddlewaretoken: formulario.elements.csrfmiddlewaretoken.value,
        vista_previa: formulario.elements.vista_previa.value,
    }));
    let estadoServidor;
    await page.context().route("**" + rutaImportacion, async route => {
        const respuesta = await peticionWeb(page, "post", route.request().url(), {
            headers: {Accept: "application/json"},
            multipart: {...campos, accion: "confirmar", archivo: {
                name: "perdido.xlsx", mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                buffer: await readFile(join(temporal, "perdido.xlsx")),
            }},
        });
        estadoServidor = respuesta.status();
        await route.abort("failed");
    }, {times: 1});
    await page.getByRole("button", {name: confirmacion}).click();
    await page.getByText("Resultado por verificar.").waitFor();
    assert.equal(estadoServidor, 200);
    assert.equal(await page.getByRole("button", {name: confirmacion}).count(), 0);
    assert.equal(await page.locator(":focus").textContent(), "Consultar comprobante");
    const urlPerdida = await page.locator(":focus").getAttribute("href");
    // Cerrar Chromium después del envío y recuperar el resultado desde una sesión nueva.
    await browser.close();
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    const recuperacion = await contexto({viewport: {width: 390, height: 844}});
    page = await recuperacion.newPage();
    await entrar(page, origen);
    await page.goto(origen + rutaImportacion);
    const lista = page.getByRole("region", {name: "Tus importaciones recientes"});
    await lista.getByRole("link", {name: /Completada/}).first().press("Enter");
    await page.getByRole("heading", {name: "Importación completada"}).waitFor();
    assert.equal(new URL(page.url()).search, new URL(urlPerdida, origen).search);
    await sinDesborde(page);
    await captura(page, "10b-comprobante-recuperado");
    await page.setViewportSize({width: 1366, height: 950});
    await page.getByRole("link", {name: "Ver productos", exact: true}).click();
    await page.getByLabel("Buscar productos").fill("STK10A-PERDIDO");
    await page.getByRole("link", {name: "Respuesta perdida"}).waitFor();
    comprobarBD("assert Producto.objects.filter(sku='STK10A-PERDIDO').count() == 1");
    await page.getByLabel("Buscar productos").fill("sin-coincidencias-sinteticas");
    await page.getByText("No hay coincidencias para esta búsqueda.").waitFor();
    await captura(page, "05-busqueda-sin-resultados");
    console.log("OK respuesta perdida tras guardar, verificación sin repetir y búsqueda vacía");

    await page.goto(origen + "/agregar-producto/");
    await page.locator("#id_nombre").fill("Producto manual sintético");
    await page.locator("#id_sku").fill("000020");
    await page.locator("#id_precio").fill("1600");
    await page.getByRole("button", {name: /Guardar Producto/i}).click();
    await page.getByText("Revisa los campos destacados antes de continuar.").waitFor();
    assert.equal(await page.locator("#id_nombre").inputValue(), "Producto manual sintético");
    assert.equal(await page.locator("#id_sku").getAttribute("aria-invalid"), "true");
    assert.ok((await page.locator("#id_sku").getAttribute("aria-describedby")).includes("id_sku_error"));
    await captura(page, "03-formulario-con-errores");
    await page.locator("#id_sku").fill("STK10A-MANUAL");
    await page.getByRole("button", {name: /Guardar Producto/i}).click();
    await page.getByText(/Producto "Producto manual sintético" agregado exitosamente/).waitFor();
    await captura(page, "04-producto-creado");
    const id = gestionar("shell", "-c", "from inventario.models import Producto; print(Producto.objects.get(sku='STK10A-MANUAL').pk)").trim().split("\n").at(-1);
    await page.goto(origen + `/editar-producto/${id}/`);
    await page.locator("#id_nombre").fill("Producto manual editado");
    await page.getByRole("button", {name: /Guardar Cambios/i}).click();
    await page.getByText(/Producto "Producto manual editado" actualizado exitosamente/).waitFor();
    comprobarBD("assert Producto.objects.get(sku='STK10A-MANUAL').nombre == 'Producto manual editado'");
    console.log("OK creación, edición, SKU duplicado y asociación del error");

    for (const [width, tema] of [[390, "dark"], [1366, "light"]]) {
        await page.setViewportSize({width, height: 900});
        await page.goto(origen + "/clientes/crear/");
        if (await page.locator("html").getAttribute("data-bs-theme") !== tema) {
            await page.locator("#dark-mode-toggle").click();
        }
        await page.getByLabel("Nombre", {exact: true}).fill("Cliente sintético");
        await page.getByLabel("Teléfono (opcional)").fill("911112222");
        await page.getByLabel("RUT (opcional)").fill("12.345.678-0");
        await page.getByRole("button", {name: "Crear cliente"}).press("Enter");
        const rut = page.getByLabel("RUT (opcional)");
        assert.equal(await rut.getAttribute("aria-invalid"), "true");
        assert.equal(await rut.getAttribute("aria-describedby"), "alta-rut-error");
        assert.match(await page.locator("#alta-rut-error").textContent(), /dígito verificador/);
        assert.equal(await page.getByLabel("Teléfono (opcional)").inputValue(), "911112222");
        assert.equal(await page.locator("html").getAttribute("data-bs-theme"), tema);
        await sinDesborde(page);
        if (tema === "dark") await captura(page, "10b-rut-invalido-movil");
    }
    await page.getByLabel("RUT (opcional)").fill("1.000.005-k");
    await page.getByRole("button", {name: "Crear cliente"}).press("Enter");
    await page.getByText("Cliente registrado.").waitFor();
    comprobarBD("assert Cliente.objects.get(rut='1000005-K').telefono == '911112222'");
    console.log("OK RUT administrativo, corrección por teclado, tema claro y oscuro");

    await page.goto(origen + "/categorias/");
    const editar = page.getByRole("button", {name: "Editar Bebidas frías"});
    await page.context().route("**/categorias/*/ajax/", route => route.abort("failed"), {times: 1});
    await editar.click();
    await page.getByText("No se pudo cargar la categoría. Vuelve a seleccionar Editar.").waitFor();
    assert.equal(await editar.isEnabled(), true);
    await editar.click();
    await page.getByRole("dialog").getByLabel("Nombre de la Categoría (obligatorio)").waitFor();
    await page.getByRole("button", {name: "Cancelar", exact: true}).click();
    await page.getByRole("button", {name: "Nueva categoría"}).click();
    const categoria = page.getByRole("dialog");
    await categoria.getByLabel("Nombre de la Categoría (obligatorio)").fill("Bebidas frías");
    await categoria.getByRole("button", {name: "Guardar", exact: true}).click();
    await page.getByText("Hay datos que corregir para guardar la categoría.").waitFor();
    assert.equal(await categoria.getByLabel("Nombre de la Categoría (obligatorio)").inputValue(), "Bebidas frías");
    assert.equal(await categoria.getByLabel("Nombre de la Categoría (obligatorio)").getAttribute("aria-invalid"), "true");
    await categoria.getByLabel("Nombre de la Categoría (obligatorio)").fill("Categoría sintética STK-10A");
    await categoria.getByRole("button", {name: "Guardar", exact: true}).click();
    await page.getByText(/Categoría "Categoría sintética STK-10A" creada/).waitFor();
    console.log("OK categoría, validación y recuperación de consulta");

    await page.goto(origen + "/usuarios/crear/");
    await page.locator("#id_username").fill("stk10a-operador");
    await page.locator("#id_email").fill("stk10a@example.invalid");
    await page.locator("#id_password1").fill("Prueba-Sintetica-Operador!");
    await page.locator("#id_password2").fill("Distinta-Sintetica-Operador!");
    await page.getByRole("button", {name: "Crear Usuario"}).click();
    await page.getByText("Revisa los campos destacados antes de continuar.").waitFor();
    assert.equal(await page.locator("#id_email").inputValue(), "stk10a@example.invalid");
    assert.equal(await page.locator("#id_password1").inputValue(), "");
    assert.equal(await page.locator("#id_password2").getAttribute("aria-invalid"), "true");
    await page.locator("#id_password1").fill("Prueba-Sintetica-Operador!");
    await page.locator("#id_password2").fill("Prueba-Sintetica-Operador!");
    await page.getByRole("button", {name: "Crear Usuario"}).click();
    await page.getByText("Operador creado exitosamente.").waitFor();
    console.log("OK creación de operador, datos conservados y contraseñas descartadas");

    await page.goto(origen + "/caja/");
    await page.getByLabel("Efectivo contado (CLP)").fill("0");
    await page.getByRole("button", {name: "Revisar cierre"}).click();
    await page.getByRole("dialog", {name: "Cerrar caja"}).getByRole("button", {name: "Cerrar caja"}).click();
    await page.getByText(/El cierre quedó registrado/).waitFor();
    await page.getByText("Envío deshabilitado").waitFor();
    gestionar("shell", "-c", "from inventario.models import SesionCaja; assert SesionCaja.objects.get(abierta_por__username='pos-administrador', cerrada_en__isnull=False).efectivo_contado == 0");
    await captura(page, "07-comprobante-cierre");
    console.log("OK comprobante financiero y correo deshabilitado");

    const sinJS = await contexto({javaScriptEnabled: false});
    const nativa = await sinJS.newPage();
    await nativa.goto(origen + "/login/");
    await prepararSinJavaScript(nativa);
    await entrar(nativa, origen);
    await vistaPrevia(nativa, origen, "sin-js");
    await nativa.getByRole("button", {name: confirmacion}).click();
    await nativa.getByRole("heading", {name: "Importación completada"}).waitFor();
    await nativa.reload();
    assert.equal(await nativa.getByRole("heading", {name: "Importación completada"}).isVisible(), true);
    comprobarBD("assert Producto.objects.filter(sku='STK10A-SIN-JS').count() == 1");
    const vendedor = await (await contexto()).newPage();
    await entrar(vendedor, origen, "pos-vendedor-a");
    assert.equal((await vendedor.goto(origen + rutaImportacion)).status(), 403);
    await vendedor.getByText(/No tienes permiso para realizar esta acción/).waitFor();
    console.log("OK comprobante sin JavaScript y acceso denegado");
} catch (error) {
    console.error(log.slice(-16).join(""));
    throw error;
} finally {
    await browser?.close();
    if (django && django.exitCode === null) {
        django.kill();
        await new Promise(resolve => django.once("exit", resolve));
    }
    await rm(temporal, {recursive: true, force: true});
}
