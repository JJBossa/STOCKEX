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
import {peticionWeb} from './transporte-web.mjs';

const {chromium} = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || 'playwright');
const raiz = fileURLToPath(new URL('../../', import.meta.url));
const temporal = await mkdtemp(join(tmpdir(), 'stk10e4b-navegacion-'));
const entorno = {
    ...process.env, DEBUG: 'True', ALLOWED_HOSTS: '127.0.0.1',
    SECRET_KEY: randomBytes(40).toString('hex'),
    DATABASE_URL: 'sqlite:///' + join(temporal, 'prueba.sqlite3'),
    SOPORTE_ADJUNTOS_HABILITADOS: 'false', CIERRE_CORREO_HABILITADO: 'false',
    DOCUMENTOS_CORREO_HABILITADOS: 'false',
};
const capturas = process.env.STOCKEX_CAPTURAS;
const vendedor = 'pos-vendedor-a';
const admin = 'pos-administrador';
let browser, django, origen;
const log = [];
const errores = [];

function gestionar(...argumentos) {
    const resultado = spawnSync(process.env.PYTHON || 'python', ['manage.py', ...argumentos], {
        cwd: raiz, env: entorno, encoding: 'utf8',
    });
    assert.equal(resultado.status, 0, resultado.stderr || resultado.stdout);
    return resultado.stdout;
}

async function contexto() {
    const perfil = await browser.newContext({locale: 'pt-BR', reducedMotion: 'reduce'});
    if (process.env.POS_CDN_LOCAL) {
        await perfil.route('https://cdn.jsdelivr.net/**', ruta => {
            const nombre = basename(new URL(ruta.request().url()).pathname);
            const tipo = nombre.endsWith('.css') ? 'text/css' : nombre.endsWith('.js') ? 'text/javascript' : 'font/woff2';
            return ruta.fulfill({path: join(process.env.POS_CDN_LOCAL, nombre), contentType: tipo});
        });
    }
    await perfil.addCookies([{name: 'django_language', value: 'en', url: origen}]);
    await perfil.addInitScript(() => localStorage.setItem('altoContraste', 'true'));
    return perfil;
}

async function entrar(pagina, usuario, destino = '/') {
    await pagina.goto(origen + '/login/');
    await pagina.locator('#id_username').fill(usuario);
    await pagina.locator('#id_password').fill('Prueba-local-STK04B!');
    await Promise.all([
        pagina.waitForURL(origen + destino),
        pagina.getByRole('button', {name: 'Iniciar sesión', exact: true}).click(),
    ]);
}

const boton = (pagina, nombre) => pagina.locator('#stockex-' + nombre + '-toggle');
const panel = (pagina, nombre) => pagina.locator('#stockex-' + nombre + '-panel');
const total = (pagina, cantidad) => pagina.waitForFunction(cantidad => {
    const campana = document.querySelector('#stockex-notificaciones-toggle');
    return campana.getAttribute('aria-label').includes(
        cantidad === null ? 'cantidad sin confirmar' : `, ${cantidad} aviso`,
    );
}, cantidad);

async function abrir(pagina, nombre) {
    await boton(pagina, nombre).click();
    await panel(pagina, nombre).waitFor();
    assert.equal(await pagina.locator('.stockex-topbar .dropdown-menu.show').count(), 1);
}

async function sinDesborde(pagina, ancho, tema, nombre) {
    const medida = await panel(pagina, nombre).evaluate(n => {
        const r = n.getBoundingClientRect();
        return [document.documentElement.scrollWidth, innerWidth, r.left, r.right, r.bottom, innerHeight];
    });
    assert.ok(medida[0] <= medida[1] + 1 && medida[2] >= 0 && medida[3] <= medida[1] + 1 && medida[4] <= medida[5] + 1,
        `${nombre}, ${tema}, ${ancho}: ${medida}`);
}

async function axe(pagina, ambito) {
    if (!process.env.AXE_MODULE) return;
    if (!await pagina.evaluate(() => Boolean(window.axe))) await pagina.addScriptTag({path: process.env.AXE_MODULE});
    const hallazgos = await pagina.evaluate(async ambito => (await window.axe.run(ambito, {
        runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa']},
    })).violations.map(v => [v.id, v.nodes.map(n => n.target)]), ambito);
    assert.deepEqual(hallazgos, []);
}

async function foto(pagina, nombre) {
    if (!capturas) return;
    await mkdir(capturas, {recursive: true});
    await pagina.evaluate(() => document.fonts.ready);
    await pagina.screenshot({path: join(capturas, nombre + '.png'), animations: 'disabled'});
}

try {
    gestionar('migrate', '--noinput', '--verbosity', '0');
    gestionar('shell', '-c', `
from django.contrib.auth.models import User
from inventario.models import NotificacionUsuario
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
admin = User.objects.get(username="pos-administrador")
NotificacionUsuario.objects.bulk_create([
    NotificacionUsuario(usuario=admin, tipo="info", titulo=f"Aviso administrativo {i}", mensaje="Texto privado")
    for i in range(101)
])
NotificacionUsuario.objects.create(usuario=admin, tipo="info", titulo="Aviso revisado", mensaje="Sin detalle", leida=True)
NotificacionUsuario.objects.create(usuario=admin, tipo="soporte_admin", titulo="Asunto reservado", mensaje="Mensaje reservado", url_relacionada="/ayuda/mesa/")
`);
    const puerto = createServer();
    await new Promise(resolver => puerto.listen(0, '127.0.0.1', resolver));
    const direccion = '127.0.0.1:' + puerto.address().port;
    await new Promise(resolver => puerto.close(resolver));
    origen = 'http://' + direccion;
    django = spawn(process.env.PYTHON || 'python', ['manage.py', 'runserver', '--noreload', direccion], {
        cwd: raiz, env: entorno,
    });
    django.stderr.on('data', datos => log.push(String(datos)));
    for (let inicio = 0; inicio < 100; inicio++) {
        if (await fetch(origen + '/login/').then(r => r.ok).catch(() => false)) break;
        await esperar(100);
    }
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ['--no-sandbox']});
    const perfilVendedor = await contexto();
    const comercial = await perfilVendedor.newPage();
    comercial.on('pageerror', error => errores.push(error.message));
    await entrar(comercial, vendedor);
    await total(comercial, 0);
    assert.equal(await comercial.locator('.stockex-bell-count').isVisible(), false);
    await abrir(comercial, 'notificaciones');
    await panel(comercial, 'notificaciones').getByText('No tienes notificaciones.').waitFor();
    await comercial.locator('#stockex-section-title').click();
    await panel(comercial, 'notificaciones').waitFor({state: 'hidden'});
    await abrir(comercial, 'soporte');
    assert.deepEqual(await panel(comercial, 'soporte').locator('a').evaluateAll(nodos => nodos.map(n => new URL(n.href).pathname)),
        ['/ayuda/reportar/', '/ayuda/mis-reportes/', '/ayuda/']);
    await Promise.all([
        comercial.waitForURL(origen + '/ayuda/reportar/'),
        panel(comercial, 'soporte').getByRole('link', {name: /^Reportar un problema/}).click(),
    ]);
    await comercial.goto(origen + '/');
    await abrir(comercial, 'cuenta');
    const cuenta = panel(comercial, 'cuenta');
    assert.equal(await cuenta.getByText('Vendedor', {exact: true}).count(), 1);
    assert.equal(await cuenta.getByRole('link', {name: 'Mi panel'}).count(), 1);
    assert.equal(await cuenta.getByRole('link', {name: /Notificaciones|Ayuda|Mis reportes/}).count(), 0);
    assert.equal(await cuenta.locator('#stockex-idioma, #btn-alto-contraste').count(), 0);
    assert.equal(await comercial.locator('html').getAttribute('lang'), 'es');
    assert.equal(await comercial.locator('html').getAttribute('data-stockex-contrast'), null);
    await cuenta.locator('summary').press('Space');
    await cuenta.getByRole('button', {name: 'Aumentar tamaño del texto'}).click();
    assert.equal(await comercial.locator('html').evaluate(n => n.style.fontSize), '110%');
    await comercial.reload();
    assert.equal(await comercial.locator('html').evaluate(n => n.style.fontSize), '110%');
    await abrir(comercial, 'cuenta');
    await cuenta.locator('summary').click();
    await cuenta.getByRole('button', {name: 'Disminuir tamaño del texto'}).click();
    await cuenta.getByRole('checkbox', {name: 'Atajos con una sola letra'}).uncheck();
    await comercial.keyboard.press('Escape');
    await comercial.locator('#main-content').focus();
    await comercial.keyboard.press('v');
    assert.equal(new URL(comercial.url()).pathname, '/');
    await abrir(comercial, 'cuenta');
    await cuenta.getByRole('checkbox', {name: 'Atajos con una sola letra'}).check();
    await comercial.keyboard.press('Escape');
    await comercial.locator('#main-content').focus();
    await Promise.all([comercial.waitForURL(origen + '/pos/'), comercial.keyboard.press('v')]);
    console.log('OK vendedor, avisos vacíos, ayuda desde Inicio, español y preferencias antiguas');

    await comercial.locator('label[for="pos-modo-rapida"]').click();
    await comercial.locator('#pos-monto').fill('742');
    await abrir(comercial, 'soporte');
    await panel(comercial, 'soporte').locator('[data-soporte-abrir]').click();
    const dialogo = comercial.getByRole('dialog', {name: 'Reportar un problema'});
    await dialogo.locator('#soporte_modulo').waitFor();
    assert.equal(await dialogo.locator('#soporte_modulo').inputValue(), 'pos');
    await panel(comercial, 'soporte').waitFor({state: 'hidden'});
    await comercial.keyboard.press('Escape');
    await dialogo.waitFor({state: 'hidden'});
    assert.equal(await boton(comercial, 'soporte').evaluate(n => n === document.activeElement), true);
    assert.equal(await comercial.locator('#pos-monto').inputValue(), '742');
    await abrir(comercial, 'soporte');
    const enlace = panel(comercial, 'soporte').getByRole('link', {name: /^Mis reportes/});
    assert.equal(await enlace.getAttribute('rel'), 'noopener');
    const [secundaria] = await Promise.all([perfilVendedor.waitForEvent('page'), enlace.click()]);
    await secundaria.waitForURL(/\/login\/\?next=/);
    await secundaria.close();
    assert.equal(await comercial.locator('#pos-monto').inputValue(), '742');
    await comercial.setViewportSize({width: 390, height: 844});
    await comercial.locator('#stockex-nav-toggle').click();
    await comercial.locator('#stockex-sidebar [data-soporte-abrir]').click();
    await dialogo.locator('#soporte_modulo').waitFor();
    await comercial.keyboard.press('Escape');
    await dialogo.waitFor({state: 'hidden'});
    assert.equal(await comercial.locator('#stockex-nav-toggle').evaluate(n => n === document.activeElement), true);
    await abrir(comercial, 'notificaciones');
    assert.equal(await panel(comercial, 'notificaciones').locator('[data-notificaciones-todas]').getAttribute('target'), '_blank');
    await comercial.keyboard.press('Escape');
    await comercial.locator('label[for="pos-modo-detallada"]').click();
    await comercial.locator('[data-consulta]').fill('Jugo de manzana');
    await comercial.getByRole('option').filter({hasText: 'Jugo de manzana'}).click();
    const cantidad = comercial.getByRole('textbox', {name: 'Cantidad de Jugo de manzana'});
    await cantidad.fill('2');
    await abrir(comercial, 'soporte');
    await panel(comercial, 'soporte').locator('[data-soporte-abrir]').click();
    await dialogo.locator('#soporte_modulo').waitFor();
    await comercial.keyboard.press('Escape');
    assert.equal(await cantidad.inputValue(), '2');
    await comercial.goto(origen + '/');
    gestionar('shell', '-c', 'from django.contrib.auth.models import User; from inventario.models import NotificacionUsuario; NotificacionUsuario.objects.create(usuario=User.objects.get(username="pos-vendedor-a"), tipo="info", titulo="<b>Prueba literal</b>", mensaje="Detalle")');
    await abrir(comercial, 'notificaciones');
    await total(comercial, 1);
    await panel(comercial, 'notificaciones').getByText('<b>Prueba literal</b>').waitFor();
    assert.equal(await panel(comercial, 'notificaciones').locator('b').count(), 0);
    await panel(comercial, 'notificaciones').getByRole('link', {name: 'Ver todas las notificaciones'}).click();
    await comercial.getByRole('button', {name: 'Marcar Leída'}).click();
    await total(comercial, 0);
    console.log('OK POS conserva el importe y el carrito, nueva pestaña segura, diálogo desde el lateral y marcado individual');

    const perfilAdmin = await contexto();
    const operador = await perfilAdmin.newPage();
    operador.on('pageerror', error => errores.push(error.message));
    await entrar(operador, admin);
    await total(operador, 102);
    assert.equal(await operador.locator('.stockex-bell-count').textContent(), '99+');
    await operador.evaluate(() => {
        const red = window.fetch;
        let fallo = true;
        window.fetch = (url, opciones) => {
            if (fallo && String(url).includes('vista=panel')) {
                fallo = false;
                return Promise.reject(new Error('Corte simulado'));
            }
            return red(url, opciones);
        };
    });
    await abrir(operador, 'notificaciones');
    await total(operador, null);
    await panel(operador, 'notificaciones').getByText('No pudimos cargar las notificaciones.').waitFor();
    await panel(operador, 'notificaciones').getByRole('button', {name: 'Reintentar'}).click();
    await total(operador, 102);
    assert.equal(await panel(operador, 'notificaciones').locator('ul li').count(), 5);
    await panel(operador, 'notificaciones').getByText('Actualización de la mesa de ayuda').waitFor();
    assert.equal(await panel(operador, 'notificaciones').getByText(/Asunto reservado|Mensaje reservado/).count(), 0);
    assert.equal(await panel(operador, 'notificaciones').getByText('Leída', {exact: true}).count(), 1);
    await boton(operador, 'soporte').click();
    await panel(operador, 'notificaciones').waitFor({state: 'hidden'});
    await panel(operador, 'soporte').getByRole('link', {name: /^Mesa de ayuda/}).waitFor();
    await operador.keyboard.press('Escape');
    assert.equal(await boton(operador, 'soporte').evaluate(n => n === document.activeElement), true);
    await operador.evaluate(() => {
        const red = window.fetch;
        window.consultasCampana = 0;
        window.fetch = (url, opciones) => {
            if (String(url).includes('/api/notificaciones/')) window.consultasCampana += 1;
            return red(url, opciones);
        };
        Object.defineProperty(document, 'hidden', {value: true, configurable: true});
        document.dispatchEvent(new Event('visibilitychange'));
        const canal = new BroadcastChannel('stockex-notificaciones');
        canal.postMessage('actualizar');
        canal.close();
    });
    await esperar(120);
    assert.equal(await operador.evaluate(() => window.consultasCampana), 0);
    await operador.evaluate(() => {
        delete document.hidden;
        document.dispatchEvent(new Event('visibilitychange'));
    });
    await operador.waitForFunction(() => window.consultasCampana === 1);
    await fotoPaneles(operador);
    const otra = await perfilAdmin.newPage();
    await entrar(otra, admin);
    await total(otra, 102);
    await operador.goto(origen + '/notificaciones/');
    await operador.getByRole('button', {name: 'Marcar todas como leídas'}).click();
    await total(operador, 0);
    await otra.bringToFront();
    await total(otra, 0);
    await otra.close();
    console.log('OK administrador, 99+, cinco avisos con estado, fallo, reintento y sincronización entre pestañas');

    for (const [rol, pagina, ruta] of [['vendedor', comercial, '/pos/'], ['administrador', operador, '/']]) {
        await pagina.goto(origen + ruta);
        for (const ancho of [320, 390, 768, 1024, 1366]) {
            await pagina.setViewportSize({width: ancho, height: ancho < 768 ? 844 : 900});
            for (const [tema, nombreTema] of [['light', 'claro'], ['dark', 'oscuro']]) {
                if (await pagina.locator('html').getAttribute('data-bs-theme') !== tema) await pagina.locator('#dark-mode-toggle').click();
                for (const vista of ['notificaciones', 'soporte', 'cuenta']) {
                    await abrir(pagina, vista);
                    if (vista === 'notificaciones') await pagina.waitForFunction(
                        () => !document.querySelector('[data-notificaciones-estado]').textContent.startsWith('Cargando'),
                    );
                    await sinDesborde(pagina, ancho, tema, vista);
                    if (ancho === 320 || ancho === 1366) await axe(pagina, '.stockex-topbar');
                    if (vista === 'cuenta' && [390, 1366].includes(ancho)) {
                        await foto(pagina, `despues-${rol}-${ancho}-${nombreTema}`);
                    }
                    await pagina.keyboard.press('Escape');
                    await panel(pagina, vista).waitFor({state: 'hidden'});
                }
            }
        }
        await pagina.setViewportSize({width: 320, height: 680});
        await pagina.evaluate(() => localStorage.setItem('fontSize', '150'));
        await pagina.reload();
        await pagina.emulateMedia({forcedColors: 'active'});
        await boton(pagina, 'cuenta').focus();
        assert.equal(await boton(pagina, 'cuenta').evaluate(n => getComputedStyle(n).outlineStyle), 'solid');
        await boton(pagina, 'cuenta').press('Enter');
        await sinDesborde(pagina, 320, 'colores forzados y texto 150%', 'cuenta');
        await pagina.keyboard.press('Escape');
        await pagina.emulateMedia({forcedColors: 'none'});
        console.log(`OK ${rol} · cinco anchos, ambos temas, foco y colores forzados con texto ampliado`);
    }

    await abrir(operador, 'cuenta');
    await Promise.all([operador.waitForURL(origen + '/login/'), panel(operador, 'cuenta').getByRole('button', {name: 'Cerrar sesión'}).click()]);
    assert.equal((await peticionWeb(operador, 'get', origen + '/api/notificaciones/?vista=panel', {maxRedirects: 0})).status(), 302);
    assert.deepEqual(errores, []);
} catch (error) {
    console.error(log.slice(-20).join(''));
    throw error;
} finally {
    await browser?.close();
    if (django?.exitCode === null && django.signalCode === null) {
        const salida = new Promise(resolve => django.once('exit', resolve));
        django.kill('SIGTERM');
        await salida;
    }
    await rm(temporal, {recursive: true, force: true});
}

async function fotoPaneles(pagina) {
    if (!capturas) return;
    await pagina.setViewportSize({width: 1366, height: 900});
    await abrir(pagina, 'notificaciones');
    await panel(pagina, 'notificaciones').getByText('Actualización de la mesa de ayuda').waitFor();
    await foto(pagina, 'despues-panel-notificaciones');
    await boton(pagina, 'soporte').click();
    await panel(pagina, 'soporte').waitFor();
    await foto(pagina, 'despues-panel-soporte');
    await pagina.keyboard.press('Escape');
}
