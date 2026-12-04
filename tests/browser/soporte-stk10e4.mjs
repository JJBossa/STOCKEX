import assert from 'node:assert/strict';
import {spawn, spawnSync} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {mkdir, mkdtemp, rm} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {createServer} from 'node:net';
import {tmpdir} from 'node:os';
import {basename, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {setTimeout as esperar} from 'node:timers/promises';
import {leerIntento, peticionWeb} from './transporte-web.mjs';

const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || 'playwright');
const raiz = fileURLToPath(new URL('../../', import.meta.url));
const temporal = await mkdtemp(join(tmpdir(), 'stockex-soporte-'));
const python = process.env.PYTHON || 'python';
const capturas = process.env.STOCKEX_CAPTURAS;
const entorno = {
    ...process.env,
    DEBUG: 'True', ALLOWED_HOSTS: '127.0.0.1', RENDER: 'false',
    SECRET_KEY: randomBytes(40).toString('hex'),
    DATABASE_URL: 'sqlite:///' + join(temporal, 'soporte.sqlite3'),
    SOPORTE_ADJUNTOS_HABILITADOS: 'true', SOPORTE_ADJUNTOS_BACKEND: 'local',
    SOPORTE_ADJUNTOS_LOCAL: join(temporal, 'privado'), STOCKEX_VERSION: 'browser-stk10e4',
};
delete entorno.STOCKEX_WEB_BOOT_ID;
const vendedor = 'pos-vendedor-a';
const otro = 'pos-vendedor-b';
const admin = 'pos-administrador';
const modulo = '#soporte_modulo';
const log = [];
let django, browser, origen, direccion;

function gestionar(...args) {
    const proceso = spawnSync(python, ['manage.py', ...args], {cwd: raiz, env: entorno, encoding: 'utf8'});
    assert.equal(proceso.status, 0, proceso.stderr || proceso.stdout);
    return proceso.stdout.trim().split('\n').at(-1);
}

const ejecutar = codigo => gestionar('shell', '-c', codigo);
const finanzas = () => ejecutar(`
from django.core.serializers import serialize
from inventario.models import Venta, Cotizacion, ItemVenta, ItemCotizacion, SesionCaja, CuentaPorCobrar, PagoCliente, Producto
import hashlib
modelos = (Venta, Cotizacion, ItemVenta, ItemCotizacion, SesionCaja, CuentaPorCobrar, PagoCliente, Producto)
print(hashlib.sha256(''.join(serialize('json', m.objects.order_by('pk')) for m in modelos).encode()).hexdigest())
`);

async function iniciarDjango() {
    django = spawn(python, ['manage.py', 'runserver', '--noreload', direccion], {cwd: raiz, env: entorno});
    django.stderr.on('data', datos => log.push(String(datos)));
    for (let intento = 0; intento < 100; intento++) {
        if (await fetch(origen + '/login/').then(r => r.ok).catch(() => false)) return;
        await esperar(100);
    }
    throw new Error('Django no inició');
}

async function pararDjango() {
    if (django?.exitCode === null && django.signalCode === null) {
        const salida = new Promise(resolve => django.once('exit', resolve));
        django.kill('SIGTERM');
        await salida;
    }
}

async function nuevoContexto() {
    const perfil = await browser.newContext({locale: 'es-CL', reducedMotion: 'reduce', viewport: {width: 1366, height: 900}});
    if (process.env.POS_CDN_LOCAL) {
        await perfil.route('https://cdn.jsdelivr.net/**', ruta => {
            const nombre = basename(new URL(ruta.request().url()).pathname);
            const tipo = nombre.endsWith('.css') ? 'text/css' : nombre.endsWith('.js') ? 'text/javascript' : 'font/woff2';
            return ruta.fulfill({path: join(process.env.POS_CDN_LOCAL, nombre), contentType: tipo});
        });
    }
    return perfil;
}

async function entrar(pagina, usuario) {
    await pagina.goto(origen + '/login/');
    await pagina.locator('#id_username').fill(usuario);
    await pagina.locator('#id_password').fill('Prueba-local-STK04B!');
    await Promise.all([
        pagina.waitForURL(origen + '/'),
        pagina.getByRole('button', {name: 'Iniciar sesión', exact: true}).click(),
    ]);
}

async function abrirReporte(pagina) {
    const boton = pagina.locator('#stockex-soporte-toggle');
    await boton.focus();
    await boton.press('Enter');
    await pagina.locator('#stockex-soporte-panel [data-soporte-abrir]').press('Enter');
    const dialogo = pagina.getByRole('dialog', {name: 'Reportar un problema'});
    await dialogo.locator(modulo).waitFor();
    return dialogo;
}

async function validarAncho(pagina, etiqueta) {
    const ancho = await pagina.evaluate(() => ({documento: document.documentElement.scrollWidth, ventana: innerWidth}));
    assert.ok(ancho.documento <= ancho.ventana + 1, `${etiqueta}: ${JSON.stringify(ancho)}`);
}

async function captura(pagina, nombre) {
    if (!capturas) return;
    await mkdir(capturas, {recursive: true});
    await pagina.evaluate(() => document.fonts.ready);
    await pagina.screenshot({path: join(capturas, nombre + '.png'), animations: 'disabled'});
}

async function accesibilidad(pagina, selector) {
    if (!process.env.AXE_MODULE) return;
    await pagina.addScriptTag({path: process.env.AXE_MODULE});
    const violaciones = await pagina.evaluate(async ambito => (await window.axe.run(ambito, {
        runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa']},
    })).violations.map(v => [v.id, v.nodes.map(n => n.target)]), selector);
    assert.deepEqual(violaciones, []);
}

try {
    gestionar('migrate', '--noinput', '--verbosity', '0');
    ejecutar('from tests.browser.punto_venta_django import preparar_datos; preparar_datos()');
    const foto = join(temporal, 'pantalla.png');
    ejecutar(`from PIL import Image, ImageDraw; i=Image.new('RGB',(800,480),'#f1f5f7'); d=ImageDraw.Draw(i); d.rounded_rectangle((35,35,765,445),16,fill='white',outline='#237c91',width=3); d.text((74,90),'STOCKEX / DIAGNOSTICO SINTETICO',fill='#142d38',font_size=30); d.text((74,175),'Punto de venta / catálogo',fill='#1c6273',font_size=22); d.text((74,240),'La lista de productos tardó en abrir.',fill='#142d38',font_size=20); i.save(${JSON.stringify(foto)})`);
    const puerto = createServer();
    await new Promise(resolve => puerto.listen(0, '127.0.0.1', resolve));
    direccion = `127.0.0.1:${puerto.address().port}`;
    await new Promise(resolve => puerto.close(resolve));
    origen = 'http://' + direccion;
    await iniciarDjango();
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ['--no-sandbox']});
    const perfil = await nuevoContexto();
    const pagina = await perfil.newPage();
    await entrar(pagina, vendedor);

    for (const [ruta, esperado] of [['/caja/', 'caja'], ['/fiados/', 'fiados'], ['/productos/', 'productos'], ['/cotizaciones/', 'cotizaciones']]) {
        await pagina.goto(origen + ruta);
        const dialogo = await abrirReporte(pagina);
        assert.equal(await dialogo.locator(modulo).inputValue(), esperado);
        await pagina.keyboard.press('Escape');
        await dialogo.waitFor({state: 'hidden'});
        assert.equal(new URL(pagina.url()).pathname, ruta);
        assert.equal(await pagina.locator('#stockex-soporte-toggle').evaluate(n => n === document.activeElement), true);
    }
    console.log('OK ayuda en Caja, Fiados, Productos y Cotizaciones, teclado y retorno de foco');

    await pagina.goto(origen + '/pos/');
    const ayuda = pagina.getByRole('button', {name: 'Ayuda', exact: true});
    await ayuda.click();
    await pagina.getByRole('dialog', {name: 'Ayuda del punto de venta'}).getByRole('link', {name: 'Reportar un problema'}).click();
    const desdeAyuda = pagina.getByRole('dialog', {name: 'Reportar un problema'});
    await desdeAyuda.locator(modulo).waitFor();
    await pagina.keyboard.press('Escape');
    await desdeAyuda.waitFor({state: 'hidden'});
    assert.equal(await ayuda.evaluate(n => n === document.activeElement), true);
    await pagina.locator('label[for="pos-modo-rapida"]').click();
    await pagina.locator('#pos-monto').fill('723');
    await perfil.route('**/pos/registrar-venta/', async ruta => {
        const respuesta = await ruta.fetch();
        assert.equal(respuesta.status(), 201, await respuesta.text());
        await ruta.abort('failed');
    }, {times: 1});
    await pagina.locator('#pos-registrar').click();
    await pagina.locator("#pos-confirmar").click();
    await pagina.getByRole('button', {name: 'Reintentar registro'}).waitFor();
    const vendedorId = await pagina.locator('[data-punto-venta]').getAttribute('data-usuario');
    const clavePos = `stockex.pos.pendiente.v1.${vendedorId}`;
    const intento = await leerIntento(pagina, clavePos);
    const integridad = finanzas();
    assert.ok(intento.clave && intento.cuerpo);
    await pagina.setViewportSize({width: 390, height: 844});
    const dialogo = await abrirReporte(pagina);
    assert.equal(await dialogo.locator(modulo).inputValue(), 'pos');
    await dialogo.getByLabel('Categoría').selectOption('sistema');
    await dialogo.getByLabel('Asunto').fill('El catálogo del POS tarda en abrir');
    await dialogo.getByLabel('Descripción').fill('La búsqueda tarda varios segundos y la lista de productos aparece después.');
    await dialogo.getByLabel('Impacto en tu trabajo').selectOption('dificultad');
    await dialogo.getByLabel('Seleccionar imágenes').setInputFiles([foto, foto]);
    assert.equal(await dialogo.getByRole('img', {name: /Vista previa/}).count(), 2);
    await dialogo.getByRole('button', {name: 'Quitar foto 2'}).click();
    assert.equal(await dialogo.getByRole('img', {name: /Vista previa/}).count(), 1);
    await validarAncho(pagina, 'diálogo a 390 px');
    await accesibilidad(pagina, '#stockex-soporte-dialogo');
    await captura(pagina, 'reporte-pos-390');

    await pagina.evaluate(() => {
        const original = window.fetch;
        let perder = true;
        window.fetch = async (url, opciones) => {
            const respuesta = await original(url, opciones);
            if (perder && String(url).includes('/ayuda/reportar/') && opciones?.method === 'POST') {
                perder = false;
                throw new Error('Respuesta perdida simulada');
            }
            return respuesta;
        };
    });
    await dialogo.getByRole('button', {name: 'Enviar reporte'}).click();
    await dialogo.getByText(/No pudimos confirmar el envío/).waitFor();
    assert.match(await dialogo.getByLabel('Descripción').inputValue(), /varios segundos/);
    await dialogo.getByRole('button', {name: 'Enviar reporte'}).click();
    await dialogo.getByText(/Reporte enviado/).waitFor();
    await pagina.keyboard.press('Escape');
    await dialogo.waitFor({state: 'hidden'});
    assert.deepEqual(await leerIntento(pagina, clavePos), intento);
    assert.equal(await pagina.getByRole('button', {name: 'Reintentar registro'}).isVisible(), true);
    assert.equal(finanzas(), integridad);
    assert.equal(ejecutar('from inventario.models_soporte import IncidenciaSoporte, AdjuntoSoporte; print(IncidenciaSoporte.objects.count(), AdjuntoSoporte.objects.count())'), '1 1');
    console.log('OK POS pendiente, caja abierta, vista previa, respuesta perdida y reintento idempotente');

    await pagina.goto(origen + '/ayuda/mis-reportes/');
    await pagina.getByRole('link', {name: 'El catálogo del POS tarda en abrir'}).click();
    const propio = pagina.url();
    const urlFoto = await pagina.getByRole('link', {name: 'Abrir fotografía 1'}).getAttribute('href');
    await pagina.locator('img.soporte-vista').scrollIntoViewIfNeeded();
    await pagina.waitForFunction(() => document.querySelector('img.soporte-vista').naturalWidth > 0);
    await pararDjango();
    await iniciarDjango();
    assert.equal((await fetch(origen + urlFoto, {redirect: 'manual'})).status, 302);
    await entrar(pagina, vendedor);
    await pagina.goto(propio);
    assert.equal((await peticionWeb(pagina, 'get', origen + urlFoto)).status(), 200);
    const perfilAjeno = await nuevoContexto();
    const ajeno = await perfilAjeno.newPage();
    await entrar(ajeno, otro);
    assert.equal((await peticionWeb(ajeno, 'get', origen + urlFoto, {maxRedirects: 0})).status(), 404);
    assert.equal((await ajeno.goto(propio)).status(), 404);
    await perfilAjeno.close();
    console.log('OK acceso privado y persistencia de fotografía tras reiniciar Django');

    const perfilAdmin = await nuevoContexto();
    const operador = await perfilAdmin.newPage();
    await entrar(operador, admin);
    await operador.goto(origen + '/notificaciones/');
    const enlace = operador.locator('.list-group-item').filter({hasText: 'Nuevo reporte de soporte'}).getByRole('link', {name: 'Ver'});
    await enlace.click();
    const administracion = operador.url();
    await operador.getByLabel('Respuesta al vendedor').fill('¿Desde cuándo se presenta el problema?');
    await operador.getByLabel('Estado', {exact: true}).selectOption('espera');
    await operador.getByLabel('Prioridad', {exact: true}).selectOption('alta');
    await operador.getByRole('button', {name: 'Guardar seguimiento'}).click();
    await operador.getByText('¿Desde cuándo se presenta el problema?').waitFor();
    await pagina.goto(origen + '/notificaciones/');
    await pagina.locator('.list-group-item').filter({hasText: 'Soporte solicita más información'}).getByRole('link', {name: 'Ver'}).click();
    await pagina.getByLabel('Agregar información').fill('Ocurre desde hoy en la mañana.');
    await pagina.getByRole('button', {name: 'Enviar información'}).click();
    await pagina.getByText('Ocurre desde hoy en la mañana.').waitFor();
    await operador.reload();
    await operador.getByLabel('Respuesta al vendedor').fill('Prueba de resolución del reporte.');
    await operador.getByLabel('Estado', {exact: true}).selectOption('resuelto');
    await operador.getByRole('button', {name: 'Guardar seguimiento'}).click();
    const resolver = operador.getByRole('dialog', {name: 'Cambiar estado del reporte'});
    await resolver.getByText(/Resuelto/).waitFor();
    await resolver.getByRole('button', {name: 'Cancelar'}).click();
    assert.equal(await operador.getByLabel('Respuesta al vendedor').inputValue(), 'Prueba de resolución del reporte.');
    await operador.getByRole('button', {name: 'Guardar seguimiento'}).click();
    await resolver.getByRole('button', {name: 'Guardar estado'}).click();
    await operador.getByText('Prueba de resolución del reporte.', {exact: true}).waitFor();
    assert.equal(finanzas(), integridad);
    console.log('OK notificaciones autorizadas, respuesta administrativa y seguimiento del vendedor');

    for (const width of [320, 390, 768, 1366]) {
        await operador.setViewportSize({width, height: 900});
        for (const tema of ['light', 'dark']) {
            if (await operador.locator('html').getAttribute('data-bs-theme') !== tema) {
                await operador.locator('#dark-mode-toggle').click();
            }
            for (const ruta of ['/ayuda/', '/ayuda/reportar/', '/ayuda/mesa/', administracion]) {
                await operador.goto(new URL(ruta, origen).href);
                await validarAncho(operador, `${tema} ${width}px ${ruta}`);
            }
            if (width === 1366 && tema === 'dark') {
                await accesibilidad(operador, '#main-content');
                await captura(operador, 'detalle-admin-1366-oscuro');
            }
            if (width === 768 && tema === 'light') {
                await operador.goto(origen + '/ayuda/mesa/');
                await accesibilidad(operador, '#main-content');
                await captura(operador, 'mesa-admin-768');
            }
        }
        console.log(`OK ${width}px · temas claro y oscuro, formulario, ayuda, mesa y detalle`);
    }
    await operador.setViewportSize({width: 320, height: 844});
    await operador.goto(origen + '/ayuda/reportar/');
    await operador.getByRole('button', {name: /^Cuenta de /}).click();
    await operador.emulateMedia({forcedColors: 'active'});
    assert.equal(await operador.locator('#btn-alto-contraste, #stockex-idioma').count(), 0);
    await operador.keyboard.press('Escape');
    await validarAncho(operador, 'colores forzados a 320px');
    await operador.emulateMedia({forcedColors: 'none'});
    await accesibilidad(operador, '#main-content');
    console.log('OK reflujo con colores forzados y axe-core en tema estándar a 320px');
    await perfilAdmin.close();
    await perfil.close();
} catch (error) {
    console.error(log.slice(-25).join(''));
    throw error;
} finally {
    await browser?.close();
    await pararDjango();
    await rm(temporal, {force: true, recursive: true});
}
