import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {randomBytes} from "node:crypto";
import {mkdir, mkdtemp, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {basename, join} from "node:path";
import {setTimeout as esperar} from "node:timers/promises";
import {fileURLToPath} from "node:url";

const require = createRequire(import.meta.url);
const pw = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const {expect} = require(`${process.env.PLAYWRIGHT_MODULE || "playwright"}/test`);
const raiz = fileURLToPath(new URL("../../", import.meta.url));
const capturas = process.env.STOCKEX_CAPTURAS;
const motores = (process.env.STOCKEX_MOTORES || "chromium,firefox,webkit").split(",");
const rutaResumen = "**/pos/resumen-caja/";
const rutaVenta = "**/pos/registrar-venta/";
const moneda = new Intl.NumberFormat("es-CL", {style: "currency", currency: "CLP"});
const pos = (p, sufijo) => p.locator(`#pos-${sufijo}`);
const panel = p => p.locator("[data-resumen-caja]");
const lista = p => panel(p).locator("[data-recientes] li");
const ventaNueva = p => panel(p).locator("[data-confirmada]");
const ancho = (width, height = 900) => ({width, height});
const dialogo = p => pos(p, "confirmacion");

async function iniciar(temporal) {
    const env = {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
        SECRET_KEY: randomBytes(32).toString("hex"), DATABASE_URL: "sqlite:///" + join(temporal, "prueba.sqlite3")};
    const python = process.env.PYTHON || "python";
    const gestionar = (...args) => {
        const r = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env, encoding: "utf8"});
        assert.equal(r.status, 0, r.stderr || r.stdout);
    };
    gestionar("migrate", "--noinput", "--verbosity", "0");
    gestionar("shell", "-c", `
from uuid import uuid4
from inventario.caja import abrir_caja
from inventario.models import Cliente, NotificacionUsuario
from django.contrib.auth.models import Permission, User
from django.urls import reverse
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
Cliente.objects.create(nombre="Cliente sintético STK-10G")
admin = User.objects.get(username="pos-administrador")
NotificacionUsuario.objects.create(usuario=admin, tipo="soporte_admin", titulo="Aviso sintético de soporte",
    mensaje="Actualización de prueba", url_relacionada=reverse("soporte_admin"))
limitado = User.objects.create_user("pos-sin-fiado", password="Prueba-local-STK04B!")
limitado.user_permissions.add(*Permission.objects.filter(content_type__app_label="inventario",
    codename__in=["registrar_venta", "view_venta", "abrir_caja"]))
abrir_caja(limitado, str(uuid4()), {"efectivo_inicial": 0})
`);
    const listener = createServer();
    await new Promise(resolve => listener.listen(0, "127.0.0.1", resolve));
    const direccion = `127.0.0.1:${listener.address().port}`;
    await new Promise(resolve => listener.close(resolve));
    const django = spawn(python, ["manage.py", "runserver", direccion, "--noreload"], {cwd: raiz, env});
    const origen = `http://${direccion}`;
    const errores = [];
    django.stderr.on("data", data => errores.push(String(data)));
    for (let i = 0; i < 150 && django.exitCode === null; i++) {
        if (await fetch(origen + "/login/").then(r => r.ok).catch(() => false)) return {django, origen};
        await esperar(100);
    }
    django.kill();
    throw new Error(errores.slice(-5).join("\n"));
}

async function contexto(browser, opciones = {}) {
    const c = await browser.newContext({viewport: ancho(1440, 960), locale: "es-CL", reducedMotion: "reduce", ...opciones});
    c.setDefaultTimeout(10_000);
    await c.addInitScript(() => {
        if (window === top && /^https?:$/.test(location.protocol)) {
            localStorage.setItem("primer_uso_favoritos", "true");
        }
    });
    if (process.env.POS_CDN_LOCAL) {
        await c.route("https://cdn.jsdelivr.net/**", route => {
            const archivo = basename(new URL(route.request().url()).pathname);
            const contentType = archivo.endsWith(".css") ? "text/css" : archivo.endsWith(".js") ? "application/javascript"
                : archivo.endsWith(".woff") ? "font/woff" : "font/woff2";
            return route.fulfill({path: join(process.env.POS_CDN_LOCAL, archivo), contentType});
        });
    }
    return c;
}

async function iniciarSesion(p, origen, usuario) {
    await p.goto(origen + "/login/");
    await p.locator("#id_username").fill(usuario);
    await p.locator("#id_password").fill("Prueba-local-STK04B!");
    await Promise.all([
        p.waitForURL(url => url.pathname === "/"),
        p.locator('form button[type="submit"]').click(),
    ]);
}

async function elegir(p, id) {
    await p.locator(`label[for="pos-${id}"]`).click();
}

async function comprobarTotal(p, importe, cantidad) {
    await expect(panel(p).locator("[data-total]")).toHaveText(moneda.format(importe));
    await expect(panel(p).locator("[data-cantidad]")).toHaveText(`${cantidad} ${cantidad === 1 ? "venta vigente" : "ventas vigentes"}`);
}

async function captura(p, nombre, guardar = true, inicio = true) {
    if (capturas && guardar) {
        if (inicio) await p.evaluate(() => window.scrollTo(0, 0));
        await p.screenshot({path: join(capturas, `${nombre}.png`), animations: "disabled"});
    }
}

async function pegar(p, destino, texto) {
    const fuente = p.locator("#stockex-prueba-portapapeles");
    await p.evaluate(valor => {
        const campo = document.createElement("textarea");
        campo.id = "stockex-prueba-portapapeles";
        campo.value = valor;
        campo.style.cssText = "position:fixed;inset:0 auto auto 0;opacity:0;pointer-events:none";
        document.body.append(campo);
    }, texto);
    await fuente.press("Control+a");
    await fuente.press("Control+c");
    await fuente.evaluate(campo => campo.remove());
    await destino.press("Control+a");
    await destino.press("Control+v");
}

async function comprobarExpresionesInvalidas(p, campo) {
    await campo.pressSequentially("az-+,@#e");
    await expect(campo).toHaveValue("");
    await expect(pos(p, "error")).toContainText("Ingresa");
    for (const texto of ["-5000", "+5000", "5000,50", "5000.50", "5e3", "5..000", "5 000", "5\n000", "123abc"]) {
        await pegar(p, campo, texto);
        await expect(campo).toHaveValue("");
    }
}

async function comprobarCamposNumericos(p, nombre, guardar) {
    const monto = pos(p, "monto");
    const recibido = pos(p, "recibido");
    await expect(monto).toHaveAttribute("inputmode", "numeric");
    await expect(recibido).toHaveAttribute("inputmode", "numeric");
    await comprobarExpresionesInvalidas(p, monto);
    await monto.press("Control+Enter");
    await expect(dialogo(p)).toBeHidden();
    await monto.pressSequentially("5.00.");
    await expect(monto).toHaveValue("5.00");
    await monto.press("Control+Enter");
    await expect(dialogo(p)).toBeHidden();
    await monto.press("End");
    await monto.press("0");
    await expect(monto).toHaveValue("5.000");
    await pegar(p, monto, "-5000");
    await expect(monto).toHaveValue("5.000");
    assert.deepEqual(await monto.evaluate(c => [c.selectionStart, c.selectionEnd]), [0, 5]);
    await expect(pos(p, "error")).toContainText("Ingresa pesos enteros");
    await captura(p, `${nombre}-pegado-rechazado`, guardar);

    await monto.press("Control+x");
    await expect(monto).toHaveValue("");
    await monto.press("Control+z");
    await expect(monto).toHaveValue("5.000");
    await monto.evaluate(campo => campo.setSelectionRange(0, 0));
    await monto.press("Delete");
    await expect(monto).toHaveValue(".000");
    await monto.press("0");
    await expect(monto).toHaveValue("0.000");
    await monto.press("Control+Enter");
    await expect(dialogo(p)).toBeHidden();

    await pegar(p, monto, "999.999.999.999");
    await expect(monto).toHaveValue("999.999.999.999");
    await pegar(p, monto, "10000000000000");
    await expect(monto).toHaveValue("999.999.999.999");
    await pegar(p, monto, "5500");
    await monto.press("Tab");
    await expect(monto).toHaveValue("5.500");
    await comprobarExpresionesInvalidas(p, recibido);
    await monto.press("Control+a");
    await monto.press("Control+c");
    await recibido.press("Control+v");
    await expect(recibido).toHaveValue("5.500");
    await expect(pos(p, "vuelto")).toHaveText("$0");
    await pegar(p, recibido, "10.000");
    await expect(pos(p, "vuelto")).toHaveText("$4.500");
    await recibido.press("Control+Enter");
    await comprobarDialogo(p, 5500, "Efectivo");
    await expect(pos(p, "confirmacion-vuelto")).toHaveText("$4.500");
    await captura(p, `${nombre}-monto-y-vuelto`, guardar);
    await p.keyboard.press("Escape");
    await expect(recibido).toBeFocused();
    await expect(recibido).toHaveValue("10.000");

    await monto.focus();
    await monto.evaluate(campo => {
        campo.setSelectionRange(1, 3);
        campo.dispatchEvent(new CompositionEvent("compositionstart"));
        campo.value = "５０００";
        campo.dispatchEvent(new InputEvent("input", {data: "５０００", isComposing: true}));
        campo.dispatchEvent(new CompositionEvent("compositionend", {data: "５０００"}));
    });
    await expect(monto).toHaveValue("5.500");
    assert.deepEqual(await monto.evaluate(c => [c.selectionStart, c.selectionEnd]), [1, 3]);
    await monto.evaluate(campo => {
        campo.value = "5e3";
        campo.dispatchEvent(new InputEvent("input", {inputType: "insertReplacementText", data: "5e3"}));
    });
    await expect(monto).toHaveValue("5.500");
    await monto.fill("");
    await recibido.fill("");

    await elegir(p, "modo-detallada");
    const buscador = pos(p, "detallada").locator("[data-consulta]");
    await buscador.pressSequentially("STK04B-0012");
    await expect(buscador).toHaveValue("STK04B-0012");
    await p.getByRole("option", {name: /Bebida sintética 12/}).first().click();
    const cantidad = pos(p, "lineas").locator("input[data-cantidad]");
    await expect(cantidad).toHaveAttribute("inputmode", "numeric");
    await cantidad.press("Control+a");
    await cantidad.pressSequentially("a.-+e,");
    await expect(cantidad).toHaveValue("1");
    await pegar(p, cantidad, "2.000");
    await expect(cantidad).toHaveValue("1");
    await pegar(p, cantidad, "1000000");
    await expect(cantidad).toHaveValue("1000000");
    await pegar(p, cantidad, "1000001");
    await expect(cantidad).toHaveValue("1000000");
    await cantidad.press("Backspace");
    await expect(cantidad).toHaveValue("");
    await cantidad.press("Control+Enter");
    await expect(dialogo(p)).toBeHidden();
    await pegar(p, cantidad, "2");
    await expect(pos(p, "total")).toHaveText("$2.400");
    await captura(p, `${nombre}-cantidad-y-sku`, guardar, false);
    await pos(p, "lineas").getByRole("button", {name: /Quitar/}).click();
    await elegir(p, "modo-rapida");
}

async function rapida(p, monto, metodo, atajo) {
    if (metodo) await elegir(p, metodo);
    await pos(p, "monto").fill(String(monto));
    const confirmacion = p.waitForResponse(r => r.url().endsWith("/pos/registrar-venta/"));
    if (atajo) await pos(p, "monto").press("Control+Enter");
    else await pos(p, "registrar").click();
    await pos(p, "confirmar").click();
    const r = await confirmacion;
    assert.equal(r.status(), 201, await r.text());
    await expect(pos(p, "estado")).toHaveText("Venta registrada.");
    await expect(pos(p, "monto")).toBeFocused();
    return r.json();
}

async function comprobarDialogo(p, monto, metodo) {
    await expect(dialogo(p)).toBeVisible();
    await expect(pos(p, "confirmacion-total")).toHaveText(moneda.format(monto));
    await expect(pos(p, "confirmacion-metodo")).toHaveText(metodo);
    await expect(pos(p, "confirmacion-cancelar")).toBeFocused();
    const medir = () => dialogo(p).evaluate(d => {
        const {x, y, width, height} = d.getBoundingClientRect();
        const v = visualViewport;
        return {
            x: x + width / 2 - (v.offsetLeft + v.width / 2),
            y: y + height / 2 - (v.offsetTop + v.height / 2),
            modal: d.matches(":modal"),
            fondo: getComputedStyle(d, "::backdrop").backgroundColor,
        };
    });
    await expect.poll(async () => {
        const {x, y} = await medir();
        return Math.max(Math.abs(x), Math.abs(y));
    }).toBeLessThan(3);
    const posicion = await medir();
    assert.equal(posicion.modal, true);
    assert.match(posicion.fondo, /0\.58/);
    for (const accion of ["confirmacion-cancelar", "confirmar"]) await expect(pos(p, accion)).toBeInViewport();
}

async function comprobarMetodos(p, filas) {
    const datos = await p.locator(".pos-metodos").evaluate(grid => {
        const botones = [...grid.querySelectorAll("label")];
        return {
            filas: new Set(botones.map(b => b.getBoundingClientRect().top)).size,
            completos: botones.every(b => {
                const rect = b.getBoundingClientRect();
                const hijos = [...b.children];
                return hijos.every(hijo => {
                    const rango = document.createRange();
                    rango.selectNodeContents(hijo);
                    const caja = hijo.matches("i") ? hijo.getBoundingClientRect() : rango.getBoundingClientRect();
                    return caja.width > 0 && caja.left >= rect.left - 1 && caja.right <= rect.right + 1
                        && caja.top >= rect.top - 1 && caja.bottom <= rect.bottom + 1;
                });
            }),
        };
    });
    assert.ok(datos.completos, JSON.stringify(datos));
    if (filas) assert.equal(datos.filas, filas);
}

async function sinDesbordes(p, medidas) {
    await p.setViewportSize(medidas);
    assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const caja = await pos(p, "registrar").boundingBox();
    assert.ok(caja.x >= 0 && caja.x + caja.width <= medidas.width);
    if (medidas.width === 950) {
        await expect.poll(async () => {
            const {y, height} = await pos(p, "registrar").boundingBox();
            return y >= 0 && y + height <= 510;
        }).toBe(true);
    }
}

async function evaluar(browser, origen, motor) {
    const guardar = motor === "chromium";
    const c = await contexto(browser);
    const p = await c.newPage();
    const errores = [];
    c.on("page", pagina => pagina.on("pageerror", error => errores.push(String(error))));
    p.on("pageerror", error => errores.push(String(error)));
    await iniciarSesion(p, origen, "pos-administrador");
    let consultas = 0;
    let envios = 0;
    p.on("request", r => { if (r.url().endsWith("/pos/resumen-caja/")) consultas++; });
    p.on("request", r => { if (r.url().endsWith("/pos/registrar-venta/")) envios++; });
    await p.goto(origen + "/pos/");
    await comprobarTotal(p, 0, 0);
    await expect(panel(p).locator("[data-sin-ventas]")).toBeVisible();
    assert.equal(consultas, 0);
    await captura(p, "07-caja-sin-ventas", guardar);
    await comprobarCamposNumericos(p, "stk10g1-escritorio", guardar);
    assert.equal(envios, 0);

    await comprobarMetodos(p, 1);
    await pos(p, "registrar").click();
    await expect(pos(p, "error")).toHaveText(/monto entero positivo/);
    await expect(dialogo(p)).toBeHidden();
    await pos(p, "monto").fill("5500");
    await pos(p, "monto").press("Control+Enter");
    await comprobarDialogo(p, 5500, "Efectivo");
    await expect(pos(p, "confirmacion-efectivo")).toBeHidden();
    await captura(p, "13-confirmacion-rapida", guardar);
    await p.mouse.click(12, 120);
    await expect(dialogo(p)).toBeVisible();
    await p.evaluate(() => document.querySelector("#pos-formulario").requestSubmit());
    await p.keyboard.press("Control+Enter");
    assert.equal(await pos(p, "confirmar").evaluate(boton => {
        boton.focus();
        const pulsacion = new KeyboardEvent("keydown", {key: "Enter", repeat: true, bubbles: true, cancelable: true});
        return boton.dispatchEvent(pulsacion);
    }), false);
    await p.keyboard.press("Escape");
    await expect(pos(p, "monto")).toBeFocused();
    for (const cancelar of ["confirmacion-cerrar", "confirmacion-cancelar"]) {
        await pos(p, "registrar").click();
        await pos(p, cancelar).click();
        await expect(dialogo(p)).toBeHidden();
        await expect(pos(p, "registrar")).toBeFocused();
        await expect(pos(p, "monto")).toHaveValue(/5.?500/);
    }
    await pos(p, "registrar").click();
    await p.evaluate(() => { document.querySelector("#pos-monto").value = "5800"; });
    await pos(p, "confirmar").click();
    await expect(pos(p, "error")).toHaveText(/datos de la venta cambiaron/);
    assert.equal(envios, 0);
    assert.equal(consultas, 0);
    await comprobarTotal(p, 0, 0);
    const confirmadas = await p.evaluate(async () => {
        const referencia = document.querySelector('meta[name="stockex-session"]').content;
        const r = await fetch("/pos/resumen-caja/", {headers: {"X-Stockex-Session": referencia}});
        return (await r.json()).resumen.cantidad;
    });
    assert.equal(confirmadas, 0);

    await pegar(p, pos(p, "recibido"), "20.000");
    await pegar(p, pos(p, "monto"), "10.000");
    await pos(p, "monto").press("Control+Enter");
    await comprobarDialogo(p, 10000, "Efectivo");
    await expect(pos(p, "confirmacion-recibido")).toHaveText("$20.000");
    await expect(pos(p, "confirmacion-vuelto")).toHaveText("$10.000");
    await captura(p, "16-confirmacion-efectivo-vuelto", guardar);
    let terminarPrimera;
    const procesamiento = new Promise(resolve => { terminarPrimera = resolve; });
    await p.route(rutaVenta, async route => { await procesamiento; await route.continue(); }, {times: 1});
    const respuestaPrimera = p.waitForResponse(r => r.url().endsWith("/pos/registrar-venta/"));
    await pos(p, "confirmar").dblclick();
    await p.keyboard.press("Escape");
    await expect(dialogo(p)).toHaveAttribute("aria-busy", "true");
    terminarPrimera();
    const primera = await (await respuestaPrimera).json();
    assert.equal(primera.cambio, 10000);
    assert.equal(envios, 1);
    await comprobarTotal(p, 10000, 1);
    await captura(p, "stk10g1-venta-y-resumen", guardar);
    await expect(ventaNueva(p)).toHaveAttribute("data-venta", String(primera.id));
    await expect(ventaNueva(p)).toContainText("Registrada");
    await captura(p, "03-venta-confirmada", guardar);
    await elegir(p, "tarjeta");
    await pos(p, "monto").fill("8000");
    await pos(p, "registrar").click();
    await comprobarDialogo(p, 8000, "Tarjeta");
    await expect(pos(p, "confirmacion-efectivo")).toBeHidden();
    await captura(p, "15-confirmacion-tarjeta", guardar);
    const respuestaTarjeta = p.waitForResponse(r => r.url().endsWith("/pos/registrar-venta/"));
    await pos(p, "confirmar").click();
    const tarjeta = await (await respuestaTarjeta).json();
    await comprobarTotal(p, 18000, 2);
    await rapida(p, 6000, "transferencia");
    await comprobarTotal(p, 24000, 3);
    await elegir(p, "modo-detallada");
    const buscador = pos(p, "detallada").locator("[data-consulta]");
    await elegir(p, "tarjeta");
    await pos(p, "registrar").click();
    await expect(pos(p, "error")).toHaveText(/Agrega al menos un producto/);
    await expect(dialogo(p)).toBeHidden();
    for (const total of [25700, 27400]) {
        await buscador.fill("Jugo de manzana");
        await p.getByRole("option", {name: /Jugo de manzana/}).first().click();
        await expect(pos(p, "lineas").locator("li")).toHaveCount(1);
        if (total === 25700) {
            await captura(p, "02-venta-detallada-escritorio", guardar);
            const campana = p.locator("#stockex-notificaciones-toggle");
            await campana.click();
            await expect(p.locator("#stockex-notificaciones-panel")).toBeVisible();
            await campana.press("Escape");
            await expect(pos(p, "lineas").locator("li")).toHaveCount(1);
        }
        await pos(p, "registrar").click();
        await comprobarDialogo(p, 1700, "Tarjeta");
        if (total === 25700) {
            await captura(p, "14-confirmacion-detallada", guardar);
            await p.keyboard.press("Escape");
            await expect(pos(p, "lineas").locator("li")).toHaveCount(1);
            await pos(p, "registrar").click();
        }
        await pos(p, "confirmar").click();
        await expect(buscador).toBeFocused();
        await comprobarTotal(p, total, total === 25700 ? 4 : 5);
    }
    await elegir(p, "modo-rapida");
    await elegir(p, "credito");
    await pos(p, "monto").fill("4000");
    await pos(p, "cliente-buscar").waitFor({state: "visible"});
    await pos(p, "registrar").click();
    await expect(pos(p, "error")).toHaveText(/Selecciona un cliente activo/);
    await expect(dialogo(p)).toBeHidden();
    await pos(p, "cliente-buscar").fill("Cliente sintético STK-10G");
    await p.getByRole("option", {name: /Cliente sintético STK-10G/}).click();
    await pos(p, "fiado-vencimiento").fill("2030-10-12");
    await pos(p, "fiado-notas").fill("Revisión sintética");
    await pos(p, "registrar").click();
    await comprobarDialogo(p, 4000, "Fiado");
    await expect(p.locator("dialog:modal")).toHaveCount(1);
    await expect(pos(p, "fiado-revision-cliente")).toContainText("Cliente sintético STK-10G");
    await captura(p, "17-confirmacion-fiado", guardar);
    await pos(p, "confirmacion-cancelar").click();
    await expect(pos(p, "cliente-nombre")).toContainText("Cliente sintético STK-10G");
    await expect(pos(p, "fiado-vencimiento")).toHaveValue("2030-10-12");
    await expect(pos(p, "fiado-notas")).toHaveValue("Revisión sintética");
    await pos(p, "registrar").click();
    await pos(p, "confirmar").click();
    await comprobarTotal(p, 31400, 6);
    await expect(lista(p)).toHaveCount(5);
    await expect(panel(p).locator('[data-metodo="credito"] [data-importe]')).toHaveText("$4.000");
    await expect(panel(p).locator('[data-metodo="efectivo"] .pos-resumen-barra > span')).toHaveCSS("width", /px$/);
    await captura(p, "04-ultimas-cinco-ventas", guardar);
    await pos(p, "monto").fill("4300");
    await panel(p).getByRole("link", {name: "Ver historial de ventas"}).click();
    const consulta = p.locator("#stockex-consulta-operativa");
    await expect(consulta).toBeVisible();
    await consulta.getByRole("button", {name: "Volver a la operación"}).press("Enter");
    await expect(consulta).toBeHidden();
    await expect(pos(p, "monto")).toHaveValue(/4.?300/);
    await pos(p, "monto").fill("");

    const otra = await c.newPage();
    await otra.goto(`${origen}/ventas/${tarjeta.id}/`);
    await otra.locator("summary").filter({hasText: /^Anular venta$/}).click();
    await otra.locator("#motivo-anulacion").fill("Duplicación sintética");
    await otra.getByRole("button", {name: "Revisar anulación"}).click();
    await otra.getByRole("dialog").getByRole("button", {name: "Anular venta", exact: true}).click();
    await expect(otra.locator('[data-estado-venta="anulada"]')).toBeVisible();
    await p.bringToFront();
    await comprobarTotal(p, 23400, 5);
    await expect(lista(p).locator("[data-anulada]:visible")).toHaveText(/Anulada/);
    await captura(p, "05-venta-anulada", guardar);

    await p.route(rutaResumen, route => route.abort());
    await rapida(p, 900, "efectivo");
    await expect(panel(p).locator("[data-resumen-estado]")).toHaveText(/Datos desactualizados/);
    await comprobarTotal(p, 23400, 5);
    await captura(p, "08-resumen-desactualizado", guardar);
    await p.unroute(rutaResumen);
    await panel(p).getByRole("button", {name: "Actualizar resumen"}).click();
    await comprobarTotal(p, 24300, 6);

    const claves = [];
    await p.route(rutaVenta, async route => {
        claves.push(route.request().headers()["idempotency-key"]);
        if (claves.length === 1) {
            const real = await route.fetch();
            assert.equal(real.status(), 201);
            await route.abort();
        } else await route.continue();
    });
    await pos(p, "monto").fill("700");
    await pos(p, "registrar").click();
    await pos(p, "confirmar").click();
    await expect(pos(p, "registrar")).toHaveText("Reintentar registro");
    await comprobarTotal(p, 24300, 6);
    await pos(p, "actualizar-caja").click();
    await comprobarTotal(p, 25000, 7);
    await expect(pos(p, "registrar")).toHaveText("Reintentar registro");
    await pos(p, "registrar").click();
    await expect(pos(p, "estado")).toHaveText("Venta recuperada. Ya estaba registrada.");
    assert.deepEqual(claves, [claves[0], claves[0]]);
    await comprobarTotal(p, 25000, 7);
    await expect(ventaNueva(p)).toHaveCount(0);
    await p.unroute(rutaVenta);

    let liberar, observada, solicitudes = 0;
    const antigua = new Promise(resolve => { observada = resolve; });
    const pausa = new Promise(resolve => { liberar = resolve; });
    await p.route(rutaResumen, async route => {
        if (++solicitudes !== 1) return route.continue();
        const respuesta = await route.fetch();
        observada(await respuesta.json());
        await pausa;
        await route.fulfill({response: respuesta}).catch(() => {});
    });
    await pos(p, "actualizar-caja").click();
    assert.equal((await antigua).resumen.total, "25000");
    await p.evaluate(() => window.scrollTo(0, 0));
    await sinDesbordes(p, ancho(950, 510));
    await captura(p, "20-950x510-antes", guardar);
    await rapida(p, 100);
    await comprobarTotal(p, 25100, 8);
    liberar();
    await p.unrouteAll({behavior: "wait"});
    await comprobarTotal(p, 25100, 8);
    assert.ok(solicitudes >= 2);
    await sinDesbordes(p, ancho(950, 510));
    await captura(p, "21-950x510-despues", guardar);
    await pos(p, "monto").fill("3600");
    await sinDesbordes(p, ancho(950, 510));
    await pos(p, "registrar").click();
    await comprobarDialogo(p, 3600, "Efectivo");
    await p.keyboard.press("Escape");
    await sinDesbordes(p, ancho(950, 510));

    await p.reload();
    await comprobarTotal(p, 25100, 8);
    if (["chromium", "edge"].includes(motor)) {
        const cdp = await c.newCDPSession(p);
        await Promise.all([p.waitForEvent("load"), cdp.send("Page.reload", {ignoreCache: true})]);
        await cdp.detach();
    }
    await comprobarTotal(p, 25100, 8);
    await captura(p, "01-venta-rapida-escritorio", guardar);
    for (const medidas of [ancho(320), ancho(360), ancho(390), ancho(414), ancho(768), ancho(950, 510), ancho(1024), ancho(1366), ancho(1920)]) {
        await sinDesbordes(p, medidas);
        await comprobarMetodos(p, medidas.width < 415 ? 2 : undefined);
        if (medidas.width === 950) await captura(p, "12-950x510", guardar);
    }
    await p.setViewportSize(ancho(1440, 960));
    await p.locator("#dark-mode-toggle").click();
    await expect(p.locator("html")).toHaveAttribute("data-bs-theme", "dark");
    await captura(p, "09-tema-oscuro", guardar);
    await pos(p, "monto").fill("5500");
    await pos(p, "registrar").click();
    await comprobarDialogo(p, 5500, "Efectivo");
    await captura(p, "18-confirmacion-oscura", guardar);
    await p.keyboard.press("Escape");
    await p.locator("#dark-mode-toggle").click();

    const {isMobile, ...dispositivo} = pw.devices[motor === "webkit" ? "iPhone 13" : "Pixel 7"];
    const movil = await contexto(browser, {...dispositivo, isMobile: motor !== "firefox" && isMobile});
    const m = await movil.newPage();
    await iniciarSesion(m, origen, "pos-vendedor-a");
    await m.goto(origen + "/pos/");
    await comprobarTotal(m, 0, 0);
    await comprobarCamposNumericos(m, "stk10g1-movil", guardar);
    await rapida(m, 1200, "efectivo");
    await comprobarTotal(m, 1200, 1);
    await comprobarMetodos(m, 2);
    await captura(m, "10-movil-plegado", guardar);
    await pos(m, "registrar").scrollIntoViewIfNeeded();
    await captura(m, "22-metodos-movil", guardar, false);
    await pos(m, "monto").fill("5500");
    await elegir(m, "transferencia");
    await pos(m, "registrar").click();
    await comprobarDialogo(m, 5500, "Transferencia");
    await captura(m, "19-confirmacion-movil", guardar);
    const vertical = m.viewportSize();
    await m.setViewportSize({width: vertical.height, height: vertical.width});
    await comprobarDialogo(m, 5500, "Transferencia");
    await m.setViewportSize({width: vertical.width, height: 360});
    await comprobarDialogo(m, 5500, "Transferencia");
    await m.setViewportSize(vertical);
    await pos(m, "confirmacion-cancelar").click();
    const expandir = panel(m).getByRole("button", {name: "Ver resumen"});
    await expandir.focus();
    await expandir.press("Enter");
    await expect(panel(m).locator("[data-desplegar]")).toHaveAttribute("aria-expanded", "true");
    await expect(panel(m).locator("[data-desplegar]")).toBeFocused();
    await expect(lista(m)).toBeVisible();
    await captura(m, "11-movil-desplegado", guardar);
    await m.evaluate(() => { localStorage.setItem("fontSize", "150"); });
    await m.reload();
    await expect(m.locator("html")).toHaveCSS("font-size", "24px");
    assert.ok(await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await comprobarMetodos(m, 2);
    await m.locator("#dark-mode-toggle").click();
    await expect(m.locator("html")).toHaveAttribute("data-bs-theme", "dark");
    await comprobarMetodos(m, 2);
    await pos(m, "monto").fill("6000");
    await elegir(m, "efectivo");
    await pos(m, "registrar").click();
    await comprobarDialogo(m, 6000, "Efectivo");
    await pos(m, "confirmacion-cancelar").click();
    await movil.close();

    for (const [usuario, opciones] of [["pos-vendedor-a", {}], ["pos-administrador", {...dispositivo, isMobile: motor !== "firefox" && isMobile}]]) {
        const contextoCruzado = await contexto(browser, opciones);
        const cruzada = await contextoCruzado.newPage();
        await iniciarSesion(cruzada, origen, usuario);
        await cruzada.goto(origen + "/pos/");
        const monto = pos(cruzada, "monto");
        await monto.pressSequentially("abc-@");
        await expect(monto).toHaveValue("");
        await pegar(cruzada, monto, "5.000");
        await expect(monto).toHaveValue("5.000");
        await contextoCruzado.close();
    }

    const limitado = await contexto(browser, {viewport: ancho(390)});
    const l = await limitado.newPage();
    await iniciarSesion(l, origen, "pos-sin-fiado");
    await l.goto(origen + "/pos/");
    await expect(l.locator(".pos-metodos label")).toHaveCount(3);
    await comprobarMetodos(l, 2);
    const primeraColumna = await l.locator('label[for="pos-efectivo"]').boundingBox();
    const ultimaFila = await l.locator('label[for="pos-transferencia"]').boundingBox();
    assert.ok(ultimaFila.width > primeraColumna.width);
    await limitado.close();

    await p.goto(origen + "/ventas/");
    await p.goBack();
    await comprobarTotal(p, 25100, 8);
    await p.goForward();
    await p.waitForURL(url => url.pathname === "/ventas/");
    await p.goBack();
    await comprobarTotal(p, 25100, 8);
    await pos(p, "monto").fill("4600");
    await pos(p, "registrar").click();
    await comprobarDialogo(p, 4600, "Efectivo");
    const antesDelCierre = envios;
    await otra.bringToFront();
    await p.bringToFront();
    await expect(dialogo(p)).toBeVisible();
    assert.equal(envios, antesDelCierre);
    await otra.goto(origen + "/caja/");
    await otra.getByRole("button", {name: "Cerrar caja", exact: true}).click();
    await otra.locator("#caja-contado").fill("11700");
    await otra.getByRole("button", {name: "Revisar cierre"}).click();
    await otra.locator("#caja-confirmar").click();
    await p.bringToFront();
    await expect(panel(p).locator("[data-resumen-estado]")).toHaveText("No tienes una caja abierta");
    await expect(dialogo(p)).toBeHidden();
    assert.equal(envios, antesDelCierre);
    await expect(panel(p).locator("[data-total]")).toBeHidden();
    await captura(p, "06-caja-cerrada", guardar);
    await otra.goto(origen + "/caja/");
    await otra.getByRole("button", {name: "Abrir caja", exact: true}).click();
    await otra.locator('[name="efectivo_inicial"]').fill("0");
    await otra.getByRole("dialog").getByRole("button", {name: "Confirmar apertura"}).click();
    await p.bringToFront();
    await comprobarTotal(p, 0, 0);
    await expect(pos(p, "monto")).toHaveValue(/4.?600/);
    await expect(pos(p, "registrar")).toHaveText(/Revisar para mi caja/);
    await pos(p, "registrar").click();
    await expect(pos(p, "error")).toHaveText(/Borrador revisado/);
    await comprobarTotal(p, 0, 0);
    await pos(p, "registrar").click();
    await comprobarDialogo(p, 4600, "Efectivo");
    await otra.locator("#stockex-cuenta-toggle").click();
    await otra.getByRole("button", {name: "Cerrar sesión"}).click();
    await otra.waitForURL(url => url.pathname === "/login/");
    await p.bringToFront();
    await p.evaluate(() => window.dispatchEvent(new Event("focus")));
    await p.waitForURL(url => url.pathname === "/login/");
    await expect(panel(p)).toHaveCount(0);
    assert.equal(envios, antesDelCierre);
    assert.deepEqual(errores, []);
    await c.close();
    console.log(`${motor} ${browser.version()}: campos numéricos, portapapeles, ambos perfiles, confirmación, idempotencia y regresiones del resumen aprobados`);
}

if (capturas) await mkdir(capturas, {recursive: true});
for (const motor of motores) {
    const temporal = await mkdtemp(join(tmpdir(), "stk10g-browser-"));
    let django, browser;
    try {
        const tipo = motor === "edge" ? "chromium" : motor;
        const opciones = motor === "edge" ? {channel: "msedge", executablePath: process.env.EDGE_PATH}
            : motor === "chromium" && process.env.CHROMIUM_PATH ? {executablePath: process.env.CHROMIUM_PATH} : {};
        browser = process.env.STOCKEX_PW_ENDPOINT
            ? await pw[tipo].connect(process.env.STOCKEX_PW_ENDPOINT, {exposeNetwork: "<loopback>"})
            : await pw[tipo].launch(opciones);
        const servidor = await iniciar(temporal);
        django = servidor.django;
        await evaluar(browser, servidor.origen, motor);
    } finally {
        await browser?.close();
        django?.kill();
        await rm(temporal, {recursive: true, force: true});
    }
}
