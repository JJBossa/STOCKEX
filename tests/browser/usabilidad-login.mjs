import {prepararSinJavaScript, respuestaWeb} from "./transporte-web.mjs";
import assert from "node:assert/strict";
import {existsSync} from "node:fs";
import {mkdir} from "node:fs/promises";
import {createRequire} from "node:module";
import {basename, join} from "node:path";

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const origin = process.env.STOCKEX_BROWSER_URL || "http://127.0.0.1:8023";
const login = origin + "/login/";
const destino = process.env.STOCKEX_CAPTURAS;
const cuenta = "pos-vendedor-a";
const clave = "Prueba-local-STK04B!";
const errores = [];

async function contexto(browser, opciones) {
    const context = await browser.newContext(opciones);
    if (process.env.POS_CDN_LOCAL) {
        await context.route("https://cdn.jsdelivr.net/**", route => {
            const nombre = basename(new URL(route.request().url()).pathname);
            const path = join(process.env.POS_CDN_LOCAL, nombre);
            if (!existsSync(path)) return route.abort();
            const contentType = nombre.endsWith(".css") ? "text/css"
                : nombre.endsWith(".js") ? "text/javascript" : "font/woff2";
            return route.fulfill({path, contentType, headers: {"Access-Control-Allow-Origin": "*"}});
        });
    }
    return context;
}

async function captura(page, nombre) {
    if (!destino) return;
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({path: join(destino, nombre + ".png")});
}

function controles(page) {
    const form = page.locator(".stockex-login form");
    return {
        form,
        usuario: form.getByLabel("Usuario", {exact: true}),
        contrasena: form.getByLabel("Contraseña", {exact: true}),
        ojo: form.locator('button[aria-controls="id_password"]'),
        enviar: form.getByRole("button", {name: "Iniciar sesión"}),
    };
}

function postLogin(page) {
    return respuestaWeb(page, response => response.url() === login && response.request().method() === "POST");
}

async function probarInteraccion(context, tema, ancho) {
    const page = await context.newPage();
    page.on("pageerror", error => errores.push(String(error)));
    let envios = 0;
    context.on("request", request => {
        if (request.serviceWorker() && request.url() === login && request.method() === "POST") envios++;
    });
    await page.goto(login);
    const {form, usuario, contrasena, ojo, enviar} = controles(page);
    if (tema === "dark") await page.locator("#dark-mode-toggle").click();
    assert.equal(await page.locator("html").getAttribute("data-bs-theme"), tema);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), ancho);
    assert.equal(await contrasena.getAttribute("type"), "password");
    assert.equal(await contrasena.getAttribute("autocomplete"), "current-password");
    assert.equal(await ojo.getAttribute("type"), "button");
    assert.notEqual(await ojo.locator(".bi-eye").evaluate(el => getComputedStyle(el, "::before").content), "none");
    const campo = await contrasena.boundingBox();
    const boton = await ojo.boundingBox();
    assert.ok(boton.x > campo.x && boton.x + boton.width < campo.x + campo.width);
    assert.ok(boton.y >= campo.y && boton.y + boton.height <= campo.y + campo.height);
    await captura(page, `login-${tema === "dark" ? "oscuro" : "claro"}-${ancho}`);

    await usuario.focus();
    await page.keyboard.press("Tab");
    assert.ok(await contrasena.evaluate(el => el === document.activeElement));
    await context.grantPermissions(["clipboard-read", "clipboard-write"], {origin});
    await page.evaluate(clave => navigator.clipboard.writeText(clave), clave);
    await page.keyboard.press("Control+v");
    assert.equal(await contrasena.inputValue(), clave);
    await contrasena.evaluate(el => el.setSelectionRange(3, 3));
    await ojo.click();
    assert.equal(await contrasena.getAttribute("type"), "text");
    assert.equal(await ojo.getAttribute("aria-label"), "Ocultar contraseña");
    assert.equal(await ojo.getAttribute("aria-pressed"), "true");
    assert.equal(await ojo.locator(".bi-eye-slash").count(), 1);
    assert.deepEqual(await contrasena.evaluate(el => [el === document.activeElement, el.selectionStart]), [true, 3]);
    await page.keyboard.press("Escape");
    assert.equal(await contrasena.inputValue(), clave);

    await page.keyboard.press("Tab");
    assert.ok(await ojo.evaluate(el => el === document.activeElement && el.matches(":focus-visible")));
    await page.keyboard.press("Space");
    assert.equal(await contrasena.getAttribute("type"), "password");
    assert.equal(await ojo.getAttribute("aria-label"), "Mostrar contraseña");
    assert.equal(await ojo.getAttribute("aria-pressed"), "false");
    assert.equal(await ojo.locator(".bi-eye").count(), 1);
    assert.equal(await contrasena.inputValue(), clave);
    assert.equal(await contrasena.evaluate(el => el.selectionStart), 3);
    await page.keyboard.press("Tab");
    assert.ok(await enviar.evaluate(el => el === document.activeElement));
    assert.equal(envios, 0);

    await contrasena.focus();
    const aviso = form.getByRole("status");
    // El evento sintético usa getModifierState de Chromium sin cambiar el LED del host.
    await contrasena.dispatchEvent("keydown", {key: "CapsLock", modifierCapsLock: true});
    assert.equal(await aviso.textContent(), "Bloq Mayús está activo.");
    await contrasena.dispatchEvent("keyup", {key: "CapsLock", modifierCapsLock: false});
    assert.equal(await aviso.textContent(), "");
    await ojo.click();

    assert.deepEqual(await form.evaluate(el => {
        const intento = () => el.dispatchEvent(new SubmitEvent("submit", {cancelable: true}));
        return [intento(), intento()];
    }), [true, false]);
    assert.equal(await enviar.getAttribute("aria-disabled"), "true");
    assert.equal(await contrasena.getAttribute("type"), "password");
    await ojo.click();
    await page.reload();
    assert.equal(await contrasena.getAttribute("type"), "password");

    await usuario.fill(cuenta);
    await contrasena.fill(clave);
    const [respuesta] = await Promise.all([postLogin(page), contrasena.press("Enter")]);
    assert.equal(respuesta.status(), 200);
    assert.ok((await respuesta.allHeaders())["x-stockex-next"]);
    await page.waitForURL(origin + "/");
    assert.equal(envios, 1);
}

async function probarValidaciones(browser, javaScriptEnabled) {
    const context = await contexto(browser, {viewport: {width: 390, height: 844}, javaScriptEnabled});
    try {
        const page = await context.newPage();
        await page.goto(login);
        if (!javaScriptEnabled) await prepararSinJavaScript(page);
        const {form, usuario, contrasena, ojo, enviar} = controles(page);
        if (!javaScriptEnabled) assert.equal(await ojo.isVisible(), false);
        const [vacio] = await Promise.all([postLogin(page), enviar.click()]);
        assert.equal(vacio.status(), 200);
        await page.waitForLoadState("domcontentloaded");
        assert.equal(await usuario.getAttribute("aria-describedby"), "id_username_error");
        assert.equal(await contrasena.getAttribute("aria-describedby"), "id_password_error");
        assert.equal(await form.locator("#id_username_error").textContent(), "Ingresa tu nombre de usuario.");
        assert.equal(await form.locator("#id_password_error").textContent(), "Ingresa tu contraseña.");
        if (javaScriptEnabled) {
            assert.ok(await usuario.evaluate(el => el === document.activeElement));
            await captura(page, "validacion-campos-vacios-claro-390");
            await page.setViewportSize({width: 1366, height: 900});
            await page.locator("#dark-mode-toggle").click();
        }

        await usuario.fill(cuenta);
        await contrasena.fill("Clave-incorrecta-sintetica!");
        const [incorrecto] = await Promise.all([postLogin(page), contrasena.press("Enter")]);
        assert.equal(incorrecto.status(), 200);
        await page.waitForLoadState("domcontentloaded");
        const alerta = form.getByRole("alert");
        assert.equal((await alerta.textContent()).trim(), "El usuario o la contraseña son incorrectos.");
        assert.equal(await usuario.inputValue(), cuenta);
        assert.equal(await contrasena.inputValue(), "");
        assert.equal(await form.locator("[aria-invalid]").count(), 0);
        if (javaScriptEnabled) {
            assert.ok(await alerta.evaluate(el => el === document.activeElement));
            await captura(page, "validacion-credenciales-oscuro-1366");
        }

        await contrasena.fill(clave);
        await Promise.all([page.waitForURL(origin + "/"), contrasena.press("Enter")]);
    } finally {
        await context.close();
    }
}

const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
try {
    if (destino) await mkdir(destino, {recursive: true});
    for (const [width, height] of [[390, 844], [1366, 900]]) {
        for (const tema of ["light", "dark"]) {
            const context = await contexto(browser, {viewport: {width, height}});
            try {
                await probarInteraccion(context, tema, width);
            } finally {
                await context.close();
            }
        }
    }
    await probarValidaciones(browser, true);
    await probarValidaciones(browser, false);
    assert.deepEqual(errores, []);
    console.log("Chromium: dos temas × dos resoluciones, validaciones y flujo sin JavaScript aprobados.");
} finally {
    await browser.close();
}
