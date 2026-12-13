import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createServer} from "node:http";
import {createRequire} from "node:module";

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const plantilla = (await readFile(new URL("../../templates/inventario/buscador_productos.html", import.meta.url), "utf8"))
    .replace("{% url 'catalogo_productos' %}", "/catalogo")
    .replace("{% url 'detalle_producto' 0 %}", "/producto/0/")
    .replace("{% if busqueda_tolerante %}", "").replace("{% endif %}", "");
const modulo = await readFile(new URL("../../static/js/buscador-productos.js", import.meta.url));
const codigos = await readFile(new URL("../../static/js/codigos-productos.js", import.meta.url));
let productos, version, peticiones, error;

const servidor = createServer((req, res) => {
    if (req.url === "/catalogo") {
        peticiones++;
        if (error) return res.writeHead(503).end();
        const headers = {"Content-Type": "application/json", "Cache-Control": "private, no-store", ETag: version};
        if (req.headers["if-none-match"] === version) return res.writeHead(304, headers).end();
        return res.writeHead(200, headers).end(JSON.stringify({productos}));
    }
    if (req.url === "/buscador.js") return res.writeHead(200, {"Content-Type": "text/javascript"}).end(modulo);
    if (req.url === "/codigos-productos.js") return res.writeHead(200, {"Content-Type": "text/javascript"}).end(codigos);
    if (req.url !== "/") return res.writeHead(404).end();
    res.writeHead(200, {"Content-Type": "text/html; charset=utf-8"})
        .end(`<!doctype html><html lang="es"><meta charset="utf-8">${plantilla}
        <button id="siguiente">Siguiente</button><script type="module" src="/buscador.js"></script></html>`);
});
await new Promise(resolve => servidor.listen(0, "127.0.0.1", resolve));
let browser;
try {
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    console.log(`Chromium ${browser.version()}`);
    for (const cantidad of [531, 5000]) {
        productos = [
            {id: 1, sku: "000019", nombre: "Bebida Limón", categoria: "Frías", precio: 1900},
            {id: 2, sku: "L2", nombre: "Limón", categoria: "Ingredientes", precio: 1},
            {id: 3, sku: "L3", nombre: "Limón dulce", categoria: "Frías", precio: 2100},
            {id: 4, sku: "L4", nombre: "<b>Texto literal</b>", categoria: null, precio: 30},
            {id: 5, sku: "L5", nombre: "000019", categoria: null, precio: 1},
        ];
        for (const nombre of ["Coca-Cola clásica", "Coca-Cola limón", "Cristal", "Cerveza artesanal", "Sprite", "Fanta", "Pisco", "Whisky", "Galletas de limón"]) {
            const id = productos.length + 1;
            productos.push({id, sku: `INT-${id}`, nombre, categoria: "Prueba", precio: 1200});
        }
        for (let i = productos.length + 1; i <= cantidad; i++) {
            const variedad = i.toString(36).replace(/\d/g, digito => "abcdefghij"[digito]);
            productos.push({id: i, sku: `${i}`.padStart(7, "0"), nombre: `Bebida sintética variedad${variedad} ${i}`, categoria: "Frías", precio: 1500});
        }
        peticiones = 0;
        version = '"a"';
        error = false;
        const page = await browser.newPage();
        await page.goto(`http://127.0.0.1:${servidor.address().port}/`);
        await page.getByText(`Catálogo listo · ${cantidad} productos`).waitFor();
        const entrada = page.getByRole("combobox");
        const opciones = page.getByRole("option");
        await entrada.fill("LIMON");
        assert.deepEqual(await opciones.locator("strong").allTextContents(),
            ["Limón", "Limón dulce", "Bebida Limón", "Coca-Cola limón", "Galletas de limón"]);
        await entrada.press("ArrowDown");
        await entrada.press("ArrowUp");
        assert.equal(await entrada.getAttribute("aria-activedescendant"), await opciones.last().getAttribute("id"));
        await entrada.press("Escape");
        assert.equal(await entrada.getAttribute("aria-expanded"), "false");
        await entrada.press("Tab");
        assert.equal(await page.locator(":focus").getAttribute("id"), "siguiente");
        await entrada.fill("");
        await entrada.pressSequentially("000019");
        await entrada.press("Enter");
        assert.equal(await page.getByRole("link", {name: "Ver Bebida Limón"}).getAttribute("href"), "/producto/1/");
        await entrada.press("Tab");
        assert.equal(await page.locator(":focus").textContent(), "Ver Bebida Limón");
        await entrada.fill("00001");
        assert.ok((await opciones.allTextContents()).some(texto => texto.includes("000019 · Frías")));
        await entrada.fill("bebida frias limon");
        assert.equal(await opciones.locator("strong").textContent(), "Bebida Limón");
        await entrada.fill("texto literal");
        assert.equal(await opciones.locator("strong").textContent(), "<b>Texto literal</b>");
        assert.equal(await opciones.locator("b").count(), 0);
        await entrada.fill("inexistente");
        await page.getByText("No encontramos productos con “inexistente”", {exact: true}).waitFor();
        await entrada.fill("coda");
        const sugerencia = page.getByRole("button", {name: "¿Quizás quisiste decir coca?"});
        await sugerencia.waitFor();
        assert.deepEqual(await opciones.locator("strong").allTextContents(), ["Coca-Cola clásica", "Coca-Cola limón"]);
        await entrada.press("Enter");
        assert.equal(await entrada.inputValue(), "coda");
        assert.equal(await page.locator("[data-seleccion]:visible").count(), 0);
        await entrada.press("Tab");
        assert.equal(await page.locator(":focus").textContent(), "¿Quizás quisiste decir coca?");
        await page.keyboard.press("Enter");
        assert.equal(await entrada.inputValue(), "coca");
        await entrada.press("Enter");
        assert.equal(await page.locator("[data-seleccion]:visible").count(), 0);
        await entrada.press("ArrowDown");
        await entrada.press("Enter");
        assert.equal(await page.getByRole("link", {name: "Ver Coca-Cola clásica"}).count(), 1);
        await entrada.fill("frías");
        assert.equal(await opciones.count(), 12);
        assert.equal(peticiones, 1);

        const medidas = await page.evaluate(async registros => {
            const {indexarProductos, buscarProductos, buscarConSugerencia} = await import("/buscador.js");
            const indice = indexarProductos(registros);
            const input = document.querySelector("[data-consulta]");
            const consultas = ["bebida", "sintetica frias", "000019", "limon", "ausente"];
            const errores = ["coda", "cocacla", "cristl", "cervesa", "sprte", "fnta", "pisoc", "wisky", "coka cla",
                "GALLTEAS DE LIMÓN", "sintetcia", "varieddaaaq", "zzzzzzzz"];
            const analisis = [...errores, "cóca  cola", "coca/cola", "colalimon", "coca-col", "lim", "li", "00009999", "INT-XYZ"]
                .map(consulta => {
                    const {resultados, sugerencia} = buscarConSugerencia(indice, consulta);
                    return [consulta, sugerencia, resultados.map(({nombre}) => nombre)];
                });
            const busqueda = [], aproximada = [], visual = [];
            for (const termino of consultas) buscarProductos(indice, termino);
            for (const termino of errores) buscarConSugerencia(indice, termino);
            for (let i = 0; i < 100; i++) {
                let inicio = performance.now();
                buscarProductos(indice, consultas[i % consultas.length]);
                busqueda.push(performance.now() - inicio);
                inicio = performance.now();
                buscarConSugerencia(indice, errores[i % errores.length]);
                aproximada.push(performance.now() - inicio);
            }
            input.focus();
            for (let i = 0; i < 25; i++) {
                await new Promise(resolve => requestAnimationFrame(() => {
                    const inicio = performance.now();
                    const terminos = i % 2 ? errores : consultas;
                    input.value = terminos[i % terminos.length];
                    input.dispatchEvent(new Event("input", {bubbles: true}));
                    requestAnimationFrame(() => {
                        visual.push(performance.now() - inicio);
                        resolve();
                    });
                }));
            }
            const percentil = (lista, p) => lista.toSorted((a, b) => a - b)[Math.ceil(lista.length * p) - 1];
            return {analisis, busqueda: [percentil(busqueda, 0.50), percentil(busqueda, 0.95)],
                aproximada: [percentil(aproximada, 0.50), percentil(aproximada, 0.95)], visual: percentil(visual, 0.95)};
        }, productos);
        const resultados = new Map(medidas.analisis.map(([consulta, sugerencia, nombres]) => [consulta, {sugerencia, nombres}]));
        for (const [consulta, esperado] of Object.entries({
            coda: "coca", cocacla: "coca-cola", cristl: "cristal", cervesa: "cerveza", sprte: "sprite",
            fnta: "fanta", pisoc: "pisco", wisky: "whisky", "coka cla": "coca-cola", "GALLTEAS DE LIMÓN": "galletas de limón",
        })) assert.equal(resultados.get(consulta).sugerencia, esperado, consulta);
        for (const consulta of ["cóca  cola", "coca/cola", "colalimon", "coca-col", "lim"]) {
            assert.equal(resultados.get(consulta).sugerencia, "", consulta);
            assert.ok(resultados.get(consulta).nombres.length, consulta);
        }
        for (const consulta of ["zzzzzzzz", "00009999", "INT-XYZ"]) {
            assert.deepEqual(resultados.get(consulta), {sugerencia: "", nombres: []}, consulta);
        }
        assert.equal(resultados.get("li").sugerencia, "");
        assert.equal(resultados.get("sintetcia").nombres.length, 6);
        assert.equal(peticiones, 1);
        const tiempos = valores => valores.map(medida => medida.toFixed(2)).join(" / ");
        console.log(`${cantidad} productos · p50/p95 convencional ${tiempos(medidas.busqueda)} ms, `
            + `aproximada ${tiempos(medidas.aproximada)} ms · visual mixta p95 ${medidas.visual.toFixed(2)} ms · 0 HTTP por búsquedas`);

        async function volver(validacion) {
            await page.evaluate(() => {
                const anterior = Date.now;
                Date.now = () => anterior() + 61_000;
                window.dispatchEvent(new Event("focus"));
            });
            await validacion();
        }
        const condicional = page.waitForResponse(r => r.url().endsWith("/catalogo") && r.status() === 304);
        await volver(() => condicional);
        productos[0].precio = 4200;
        version = '"b"';
        await entrada.fill("000019");
        await volver(() => page.getByText("000019 · Frías · $4.200").waitFor());
        error = true;
        await volver(() => page.getByRole("button", {name: "Reintentar"}).waitFor());
        assert.equal(await opciones.count(), 0);
        error = false;
        await page.getByRole("button", {name: "Reintentar"}).click();
        await page.getByRole("option").filter({hasText: "$4.200"}).waitFor();
        await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
        assert.equal(await entrada.inputValue(), "");
        assert.equal(await opciones.count(), 0);
        assert.deepEqual(await page.evaluate(() => [localStorage.length, sessionStorage.length]), [0, 0]);
        await page.close();
    }
} finally {
    await browser?.close();
    await new Promise(resolve => servidor.close(resolve));
}
