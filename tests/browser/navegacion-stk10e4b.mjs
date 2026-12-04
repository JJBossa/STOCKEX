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
const vendedor = 'Valentina.Fernandez.Gonzalez';
const admin = 'Alejandro.Rodriguez.Montenegro';
const nombreLargo = 'Administracion' + 'Operaciones'.repeat(12);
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

async function contexto({avisosPrimerUso = false} = {}) {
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
    if (!avisosPrimerUso) await perfil.addInitScript(() => localStorage.setItem('primer_uso_favoritos', 'true'));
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

async function verificarBarra(pagina, usuario, ancho, tema) {
    const cuenta = boton(pagina, 'cuenta');
    const soporte = boton(pagina, 'soporte');
    assert.equal(await cuenta.getAttribute('aria-label'), `Cuenta de ${usuario}`);
    assert.equal(await soporte.getAttribute('aria-label'), 'Soporte');
    assert.equal(await soporte.getAttribute('title'), 'Soporte');
    assert.equal(await soporte.locator('.bi-question-circle').count(), 1);
    assert.equal(await soporte.getByText('Soporte').isVisible(), ancho >= 576);
    const nombre = cuenta.locator('.stockex-account-name');
    assert.equal(await nombre.isVisible(), ancho >= 576);
    if (ancho >= 576) {
        assert.equal(await nombre.textContent(), usuario);
        assert.ok(await nombre.evaluate(n => n.scrollWidth <= n.clientWidth + 1), `${usuario}, ${ancho}, ${tema}`);
    }
    const medidas = await pagina.locator('.stockex-topbar').evaluate(barra => {
        const borde = barra.getBoundingClientRect();
        const controles = [...barra.querySelectorAll('button[aria-controls]:not(.dropdown-item), #dark-mode-toggle')]
            .map(n => n.getBoundingClientRect());
        const titulo = barra.querySelector('.stockex-section-title').getBoundingClientRect();
        return {
            altura: borde.height,
            alineados: controles.every(r => Math.abs((r.top + r.bottom) / 2 - (borde.top + borde.bottom) / 2) <= 1),
            separados: controles.every((r, i) => r.left >= (controles[i - 1]?.right ?? borde.left) && r.right <= borde.right),
            tituloLibre: titulo.left >= controles[0].right && titulo.right <= controles[1].left,
        };
    });
    assert.deepEqual(medidas, {altura: 60, alineados: true, separados: true, tituloLibre: true}, `${ancho}, ${tema}`);
}

async function verificarTextosCuenta(cuenta, usuario, unaLinea = false) {
    const nombre = cuenta.locator('.stockex-account-header strong');
    assert.equal(await nombre.textContent(), usuario);
    if (unaLinea) assert.equal(await nombre.evaluate(n => {
        const texto = document.createRange();
        texto.selectNodeContents(n);
        return texto.getClientRects().length;
    }), 1);
    const recortados = await cuenta.evaluate(panel => {
        const borde = panel.getBoundingClientRect();
        return [...panel.querySelectorAll('.stockex-account-header strong, .stockex-account-header small, .dropdown-item')]
            .filter(n => {
                const texto = document.createRange();
                texto.selectNodeContents(n);
                return [...texto.getClientRects()].some(r => r.left < borde.left || r.right > borde.right || r.bottom > borde.bottom);
            }).map(n => n.textContent.trim());
    });
    assert.deepEqual(recortados, []);
    assert.equal(await cuenta.evaluate(n => n.scrollWidth <= n.clientWidth + 1), true);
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
from django.contrib.auth.models import Group, User
from inventario.models import NotificacionUsuario
from tests.browser.punto_venta_django import preparar_datos
preparar_datos()
admin = User.objects.get(username="pos-administrador")
admin.username = "${admin}"
admin.save(update_fields=["username"])
User.objects.filter(username="pos-vendedor-a").update(username="${vendedor}")
User.objects.create_user("${nombreLargo}", password="Prueba-local-STK04B!").groups.add(Group.objects.get(name="Administrador"))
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
    await enlace.click();
    const consulta = comercial.locator('#stockex-consulta-operativa');
    await consulta.getByRole('heading', {name: 'Mis reportes'}).waitFor();
    await consulta.getByRole('button', {name: 'Volver a la operación'}).click();
    assert.equal(perfilVendedor.pages().length, 1);
    assert.equal(await comercial.locator('#pos-monto').inputValue(), '742');
    await comercial.setViewportSize({width: 390, height: 844});
    await comercial.locator('#stockex-nav-toggle').click();
    await comercial.locator('#stockex-sidebar [data-soporte-abrir]').click();
    await dialogo.locator('#soporte_modulo').waitFor();
    await comercial.keyboard.press('Escape');
    await dialogo.waitFor({state: 'hidden'});
    assert.equal(await comercial.locator('#stockex-nav-toggle').evaluate(n => n === document.activeElement), true);
    await abrir(comercial, 'notificaciones');
    await panel(comercial, 'notificaciones').locator('[data-notificaciones-todas]').click();
    await consulta.getByRole('heading', {name: 'Notificaciones'}).waitFor();
    await consulta.getByRole('button', {name: 'Volver a la operación'}).click();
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
    gestionar('shell', '-c', `from django.contrib.auth.models import User; from inventario.models import NotificacionUsuario; NotificacionUsuario.objects.create(usuario=User.objects.get(username="${vendedor}"), tipo="info", titulo="<b>Prueba literal</b>", mensaje="Detalle")`);
    await abrir(comercial, 'notificaciones');
    await total(comercial, 1);
    await panel(comercial, 'notificaciones').getByText('<b>Prueba literal</b>').waitFor();
    assert.equal(await panel(comercial, 'notificaciones').locator('b').count(), 0);
    await panel(comercial, 'notificaciones').getByRole('link', {name: 'Ver todas las notificaciones'}).click();
    await comercial.getByRole('button', {name: 'Marcar Leída'}).click();
    await total(comercial, 0);
    console.log('OK POS conserva el importe y el carrito, consulta interna, diálogo desde el lateral y marcado individual');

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

    for (const [rol, pagina, ruta, usuario] of [['vendedor', comercial, '/pos/', vendedor], ['administrador', operador, '/', admin]]) {
        await pagina.goto(origen + ruta);
        for (const ancho of [320, 390, 768, 1024, 1366]) {
            await pagina.setViewportSize({width: ancho, height: ancho < 768 ? 844 : 900});
            for (const [tema, nombreTema] of [['light', 'claro'], ['dark', 'oscuro']]) {
                if (await pagina.locator('html').getAttribute('data-bs-theme') !== tema) await pagina.locator('#dark-mode-toggle').click();
                await verificarBarra(pagina, usuario, ancho, tema);
                for (const vista of ['notificaciones', 'soporte', 'cuenta']) {
                    await abrir(pagina, vista);
                    if (vista === 'notificaciones') await pagina.waitForFunction(
                        () => !document.querySelector('[data-notificaciones-estado]').textContent.startsWith('Cargando'),
                    );
                    await sinDesborde(pagina, ancho, tema, vista);
                    if (vista === 'cuenta') await verificarTextosCuenta(panel(pagina, vista), usuario, ancho >= 390);
                    if (ancho === 320 || ancho === 1366) await axe(pagina, '.stockex-topbar');
                    if (vista === 'cuenta' && [390, 1366].includes(ancho)) {
                        await foto(pagina, `despues-${rol}-${ancho}-${nombreTema}`);
                    }
                    await pagina.keyboard.press('Escape');
                    await panel(pagina, vista).waitFor({state: 'hidden'});
                    assert.equal(await pagina.locator(':focus').getAttribute('id'), `stockex-${vista}-toggle`);
                }
            }
        }
        await pagina.setViewportSize({width: 320, height: 680});
        await pagina.locator('#dark-mode-toggle').focus();
        await pagina.keyboard.press('Tab');
        assert.equal(await pagina.locator(':focus').getAttribute('id'), 'stockex-cuenta-toggle');
        assert.equal(await boton(pagina, 'cuenta').evaluate(n => n.matches(':focus-visible')), true);
        await pagina.keyboard.press('Enter');
        await panel(pagina, 'cuenta').waitFor();
        await pagina.keyboard.press('Tab');
        assert.ok(await panel(pagina, 'cuenta').evaluate(n => n.contains(document.activeElement)));
        await pagina.keyboard.press('Escape');
        assert.equal(await pagina.locator(':focus').getAttribute('id'), 'stockex-cuenta-toggle');
        await abrir(pagina, 'cuenta');
        await pagina.locator('#stockex-section-title').click();
        await panel(pagina, 'cuenta').waitFor({state: 'hidden'});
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

    const perfilLargo = await contexto({avisosPrimerUso: true});
    const cuentaLarga = await perfilLargo.newPage();
    await entrar(cuentaLarga, nombreLargo);
    for (const ancho of [320, 1366]) {
        await cuentaLarga.setViewportSize({width: ancho, height: 844});
        if (ancho === 1366) {
            assert.ok(await cuentaLarga.locator('.stockex-account-name').evaluate(n =>
                n.scrollWidth > n.clientWidth && getComputedStyle(n).textOverflow === 'ellipsis'));
        }
        await abrir(cuentaLarga, 'cuenta');
        await sinDesborde(cuentaLarga, ancho, 'claro, nombre largo', 'cuenta');
        await verificarTextosCuenta(panel(cuentaLarga, 'cuenta'), nombreLargo);
        if (ancho === 1366) {
            await cuentaLarga.locator('.primer-uso-mensaje').waitFor();
            assert.ok(await panel(cuentaLarga, 'cuenta').locator('.stockex-account-header strong').evaluate(n => {
                const r = n.getBoundingClientRect();
                return n.contains(document.elementFromPoint(r.right - 8, r.top + 12));
            }));
        }
        await cuentaLarga.keyboard.press('Escape');
    }
    await cuentaLarga.setViewportSize({width: 320, height: 280});
    await abrir(cuentaLarga, 'cuenta');
    const panelLargo = panel(cuentaLarga, 'cuenta');
    await panelLargo.getByText('Accesibilidad', {exact: true}).click();
    await sinDesborde(cuentaLarga, 320, 'claro, altura reducida', 'cuenta');
    const salir = panelLargo.getByRole('button', {name: 'Cerrar sesión'});
    await salir.scrollIntoViewIfNeeded();
    assert.ok(await salir.evaluate(n => {
        const r = n.getBoundingClientRect();
        return n.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
    }));
    await perfilLargo.close();
    console.log('OK nombre largo con elipsis en el botón, nombre completo en el menú y desplazamiento con altura reducida');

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
