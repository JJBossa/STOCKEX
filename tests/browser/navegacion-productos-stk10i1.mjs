import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {mkdir, mkdtemp, readdir, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const require = createRequire(import.meta.url);
const modulo = process.env.PLAYWRIGHT_MODULE || "playwright";
const pw = require(modulo);
const {expect} = require(modulo + "/test");
const bwip = require(process.env.STK10I_NODE_MODULES
    ? join(process.env.STK10I_NODE_MODULES, "bwip-js")
    : "bwip-js");
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const temporal = await mkdtemp(join(tmpdir(), "stk10i1-"));
const entorno = {
    ...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1", SECRET_KEY: "stk10i1-prueba-local",
    DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3"),
    SOPORTE_ADJUNTOS_HABILITADOS: "false", CIERRE_CORREO_HABILITADO: "false",
};
const python = process.env.PYTHON || "python";
const motor = process.env.STK10I_BROWSER || "chromium";
const capturas = process.env.STOCKEX_CAPTURAS;
const categoria = "Bebidas de prueba";
const ean = "7801610001523";
const hid = "000STK-10I1";
const codigoCoca = "7802175455912";
let django, navegador, origen;

function gestionar(...args) {
    const resultado = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env: entorno, encoding: "utf8"});
    assert.equal(resultado.status, 0, resultado.error?.message || resultado.stderr);
    return resultado.stdout;
}

async function iniciarDjango() {
    gestionar("migrate", "--noinput", "--verbosity", "0");
    gestionar("shell", "-c", `
from inventario.models import Categoria, Producto
from tests.browser.punto_venta_django import preparar_datos
preparar_datos(con_caja=False)
grupo = Categoria.objects.create(nombre="${categoria}")
otra = Categoria.objects.get(nombre="Bebidas frías")
Producto.objects.bulk_create([
    Producto(nombre=f"Continuidad {n:02}", sku=f"INT-{n:03}", categoria=grupo, precio=1200, activo=n != 32)
    for n in range(1, 33)
] + [
    Producto(nombre="Continuidad con código", sku="INT-CON", categoria=grupo, precio=1200, codigo_barras="STK-PREVIO"),
    Producto(nombre="Continuidad otra categoría", sku="INT-OTRA", categoria=otra, precio=1200),
])
`);
    const servidor = createServer();
    await new Promise(resolve => servidor.listen(0, "127.0.0.1", resolve));
    const direccion = "127.0.0.1:" + servidor.address().port;
    await new Promise(resolve => servidor.close(resolve));
    origen = "http://" + direccion;
    const registro = [];
    django = spawn(python, ["manage.py", "runserver", "--noreload", direccion], {cwd: raiz, env: entorno});
    django.stderr.on("data", parte => registro.push(String(parte)));
    for (let i = 0; i < 200 && django.exitCode === null; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error("Django no inició\n" + registro.slice(-10).join(""));
}

async function entrar(pagina, usuario) {
    await pagina.goto(origen + "/login/");
    await pagina.locator("#id_username").fill(usuario);
    await pagina.locator("#id_password").fill("Prueba-local-STK04B!");
    await pagina.locator('form button[type="submit"]').click();
    await expect(pagina).toHaveURL(origen + "/");
}

async function prepararContexto(opciones) {
    const contexto = await navegador.newContext(opciones);
    if (process.env.POS_CDN_LOCAL) {
        const locales = new Set(await readdir(process.env.POS_CDN_LOCAL));
        await contexto.route("https://cdn.jsdelivr.net/**", ruta => {
            const archivo = basename(new URL(ruta.request().url()).pathname);
            if (!locales.has(archivo)) return ruta.abort();
            const contentType = archivo.endsWith(".css") ? "text/css"
                : archivo.endsWith(".js") ? "text/javascript" : "font/woff2";
            return ruta.fulfill({path: join(process.env.POS_CDN_LOCAL, archivo), contentType,
                headers: {"access-control-allow-origin": "*"}});
        });
    }
    return contexto;
}

async function capturar(pagina, nombre, fullPage = false) {
    if (!capturas) return;
    await mkdir(capturas, {recursive: true});
    await pagina.screenshot({path: join(capturas, nombre + ".png"), animations: "disabled", scale: "css", fullPage});
}

async function simularCamara(pagina) {
    const imagen = await bwip.toBuffer({bcid: "ean13", text: ean, scale: 4, height: 25,
        padding: 16, backgroundcolor: "FFFFFF"});
    await pagina.evaluate(fuente => {
        navigator.mediaDevices.getUserMedia = async () => {
            const imagen = new Image();
            imagen.src = fuente;
            await imagen.decode();
            const lienzo = document.createElement("canvas");
            lienzo.width = imagen.width;
            lienzo.height = imagen.height;
            const contexto = lienzo.getContext("2d");
            const flujo = lienzo.captureStream(20);
            const [pista] = flujo.getVideoTracks();
            window.pistaPrueba = pista;
            const bucle = setInterval(() => {
                if (pista.readyState === "ended") clearInterval(bucle);
                else contexto.drawImage(imagen, 0, 0);
            }, 50);
            return flujo;
        };
    }, "data:image/png;base64," + imagen.toString("base64"));
}

const ruta = pagina => new URL(pagina.url()).pathname;
const parametros = pagina => Object.fromEntries(new URL(pagina.url()).searchParams);
const producto = (pagina, nombre) => pagina.locator("#productos-filas").getByRole("link", {name: nombre, exact: true});
const consulta = pagina => pagina.getByLabel("Buscar productos");
const selectorCategoria = pagina => pagina.getByLabel("Categoría", {exact: true});
const filtro = pagina => pagina.getByLabel("Registro de códigos");
const volver = pagina => pagina.getByRole("link", {name: "Volver a productos"});
const filas = pagina => pagina.locator("#productos-filas tr");
const codigo = pagina => pagina.locator("#id_codigo_barras");
const contador = pagina => pagina.locator("#productos-conteo-codigos");
const aviso = pagina => pagina.locator(".alert-success");

async function comprobarListado(pagina, numero, pendientes) {
    await expect(consulta(pagina)).toHaveValue("Continuidad");
    await expect(selectorCategoria(pagina)).toHaveValue(categoria);
    await expect(filtro(pagina)).toHaveValue("sin");
    await expect(pagina.locator("#productos-estado")).toHaveText(`${pendientes} productos`);
    await expect(filas(pagina)).toHaveCount(numero === 2 ? pendientes - 30 : 30);
    assert.deepEqual(parametros(pagina), {
        q: "Continuidad", categoria, codigo: "sin", ...(numero === 2 ? {pagina: "2"} : {}),
    });
}

async function guardarEdicion(pagina) {
    await pagina.getByRole("button", {name: "Guardar Cambios", exact: true}).click();
    await pagina.locator("#stockex-confirmacion-accion [data-aceptar]").click();
}

async function admin(pagina) {
    await entrar(pagina, "pos-administrador");
    await pagina.goto(origen + "/productos/");
    await consulta(pagina).fill("Continuidad");
    await selectorCategoria(pagina).selectOption(categoria);
    await filtro(pagina).selectOption("sin");
    await pagina.getByRole("button", {name: "Siguiente", exact: true}).tap();
    await comprobarListado(pagina, 2, 32);
    await expect(contador(pagina)).toHaveText("Total: 565 · Con código: 1 · Sin código: 564");
    await pagina.evaluate(() => scrollTo(0, 0));
    await capturar(pagina, "01-listado-antes", true);

    await producto(pagina, "Continuidad 31").click();
    const resumen = pagina.url();
    const id = /\d+/.exec(ruta(pagina))[0];
    await expect(pagina.getByText("INT-031")).toBeVisible();
    await pagina.goBack();
    await comprobarListado(pagina, 2, 32);
    await pagina.goForward();
    await expect(pagina).toHaveURL(resumen);
    await pagina.getByRole("link", {name: "Ver ficha del producto"}).click();
    assert.equal(ruta(pagina), `/producto/${id}/`);
    const ficha = pagina.url();
    await expect(pagina.getByRole("heading", {name: "Continuidad 31"})).toBeVisible();
    await pagina.getByRole("link", {name: "Editar producto"}).click();
    await pagina.waitForLoadState("domcontentloaded");
    await pagina.locator("#id_descripcion").fill("Borrador que se descarta");
    await pagina.getByRole("link", {name: "Cancelar", exact: true}).click();
    await expect(pagina.getByRole("heading", {name: "Descartar cambios"})).toBeVisible();
    await pagina.locator("#stockex-confirmacion-accion [data-aceptar]").click();
    await expect(pagina).toHaveURL(ficha);
    await volver(pagina).click();
    await comprobarListado(pagina, 2, 32);
    const enlaceVisible = await producto(pagina, "Continuidad 31").evaluate(nodo => {
        const rect = nodo.getBoundingClientRect();
        return rect.top >= 0 && rect.bottom <= innerHeight;
    });
    assert.ok(enlaceVisible, "Volver al listado recupera la posición de la fila");

    await producto(pagina, "Continuidad 31").click();
    await pagina.getByRole("link", {name: "Editar producto"}).click();
    await pagina.getByRole("link", {name: "Cancelar", exact: true}).click();
    await expect(pagina).toHaveURL(resumen);
    await pagina.getByRole("link", {name: "Editar producto"}).click();
    await pagina.locator("#id_descripcion").fill("Descripción conservada con error");
    await codigo(pagina).fill("STK-PREVIO");
    await guardarEdicion(pagina);
    await expect(pagina.getByText("El código de barras o su equivalente pertenece a otro producto.").last()).toBeVisible();
    assert.equal(ruta(pagina), `/editar-producto/${id}/`);
    assert.equal(parametros(pagina).pagina, "2");
    await expect(pagina.locator("#id_descripcion")).toHaveValue("Descripción conservada con error");
    await expect(codigo(pagina)).toHaveValue("STK-PREVIO");

    await pagina.goto(pagina.url());
    await expect(codigo(pagina)).toHaveValue("");
    await simularCamara(pagina);
    await pagina.getByRole("button", {name: "Escanear con cámara"}).click();
    await expect(codigo(pagina)).toHaveValue(ean);
    await expect.poll(() => pagina.evaluate(() => window.pistaPrueba?.readyState)).toBe("ended");
    await expect(pagina.locator("#id_sku")).toHaveValue("INT-031");
    await codigo(pagina).scrollIntoViewIfNeeded();
    await capturar(pagina, "02-codigo-capturado-movil");
    await guardarEdicion(pagina);
    await expect(aviso(pagina)).toHaveText("Producto actualizado correctamente");
    await comprobarListado(pagina, 2, 31);
    await expect(contador(pagina)).toHaveText("Total: 565 · Con código: 2 · Sin código: 563");
    await expect(producto(pagina, "Continuidad 31")).toHaveCount(0);
    await capturar(pagina, "03-listado-despues", true);
    await pagina.reload();
    await comprobarListado(pagina, 2, 31);
    await expect(aviso(pagina)).toHaveCount(0);
    await expect(contador(pagina)).toContainText("Con código: 2");

    await expect(filas(pagina).first()).toContainText("Inactivo");
    await producto(pagina, "Continuidad 32").click();
    assert.match(ruta(pagina), /^\/editar-producto\/\d+\/$/);
    await pagina.getByRole("link", {name: "Cancelar", exact: true}).click();
    await comprobarListado(pagina, 2, 31);
    await producto(pagina, "Continuidad 32").click();
    await pagina.getByRole("button", {name: "Usar lector"}).click();
    const entradaLector = pagina.getByLabel("Código del producto");
    await entradaLector.pressSequentially(hid);
    await entradaLector.press("Enter");
    await expect(codigo(pagina)).toHaveValue(hid);
    await expect(pagina.locator("#id_sku")).toHaveValue("INT-032");
    await pagina.getByRole("dialog", {name: "Escanear producto"}).getByRole("button", {name: "Cancelar"}).click();
    await guardarEdicion(pagina);
    await expect(aviso(pagina)).toHaveText("Producto actualizado correctamente");
    await comprobarListado(pagina, 1, 30);
    await expect(contador(pagina)).toHaveText("Total: 565 · Con código: 3 · Sin código: 562");
    await filtro(pagina).selectOption("con");
    await expect(filas(pagina)).toHaveCount(3);
    await expect(filas(pagina).filter({hasText: "Continuidad 31"})).toContainText(ean);
    await expect(filas(pagina).filter({hasText: "Continuidad 32"})).toContainText(hid);

    await pagina.getByRole("link", {name: "Agregar producto", exact: true}).click();
    await pagina.getByRole("link", {name: "Cancelar", exact: true}).click();
    await expect(filtro(pagina)).toHaveValue("con");
    await pagina.getByRole("link", {name: "Agregar producto", exact: true}).click();
    await pagina.locator("#id_nombre").fill("Continuidad agregado");
    await pagina.locator("#id_sku").fill("000-ALTA");
    await pagina.locator("#id_precio").fill("1000");
    await pagina.locator("#id_stock").fill("0");
    await pagina.locator("#id_stock_minimo").fill("0");
    await pagina.getByRole("button", {name: "Guardar Producto", exact: true}).click();
    await expect(aviso(pagina)).toHaveText("Producto agregado correctamente");
    await expect(contador(pagina)).toHaveText("Total: 566 · Con código: 3 · Sin código: 563");
    assert.deepEqual(parametros(pagina), {q: "Continuidad", categoria, codigo: "con"});

    const externo = new URLSearchParams({origen: "https://example.org/", next: "//example.org/", pagina: "-1"});
    await pagina.goto(origen + `/editar-producto/${id}/?${externo}`);
    await expect(volver(pagina)).toHaveAttribute("href", "/productos/");
    await expect(pagina.getByRole("link", {name: "Cancelar", exact: true})).toHaveAttribute("href", "/productos/");
    await pagina.locator("#id_descripcion").fill("Descripción guardada");
    await pagina.getByRole("button", {name: "Guardar Cambios", exact: true}).click();
    await expect(pagina).toHaveURL(origen + "/productos/");
    await expect(aviso(pagina)).toHaveText("Producto actualizado correctamente");
    await pagina.goto(origen + "/agregar-producto/");
    await expect(volver(pagina)).toHaveAttribute("href", "/productos/");
    await volver(pagina).click();
    await expect(pagina).toHaveURL(origen + "/productos/");
    await pagina.goto(origen + `/productos/${id}/`);
    await expect(volver(pagina)).toHaveAttribute("href", "/productos/");
    await pagina.goBack();
    await expect(pagina).toHaveURL(origen + "/productos/");
    await pagina.goto(origen + "/");
    await pagina.goto(origen + `/productos/${id}/`);
    await pagina.goBack();
    await expect(pagina).toHaveURL(origen + "/");
    await pagina.goForward();
    assert.equal(ruta(pagina), `/productos/${id}/`);

    await pagina.goto(origen + "/productos/?vista=lista&page=2");
    await filas(pagina).first().getByRole("link").click();
    await expect(volver(pagina)).toHaveAttribute("href", "/productos/?vista=lista&page=2");
    await volver(pagina).click();
    await expect(pagina).toHaveURL(origen + "/productos/?vista=lista&page=2");

    const pendientes = new URLSearchParams({q: "Continuidad", categoria, codigo: "sin"});
    await pagina.goto(origen + "/productos/?" + pendientes);
    await expect(contador(pagina)).toContainText("Con código: 3");
    await producto(pagina, "Continuidad 01").click();
    gestionar("shell", "-c", "from inventario.models import Producto; Producto.objects.filter(sku='INT-002').update(codigo_barras='STK-OTRA-VENTANA')");
    await pagina.goBack();
    await expect(contador(pagina)).toHaveText("Total: 566 · Con código: 4 · Sin código: 562");
    await expect(producto(pagina, "Continuidad 02")).toHaveCount(0);
    const restaurada = await pagina.evaluate(() => window.restauradaDesdeHistorial);
    gestionar("shell", "-c", "from inventario.models import Producto; Producto.objects.filter(sku='INT-003').update(codigo_barras='STK-BFCACHE')");
    const verificar = await pagina.locator('meta[name="stockex-session"]').getAttribute("data-verificar");
    const sesionValidada = pagina.waitForResponse(respuesta =>
        new URL(respuesta.url()).pathname === verificar && respuesta.status() === 204);
    await pagina.evaluate(() => {
        window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted: true}));
    });
    await sesionValidada;
    await expect(contador(pagina)).toHaveText("Total: 566 · Con código: 5 · Sin código: 561");
    await expect(producto(pagina, "Continuidad 03")).toHaveCount(0);

    const guardados = gestionar("shell", "-c", `
from inventario.models import Producto
for sku in ["INT-031", "INT-032", "000-ALTA"]:
    p = Producto.objects.get(sku=sku)
    print(p.sku, p.codigo_barras, p.activo)
`);
    assert.ok(guardados.includes(`INT-031 ${ean} True\nINT-032 ${hid} False\n000-ALTA None True`), guardados);
    console.log(`OK · administrador, alta, lecturas consecutivas, validación, página y contadores. BFCache en Atrás: ${restaurada}. Revalidación con pageshow simulado: OK.`);
    return id;
}

async function vendedor(pagina, id) {
    await entrar(pagina, "pos-vendedor-a");
    await pagina.goto(origen + "/productos/");
    await expect(consulta(pagina)).toBeEnabled();
    await expect(consulta(pagina)).toHaveValue("");
    await expect(filtro(pagina)).toHaveCount(0);
    await expect(pagina.getByRole("link", {name: "Agregar producto"})).toHaveCount(0);
    await consulta(pagina).fill("Continuidad 32");
    await expect(pagina.locator("#productos-estado")).toHaveText("No encontramos productos con “Continuidad 32”");
    await consulta(pagina).fill("Continuidad 31");
    await producto(pagina, "Continuidad 31").click();
    await expect(pagina.getByText(ean)).toBeVisible();
    await expect(pagina.getByRole("link", {name: "Editar producto"})).toHaveCount(0);
    await expect(pagina.getByRole("link", {name: "Ver ficha del producto"})).toHaveCount(0);
    for (const path of ["/agregar-producto/", `/editar-producto/${id}/`]) {
        assert.equal((await pagina.request.get(origen + path)).status(), 403);
    }
    await volver(pagina).click();
    await expect(consulta(pagina)).toHaveValue("Continuidad 31");
    console.log("OK · consulta y retorno de vendedor, sin acceso a altas, edición ni inactivos en el catálogo");
}

function prepararBusqueda() {
    gestionar("shell", "-c", `
from uuid import uuid4
from django.contrib.auth.models import User
from inventario.caja import abrir_caja
from inventario.models import Categoria, Producto
grupo = Categoria.objects.get(nombre="${categoria}")
otra = Categoria.objects.get(nombre="Bebidas frías")
Producto.objects.bulk_create([
    Producto(nombre=f"Coca-Cola Filtro {n:02}", sku=f"INT-COCA-{n:03}", categoria=grupo, precio=1200, activo=n != 33)
    for n in range(1, 34)
] + [
    Producto(nombre="Coca-Cola con código", sku="INT-COCA-COD", categoria=grupo, precio=1300, codigo_barras="${codigoCoca}"),
    Producto(nombre="Coca-Cola otra categoría", sku="INT-COCA-OTRA", categoria=otra, precio=1200),
])
cuenta = User.objects.get(username="pos-vendedor-a")
abrir_caja(cuenta, str(uuid4()), {"efectivo_inicial": 0})
`);
}

const botonCoca = pagina => pagina.getByRole("button", {name: "¿Quizás quisiste decir coca?", exact: true});

async function busquedaProductos(pagina, esAdmin) {
    await pagina.goto(origen + "/productos/");
    await expect(consulta(pagina)).toBeEnabled();
    await selectorCategoria(pagina).selectOption(categoria);
    if (esAdmin) await filtro(pagina).selectOption("sin");
    await consulta(pagina).fill("coda");
    await expect(botonCoca(pagina)).toBeVisible();
    await expect(pagina.locator("#productos-estado")).toHaveText("No encontramos productos con “coda”");
    await expect(producto(pagina, "Coca-Cola Filtro 01")).toBeVisible();
    await expect(producto(pagina, "Coca-Cola otra categoría")).toHaveCount(0);
    await consulta(pagina).press("Enter");
    assert.equal(ruta(pagina), "/productos/");
    await expect(consulta(pagina)).toHaveValue("coda");
    if (esAdmin) await capturar(pagina, "04-sugerencia-productos", true);
    await botonCoca(pagina).tap();
    await expect(consulta(pagina)).toHaveValue("coca");
    await expect(botonCoca(pagina)).toBeHidden();
    await pagina.getByRole("button", {name: "Siguiente", exact: true}).tap();
    await expect(pagina.locator("#productos-pagina")).toHaveText("Página 2 de 2");
    await expect(producto(pagina, "Coca-Cola Filtro 33")).toHaveCount(esAdmin ? 1 : 0);
    await producto(pagina, "Coca-Cola Filtro 31").click();
    await volver(pagina).click();
    await expect(consulta(pagina)).toHaveValue("coca");
    await expect(selectorCategoria(pagina)).toHaveValue(categoria);
    if (esAdmin) await expect(filtro(pagina)).toHaveValue("sin");
    await expect(pagina.locator("#productos-pagina")).toHaveText("Página 2 de 2");
    assert.equal(parametros(pagina).pagina, "2");
}

async function busquedaCotizacion(pagina) {
    await pagina.goto(origen + "/cotizaciones/crear/");
    const entrada = pagina.getByRole("combobox", {name: "Búsqueda rápida de productos"});
    const items = pagina.locator("#cotizacion-items > li");
    await entrada.fill("coda");
    await expect(botonCoca(pagina)).toBeVisible();
    await entrada.press("Enter");
    await expect(items).toHaveCount(0);
    await botonCoca(pagina).tap();
    await entrada.press("Enter");
    await expect(items).toHaveCount(0);
    await pagina.getByRole("option", {name: /Coca-Cola con código/}).click();
    await expect(items).toHaveCount(1);
    await expect(items.first()).toContainText("Coca-Cola con código");
}

async function busquedaPos(pagina) {
    await pagina.goto(origen + "/pos/");
    await pagina.locator('label[for="pos-modo-detallada"]').tap();
    const entrada = pagina.getByRole("combobox", {name: "Búsqueda rápida de productos"});
    const items = pagina.locator("#pos-lineas > li");
    await entrada.fill("coda");
    await expect(botonCoca(pagina)).toBeVisible();
    await expect(pagina.getByRole("option").first()).toContainText("Coca-Cola");
    await entrada.press("Enter");
    await expect(items).toHaveCount(0);
    await expect(entrada).toHaveValue("coda");
    await capturar(pagina, "05-sugerencia-venta-detallada");
    await botonCoca(pagina).tap();
    await expect(entrada).toHaveValue("coca");
    await entrada.press("Enter");
    await expect(items).toHaveCount(0);
    await entrada.press("ArrowDown");
    await entrada.press("Enter");
    await expect(items).toHaveCount(1);
    await expect(items.first()).toContainText("Coca-Cola con código");
    await expect(items.first().locator("[data-cantidad]")).toHaveValue("1");

    await entrada.fill("coda");
    await expect(botonCoca(pagina)).toBeVisible();
    await entrada.press("Enter");
    await expect(items.first().locator("[data-cantidad]")).toHaveValue("1");
    await pagina.getByRole("option", {name: /Coca-Cola Filtro 02/}).click();
    await expect(items).toHaveCount(2);
    await expect(items.last()).toContainText("Coca-Cola Filtro 02");

    await entrada.fill(codigoCoca + "9");
    await expect(botonCoca(pagina)).toBeHidden();
    await entrada.press("Enter");
    await expect(items).toHaveCount(2);
    await entrada.fill(codigoCoca);
    await expect(pagina.getByRole("option")).toHaveCount(1);
    await entrada.press("Enter");
    await expect(items).toHaveCount(2);
    await expect(items.first().locator("[data-cantidad]")).toHaveValue("2");
}

try {
    await iniciarDjango();
    navegador = await pw[motor].launch({
        executablePath: motor === "chromium" ? process.env.CHROMIUM_PATH : undefined,
        channel: process.env.STK10I_CHANNEL,
        ignoreDefaultArgs: motor === "chromium" ? ["--disable-back-forward-cache"] : undefined,
    });
    const dispositivo = pw.devices["iPhone 13"];
    const opciones = {...dispositivo, locale: "es-CL", reducedMotion: "reduce"};
    if (motor === "firefox") delete opciones.isMobile;
    const contexto = await prepararContexto(opciones);
    await contexto.addInitScript(() => {
        window.addEventListener("pageshow", evento => { window.restauradaDesdeHistorial = evento.persisted; });
    });
    const pagina = await contexto.newPage();
    pagina.setDefaultTimeout(8000);
    const id = await admin(pagina);
    prepararBusqueda();
    await busquedaProductos(pagina, true);
    await busquedaCotizacion(pagina);
    await contexto.close();
    const contextoVendedor = await prepararContexto(opciones);
    const paginaVendedor = await contextoVendedor.newPage();
    await vendedor(paginaVendedor, id);
    await busquedaProductos(paginaVendedor, false);
    await busquedaPos(paginaVendedor);
    console.log("OK · sugerencias en Productos, Cotizaciones y Venta detallada con selección explícita y código comercial exacto");
    console.log(`${motor} ${navegador.version()} · iPhone 13 ${dispositivo.viewport.width} × ${dispositivo.viewport.height} CSS en Playwright`);
} finally {
    await navegador?.close();
    if (django?.exitCode === null) {
        const terminado = new Promise(resolve => django.once("close", resolve));
        django.kill();
        await terminado;
    }
    await rm(temporal, {recursive: true, force: true});
}
