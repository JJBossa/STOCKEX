import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {mkdir, mkdtemp, readFile, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as esperar} from "node:timers/promises";

const raiz = fileURLToPath(new URL("../../", import.meta.url));
const require = createRequire(import.meta.url);
const dependencias = process.env.STK10I_NODE_MODULES;
const paquete = nombre => dependencias ? join(dependencias, nombre) : nombre;
const playwright = process.env.PLAYWRIGHT_MODULE || paquete("playwright");
const navegadores = require(playwright);
const motorNavegador = process.env.STK10I_BROWSER || "chromium";
const {expect} = require(playwright + "/test");
const capturas = process.env.STK10I_CAPTURAS;
const bwip = require(paquete("bwip-js"));
const wasm = require.resolve(dependencias ? paquete("zxing-wasm/dist/reader/zxing_reader.wasm") : "zxing-wasm/reader/zxing_reader.wasm");
const zxing = join(dirname(wasm), "../iife/reader/index.js");
const productos = [
    ["7801610001523", "Coca-Cola"],
    ["7802175455912", "Pisco especial 35°, 1 litro"],
    ["7804330005925", "Vino Santa Rita, 2 litros"],
];
const [fotoCoca, fotoPisco, fotoVino] = process.argv.slice(2);
const fotos = [fotoCoca, fotoPisco, fotoVino];
assert.ok(process.argv.length === 2 || (process.argv.length === 5 && fotos.every(Boolean)),
    "Indica las tres fotos en el orden Coca-Cola, pisco y vino, u omite las tres.");

function ean13Valido(codigo) {
    if (!/^[0-9]{13}$/.test(codigo)) return false;
    let suma = 0;
    for (let i = 0; i < 12; i++) suma += Number(codigo[i]) * (i % 2 ? 3 : 1);
    return (suma + Number(codigo[12])) % 10 === 0;
}

async function decodificar(pagina, imagen, variante = {}) {
    return pagina.evaluate(async ({dato, variante}) => {
        const img = new Image();
        img.src = dato;
        await img.decode();
        const {angulo = 0, escala = 1, contraste = 100, reflejo = 0,
            centro = [0.53, 0.47], curvatura = 0, alterado = false, formatos, diagnostico = false, medir = false,
            recorte = [0, 0, 1, 1]} = variante;
        const [xOrigen, yOrigen, anchoOrigen, altoOrigen] = recorte.map((valor, i) => valor * (i % 2 ? img.height : img.width));
        const radianes = angulo * Math.PI / 180;
        const ancho = Math.round(anchoOrigen * escala), alto = Math.round(altoOrigen * escala);
        const lienzo = document.createElement("canvas");
        lienzo.width = Math.ceil(Math.abs(ancho * Math.cos(radianes)) + Math.abs(alto * Math.sin(radianes)));
        lienzo.height = Math.ceil(Math.abs(ancho * Math.sin(radianes)) + Math.abs(alto * Math.cos(radianes)));
        const ctx = lienzo.getContext("2d", {willReadFrequently: true});
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, lienzo.width, lienzo.height);
        ctx.translate(lienzo.width / 2, lienzo.height / 2);
        ctx.rotate(radianes);
        ctx.translate(-ancho / 2, -alto / 2);
        ctx.filter = `contrast(${contraste}%)`;
        if (curvatura) {
            for (let y = 0; y < alto; y++) {
                const desplazamiento = curvatura * Math.sin(Math.PI * y / alto);
                ctx.drawImage(img, 0, y / escala, img.width, 1 / escala, desplazamiento, y, ancho, 1);
            }
        } else {
            ctx.drawImage(img, xOrigen, yOrigen, anchoOrigen, altoOrigen, 0, 0, ancho, alto);
        }
        ctx.filter = "none";
        if (reflejo) {
            const x = ancho * centro[0], y = alto * centro[1];
            const brillo = ctx.createRadialGradient(x, y, 0, x, y, ancho * 0.15);
            brillo.addColorStop(0, `rgba(255, 255, 255, ${reflejo})`);
            brillo.addColorStop(1, "rgba(255, 255, 255, 0)");
            ctx.fillStyle = brillo;
            ctx.fillRect(0, 0, ancho, alto);
        }
        if (alterado) {
            // En el símbolo sintético de Coca-Cola cambia el último patrón R de 3 a 4.
            const modulo = 3, inicio = (ancho - 95 * modulo) / 2 + 85 * modulo;
            for (const [i, bit] of [..."1011100"].entries()) {
                ctx.fillStyle = bit === "1" ? "#000" : "#fff";
                ctx.fillRect(inicio + i * modulo, 36, modulo, alto - 72);
            }
        }
        const pixeles = ctx.getImageData(0, 0, lienzo.width, lienzo.height);
        const opciones = {tryHarder: true, tryRotate: true, maxNumberOfSymbols: 1};
        const {readBarcodes} = window.ZXingWASM;
        const inicio = performance.now();
        const [resultado] = await readBarcodes(pixeles, {
            ...opciones, formats: formatos ?? ["EAN13"], returnErrors: diagnostico,
        });
        if (diagnostico) return resultado && {codigo: resultado.text, valido: resultado.isValid, error: resultado.error};
        const [alternativo] = resultado || formatos ? [] : await readBarcodes(pixeles, {
            ...opciones, formats: ["EAN8", "UPCE", "Code128", "Code39"],
        });
        const lectura = resultado ?? alternativo;
        if (!lectura) return null;
        const formato = lectura.symbology === "Code39" ? "Code39" : lectura.format;
        const datos = {codigo: lectura.text, formato};
        if (formato === "UPCE" && lectura.extra) datos.impreso = JSON.parse(lectura.extra).UPCE;
        if (medir) datos.ms = performance.now() - inicio;
        return datos;
    }, {dato: imagen, variante});
}

const urlDatos = (buffer, mime = "image/png") => `data:${mime};base64,${buffer.toString("base64")}`;
const generar = async (bcid, text) => urlDatos(await bwip.toBuffer({
    bcid, text, scale: 3, height: 20, padding: 12, backgroundcolor: "FFFFFF",
}));

async function probarImagenes(navegador) {
    const pagina = await navegador.newPage();
    try {
        await pagina.addScriptTag({path: zxing});
        const inicioWasm = await pagina.evaluate(async base64 => {
            const datos = atob(base64);
            const wasmBinary = new Uint8Array(datos.length);
            for (let i = 0; i < datos.length; i++) wasmBinary[i] = datos.charCodeAt(i);
            const inicio = performance.now();
            await window.ZXingWASM.prepareZXingModule({
                overrides: {wasmBinary}, fireImmediately: true,
            });
            return performance.now() - inicio;
        }, (await readFile(wasm)).toString("base64"));
        console.log(`Inicio del motor WASM · ${inicioWasm.toFixed(1)} ms con binario local`);
        const variantes = [
            ["original", {}],
            ["90°", {angulo: 90}],
            ["180°", {angulo: 180}],
            ["270°", {angulo: 270}],
            ["15°", {angulo: 15}],
            ["75 % del tamaño", {escala: 0.75}],
            ["50 % del tamaño", {escala: 0.5}, true],
            ["50 % de contraste", {contraste: 50}],
            ["reflejo simulado", {reflejo: 0.85}],
        ];
        const lecturas = [], erroresFotos = [];
        for (const [i, [codigo, nombre]] of productos.entries()) {
            assert.ok(ean13Valido(codigo));
            for (let digito = 0; digito < 10; digito++) {
                if (String(digito) !== codigo.at(-1)) assert.ok(!ean13Valido(codigo.slice(0, -1) + digito));
            }
            const esperado = {codigo, formato: "EAN13"};
            const simbolo = await generar("ean13", codigo);
            for (const [etiqueta, opciones, toleraAusencia] of [...variantes, ["curvatura simulada", {curvatura: 9}]]) {
                const resultado = await decodificar(pagina, simbolo, opciones);
                if (!toleraAusencia || resultado) assert.deepEqual(resultado, esperado, `${codigo} · ${etiqueta}`);
                console.log(`Símbolo sintético · ${codigo} · ${etiqueta} · ${resultado?.codigo ?? "sin lectura"}`);
            }
            if (i === 0) {
                assert.equal(await decodificar(pagina, simbolo, {alterado: true}), null);
                const resultado = await decodificar(pagina, simbolo, {alterado: true, diagnostico: true});
                assert.equal(resultado?.codigo, "7801610001524");
                assert.equal(resultado.valido, false);
                assert.match(resultado.error, /ChecksumError/);
            }
            let entrada = simbolo;
            if (fotos[i]) {
                const bytes = await readFile(fotos[i]);
                const mime = bytes[0] === 0xff && bytes[1] === 0xd8 ? "image/jpeg" : "image/png";
                const foto = urlDatos(bytes, mime);
                const centro = [[0.58, 0.45], [0.62, 0.60], [0.46, 0.61]][i];
                const recorte = [[0.49, 0.31, 0.22, 0.28], [0.46, 0.55, 0.32, 0.11], [0.27, 0.55, 0.35, 0.13]][i];
                for (const [etiqueta, opciones] of [...variantes,
                    ["recorte", {recorte}], ["recorte al 50 % del tamaño", {recorte, escala: 0.5}],
                    ["recorte al 50 % de contraste", {recorte, contraste: 50}],
                    ["recorte a 15°", {recorte, angulo: 15}],
                ]) {
                    const resultado = await decodificar(pagina, foto, {...opciones, centro});
                    console.log(`Foto · ${nombre} · ${etiqueta} · ${resultado?.codigo ?? "sin lectura"}`);
                    const exacto = resultado?.codigo === codigo && resultado?.formato === esperado.formato;
                    if ((resultado || etiqueta === "original") && !exacto) {
                        erroresFotos.push(`${nombre} · ${etiqueta} · ${resultado?.codigo ?? "sin lectura"}`);
                    }
                    if (etiqueta === "original" && exacto) entrada = foto;
                }
                if (entrada === simbolo) continue;
                const tiempos = [];
                for (let pasada = 0; pasada < 10; pasada++) {
                    const {ms, ...resultado} = await decodificar(pagina, foto, {medir: true});
                    assert.deepEqual(resultado, esperado);
                    tiempos.push(ms);
                }
                tiempos.sort((a, b) => a - b);
                const mediana = (tiempos[4] + tiempos[5]) / 2;
                console.log(`Tiempo ZXing JPEG · ${nombre} · mediana ${mediana.toFixed(1)} ms · rango ${tiempos[0].toFixed(1)}–${tiempos.at(-1).toFixed(1)} ms`);
            }
            for (let repeticion = 0; repeticion < 3; repeticion++) {
                const resultado = await decodificar(pagina, entrada);
                assert.deepEqual(resultado, esperado);
                lecturas.push(resultado.codigo);
            }
        }
        for (const [bcid, formato, codigo] of [
            ["ean8", "EAN8", "96385074"], ["code128", "Code128", "STK-128"], ["code39", "Code39", "STK-39"],
        ]) {
            assert.deepEqual(await decodificar(pagina, await generar(bcid, codigo)), {codigo, formato}, bcid);
        }
        const upca = await generar("upca", "036000291452");
        assert.deepEqual(await decodificar(pagina, upca), {codigo: "0036000291452", formato: "EAN13"});
        assert.deepEqual(await decodificar(pagina, upca, {formatos: ["UPCA"]}),
            {codigo: "0036000291452", formato: "UPCA"});
        assert.deepEqual(await decodificar(pagina, await generar("upce", "04252614")),
            {codigo: "0042100005264", formato: "UPCE", impreso: "04252614"});
        assert.equal(await decodificar(pagina, await generar("qrcode", "https://example.org/")), null);
        console.log("OK · EAN-13, dígito alterado, cinco formatos adicionales y exclusión de QR");
        if (!fotos[0]) console.log("Fotos originales omitidas · las lecturas proceden de símbolos sintéticos.");
        return {lecturas, erroresFotos};
    } finally {
        await pagina.close();
    }
}

const temporal = await mkdtemp(join(tmpdir(), "stockex-stk10i-"));
const entorno = {...process.env, DEBUG: "True", ALLOWED_HOSTS: "127.0.0.1",
    DATABASE_URL: "sqlite:///" + join(temporal, "stk10i.sqlite3")};
const python = process.env.PYTHON || "python";
let django, navegador;

function gestionar(...args) {
    const gestion = spawnSync(python, ["manage.py", ...args], {cwd: raiz, env: entorno, encoding: "utf8"});
    assert.equal(gestion.status, 0, gestion.error?.message || gestion.stderr);
    return gestion.stdout;
}

async function capturar(pagina, nombre) {
    if (!capturas) return;
    await mkdir(capturas, {recursive: true});
    await pagina.screenshot({path: join(capturas, nombre + ".png"), animations: "disabled"});
}

async function iniciarSesion(pagina, origen, usuario) {
    await pagina.goto(origen + "/login/");
    await pagina.locator("#id_username").fill(usuario);
    await pagina.locator("#id_password").fill("Prueba-local-STK04B!");
    await Promise.all([
        pagina.waitForURL(origen + "/"),
        pagina.locator('form button[type="submit"]').click(),
    ]);
}

async function simularCamara(pagina, fuente, error = null, diferida = false) {
    await pagina.evaluate(({fuente, error, diferida}) => {
        window.pruebaCamara = {pista: null, solicitada: false};
        navigator.mediaDevices.getUserMedia = async restricciones => {
            window.pruebaCamara.solicitada = true;
            window.pruebaCamara.restricciones = restricciones;
            if (diferida) await new Promise(resolve => { window.pruebaCamara.resolver = resolve; });
            if (error) throw new DOMException("Error simulado", error);
            const imagen = new Image();
            imagen.src = fuente;
            await imagen.decode();
            const lienzo = document.createElement("canvas");
            lienzo.width = imagen.width;
            lienzo.height = imagen.height;
            const ctx = lienzo.getContext("2d");
            const flujo = lienzo.captureStream(20);
            const pista = flujo.getVideoTracks()[0];
            window.pruebaCamara.pista = pista;
            const bucle = setInterval(() => {
                if (pista.readyState === "ended") clearInterval(bucle);
                else ctx.drawImage(imagen, 0, 0);
            }, 50);
            return flujo;
        };
    }, {fuente, error, diferida});
}

async function probarProductos(origen) {
    const vendedor = await navegador.newPage({ignoreHTTPSErrors: true, locale: "es-CL"});
    const admin = await navegador.newPage({ignoreHTTPSErrors: true, locale: "es-CL"});
    const abrirLector = pagina => pagina.getByRole("button", {name: "Usar lector"}).click();
    const leer = async (pagina, codigo) => {
        const entrada = pagina.getByLabel("Código del producto");
        await entrada.fill(codigo);
        await entrada.press("Enter");
    };
    try {
        await iniciarSesion(vendedor, origen, "pos-vendedor-a");
        assert.equal((await vendedor.request.get(origen + "/agregar-producto/comprobar-codigo/?codigo=STK-NUEVO")).status(), 403);
        await vendedor.goto(origen + "/productos/");
        await expect(vendedor.getByLabel("Registro de códigos")).toHaveCount(0);
        await abrirLector(vendedor);
        await leer(vendedor, productos[0][0]);
        const filas = vendedor.locator("#productos-filas tr");
        await expect(filas).toHaveCount(1);
        await expect(filas.first()).toContainText(productos[0][1]);
        await expect(filas.first()).toContainText("$");
        await expect(filas.first().getByRole("link")).toHaveAttribute("href",
            new RegExp(`^/productos/\\d+/\\?q=${productos[0][0]}&fila=\\d+$`));

        await iniciarSesion(admin, origen, "pos-administrador");
        await admin.goto(origen + "/productos/");
        const filtro = admin.getByLabel("Registro de códigos");
        await expect(admin.locator("#productos-conteo-codigos")).toContainText("Con código: 9");
        await filtro.selectOption("con");
        await expect(admin.locator("#productos-filas tr")).toHaveCount(9);
        await expect(admin.locator("#productos-filas")).toContainText("Inactivo");
        await filtro.selectOption("sin");
        await expect(admin.locator("#productos-filas tr").first()).toContainText("Pendiente");
        await filtro.selectOption("");
        await capturar(admin, "07-registro-progresivo");
        await admin.goto(origen + "/agregar-producto/");
        const codigoGuardado = "000STK10I";
        await abrirLector(admin);
        await leer(admin, productos[0][0]);
        await expect(admin.locator("[data-lector-estado]")).toContainText("ya pertenece");
        await leer(admin, codigoGuardado);
        const campo = admin.locator("#id_codigo_barras");
        const sku = admin.locator("#id_sku");
        await expect(campo).toHaveValue(codigoGuardado);
        await expect(sku).toHaveValue("");
        assert.equal((await (await admin.request.get(origen + "/agregar-producto/comprobar-codigo/?codigo=" + codigoGuardado)).json()).disponible, true);
        await capturar(admin, "06-asignacion-administrativa");
        const idAgua = gestionar("shell", "-c", "from inventario.models import Producto; print(Producto.objects.get(sku='000019').pk)")
            .trim().split("\n").at(-1);
        await admin.goto(origen + `/editar-producto/${idAgua}/`);
        await abrirLector(admin);
        await leer(admin, codigoGuardado);
        await expect(admin.locator("[data-lector-estado]")).toContainText("Reemplazar el código de barras «000STK-ANTERIOR»");
        await expect(campo).toHaveValue("000STK-ANTERIOR");
        await admin.getByRole("button", {name: "Reemplazar código"}).click();
        await expect(campo).toHaveValue(codigoGuardado);
        await expect(sku).toHaveValue("000019");
        await expect(admin.locator("#id_nombre")).toHaveValue("Agua con gas");
        await expect(admin.locator("#id_precio")).toHaveValue("1");
        await admin.locator("form[data-validar-numeros] button[type=submit]").click();
        await admin.locator("#stockex-confirmacion-accion [data-aceptar]").click();
        await admin.waitForURL(origen + "/productos/");
        await expect(admin.getByText("Producto actualizado correctamente")).toBeVisible();
        assert.match(gestionar("shell", "-c",
            "from inventario.models import Producto; p = Producto.objects.get(sku='000019'); print(p.nombre, p.precio, p.stock, p.codigo_barras)"),
        /Agua con gas 1 0 000STK10I\s*$/);
        console.log("OK · consulta de vendedor, restricción de edición, unicidad y reemplazo confirmado por administrador");
    } finally {
        await vendedor.close();
        await admin.close();
    }
}

async function probarCarrito(lecturas) {
    gestionar("migrate", "--noinput", "--verbosity", "0");
    gestionar("shell", "-c", "from tests.browser.punto_venta_django import preparar_codigos_stk10i; "
        + `preparar_codigos_stk10i(${JSON.stringify(productos)})`);
    const socket = createServer();
    await new Promise(resolve => socket.listen(0, "127.0.0.1", resolve));
    const direccion = "127.0.0.1:" + socket.address().port;
    await new Promise(resolve => socket.close(resolve));
    django = spawn(python, ["manage.py", "runserver", "--noreload", direccion],
        {cwd: raiz, env: entorno, stdio: ["ignore", "ignore", "pipe"]});
    const origen = "http://" + direccion;
    let log = "", listo = false;
    django.stderr.on("data", datos => { log += datos; });
    for (let i = 0; i < 100 && !listo && django.exitCode === null; i++) {
        listo = await fetch(origen + "/login/").then(res => res.ok).catch(() => false);
        if (!listo) await esperar(100);
    }
    assert.ok(listo, "Django no inició.\n" + log);

    const pagina = await navegador.newPage({ignoreHTTPSErrors: true, locale: "es-CL", viewport: {width: 1366, height: 900}});
    try {
        let posts = 0, catalogos = 0, resoluciones = 0, permitirRegistro = false;
        pagina.on("request", peticion => {
            const ruta = new URL(peticion.url()).pathname;
            if (ruta === "/api/catalogo-productos/") catalogos++;
            if (ruta === "/api/catalogo-productos/codigo/") resoluciones++;
        });
        await pagina.route("**/pos/registrar-venta/", ruta => {
            if (ruta.request().method() === "POST") posts++;
            return permitirRegistro ? ruta.continue() : ruta.abort();
        });
        await iniciarSesion(pagina, origen, "pos-vendedor-a");
        await pagina.goto(origen + "/pos/");
        await expect(pagina.getByRole("button", {name: "Usar lector"})).toBeHidden();
        await pagina.locator('label[for="pos-modo-detallada"]').click();
        await pagina.getByText(/^Catálogo listo ·/).waitFor({timeout: 10_000});
        const consultaManual = pagina.locator("[data-consulta]");
        await consultaManual.fill("000020");
        await pagina.getByRole("option").filter({hasText: "Jugo de manzana"}).click();
        await pagina.getByRole("button", {name: "Quitar Jugo de manzana"}).click();
        await consultaManual.fill(productos[0][0]);
        await expect(pagina.getByRole("option").filter({hasText: productos[0][1]})).toBeVisible();
        await consultaManual.fill("");
        await capturar(pagina, "01-pos-escritorio");
        const lineas = pagina.locator("#pos-lineas > li");
        const lector = pagina.locator("[data-lector-dialogo]");
        const entrada = lector.getByLabel("Código del producto");
        const abrirLector = () => pagina.getByRole("button", {name: "Usar lector"}).click();
        const abrirCamara = () => pagina.getByRole("button", {name: "Escanear con cámara"}).click();
        const estado = lector.locator("[data-lector-estado]");
        const cantidad = nombre => pagina.getByRole("textbox", {name: `Cantidad de Prueba STK-10I · ${nombre}`});
        const leer = async codigo => {
            await entrada.pressSequentially(codigo);
            await entrada.press("Enter");
        };
        await abrirLector();
        await expect(entrada).toBeFocused();
        await capturar(pagina, "02-lector-preparado");
        await entrada.press("Enter");
        assert.equal(posts, 0);
        const solicitudesIniciales = catalogos;
        for (const [i, [, nombre]] of productos.entries()) {
            for (const cantidadEsperada of ["1", "2"]) {
                await leer(lecturas[3 * i + Number(cantidadEsperada) - 1]);
                await expect(cantidad(nombre)).toHaveValue(cantidadEsperada);
                await expect(entrada).toBeFocused();
            }
        }
        assert.equal(catalogos, solicitudesIniciales, "Resolver un código no descarga el catálogo");
        assert.equal(resoluciones, 6, "Se realiza una solicitud por lectura HID completa");
        for (const [codigo, mensaje] of [
            [productos[0][0].slice(0, -1), "Producto no encontrado"],
            ["7801610001530", "Producto no encontrado"],
            ["7801610001547", "Producto no encontrado"],
            ["7801610001524", "Código inválido"],
            ["036000291452", "Código ambiguo"],
            ["STK-SIN-PRECIO", "precio válido"],
        ]) {
            await leer(codigo);
            await expect(estado).toContainText(mensaje);
            if (codigo === "7801610001547") await capturar(pagina, "03-codigo-inexistente");
        }
        const actualizarCoca = valor => gestionar("shell", "-c",
            "from inventario.models import Producto; Producto.objects.filter(sku='INT-STK10I-0').update(codigo_barras="
            + (valor ? JSON.stringify(valor) : "None") + ")");
        await pagina.route(url => url.pathname === "/api/catalogo-productos/codigo/", ruta => ruta.abort(), {times: 1});
        await leer(productos[0][0]);
        await expect(estado).toContainText("No se pudo verificar el código");
        actualizarCoca(null);
        await leer(productos[0][0]);
        await expect(estado).toContainText("Producto no encontrado");
        await expect(cantidad(productos[0][1])).toHaveValue("2");
        actualizarCoca(productos[0][0]);
        await lector.getByRole("button", {name: "Cancelar"}).click();
        const fotoDe = async i => fotos[i] ? urlDatos(await readFile(fotos[i]), "image/jpeg") : generar("ean13", productos[i][0]);
        const primeraFoto = await fotoDe(0);
        for (const [error, mensaje] of [
            ["NotAllowedError", "Permiso de cámara denegado"], ["NotFoundError", "No encontramos una cámara"],
        ]) {
            await simularCamara(pagina, primeraFoto, error);
            await abrirCamara();
            await expect(estado).toContainText(mensaje);
            await lector.getByRole("button", {name: "Cancelar"}).click();
        }
        for (const motivo of ["cancelar", "pestaña", "sesión"]) {
            await simularCamara(pagina, primeraFoto, null, true);
            await abrirCamara();
            await expect.poll(() => pagina.evaluate(() => Boolean(window.pruebaCamara.resolver))).toBe(true);
            if (motivo === "cancelar") await lector.getByRole("button", {name: "Cancelar"}).click();
            else if (motivo === "pestaña") await pagina.evaluate(() => {
                Object.defineProperty(document, "hidden", {value: true, configurable: true});
                document.dispatchEvent(new Event("visibilitychange"));
            });
            else await pagina.evaluate(() => { document.body.dataset.stockexSesionPendiente = "invalida"; });
            await expect(lector).toBeHidden();
            await pagina.evaluate(motivo => {
                if (motivo === "pestaña") {
                    delete document.hidden;
                    document.dispatchEvent(new Event("visibilitychange"));
                } else if (motivo === "sesión") delete document.body.dataset.stockexSesionPendiente;
                window.pruebaCamara.resolver();
            }, motivo);
            await expect.poll(() => pagina.evaluate(() => window.pruebaCamara.pista?.readyState)).toBe("ended");
            await expect.poll(() => pagina.evaluate(() => document.body.hasAttribute("data-stockex-sesion-pendiente"))).toBe(false);
        }
        for (const [i, [, nombre]] of productos.entries()) {
            await simularCamara(pagina, await fotoDe(i));
            await abrirCamara();
            await expect(cantidad(nombre)).toHaveValue("3");
            await expect(lector).toBeHidden();
            await expect.poll(() => pagina.evaluate(() => window.pruebaCamara.pista?.readyState)).toBe("ended");
            assert.equal(await pagina.evaluate(() => window.pruebaCamara.restricciones.audio), false);
        }
        await expect(lineas).toHaveCount(productos.length);
        await capturar(pagina, "04-producto-encontrado");
        await pagina.locator("#pos-registrar").click();
        const confirmar = pagina.locator("#pos-confirmar");
        await confirmar.focus();
        await pagina.keyboard.type(productos[0][0]);
        await pagina.keyboard.press("Enter");
        await expect(pagina.locator("#pos-confirmacion")).toBeVisible();
        await pagina.locator("#pos-confirmacion-cancelar").click();
        for (const [, nombre] of productos) await expect(cantidad(nombre)).toHaveValue("3");
        assert.equal(posts, 0);
        assert.match(gestionar("shell", "-c", "from inventario.models import Venta; print(Venta.objects.count())"), /\b0\s*$/);
        console.log("OK · HID, cámara simulada con ZXing de la app, tres líneas de tres unidades y cero ventas");
        if (capturas) {
            await pagina.setViewportSize({width: 390, height: 844});
            await pagina.evaluate(() => {
                document.getElementById("dark-mode-toggle").click();
                document.documentElement.style.fontSize = "125%";
            });
            const muestra = urlDatos(Buffer.from(
                '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="540">' +
                '<rect width="720" height="540" fill="#273341"/><rect x="240" y="198" width="240" height="144" rx="6" fill="#dfdecd"/>' +
                '<text x="360" y="279" fill="#252525" text-anchor="middle" font-family="sans-serif" font-size="21">Cámara simulada</text></svg>'),
            "image/svg+xml");
            await simularCamara(pagina, muestra);
            await abrirCamara();
            await expect(estado).toContainText("Listo para escanear");
            assert.ok(await lector.evaluate(nodo => nodo.getBoundingClientRect().width < window.innerWidth));
            await capturar(pagina, "05-camara-movil-tema-oscuro");
            await pagina.setViewportSize({width: 844, height: 390});
            await expect(lector.getByRole("button", {name: "Cancelar"})).toBeVisible();
            await lector.getByRole("button", {name: "Cancelar"}).click();
            await pagina.setViewportSize({width: 1366, height: 900});
            await pagina.evaluate(() => {
                document.getElementById("dark-mode-toggle").click();
                document.documentElement.style.fontSize = "";
            });
        }
        actualizarCoca(null);
        await pagina.locator("#pos-registrar").click();
        await confirmar.click();
        await expect(pagina.locator("#pos-error")).toContainText("Cambió la asociación de un código");
        await expect(lineas).toHaveCount(3);
        assert.equal(posts, 0, "El POS detiene el primer envío si cambió una asociación");
        if (capturas) await pagina.evaluate(() => window.scrollTo(0, 0));
        await capturar(pagina, "08-revision-asociacion");
        actualizarCoca(productos[0][0]);
        await pagina.getByRole("button", {name: `Quitar Prueba STK-10I · ${productos[0][1]}`}).click();
        await abrirLector();
        await leer(productos[0][0]);
        await expect(cantidad(productos[0][1])).toHaveValue("1");
        await lector.getByRole("button", {name: "Cancelar"}).click();
        permitirRegistro = true;
        await pagina.locator("#pos-registrar").click();
        await confirmar.click();
        await expect(pagina.getByText("Venta registrada.", {exact: true})).toBeVisible();
        assert.equal(posts, 1);
        console.log("OK · asociación vigente por lectura, revisión antes del POST y confirmación posterior");
    } finally {
        await pagina.close();
    }
    await probarProductos(origen);
}

try {
    navegador = await navegadores[motorNavegador].launch({
        executablePath: motorNavegador === "chromium" ? process.env.CHROMIUM_PATH : undefined,
    });
    console.log(`${motorNavegador} ${navegador.version()}`);
    const {lecturas, erroresFotos} = await probarImagenes(navegador);
    assert.deepEqual(erroresFotos, [], "Fallaron lecturas de fotos originales o hubo coincidencias incorrectas.");
    await probarCarrito(lecturas);
} finally {
    await navegador?.close();
    if (django && django.exitCode === null) {
        const terminado = new Promise(resolve => django.once("close", resolve));
        django.kill();
        await terminado;
    }
    await rm(temporal, {recursive: true, force: true});
}
