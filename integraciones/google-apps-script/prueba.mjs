import assert from "node:assert/strict";
import {createHmac, randomUUID} from "node:crypto";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {runInNewContext} from "node:vm";

const codigo = readFileSync(new URL("./Codigo.gs", import.meta.url), "utf8");
const origen = "https://stockex.example.invalid";
const secreto = createHmac("sha256", "prueba aislada").update("STK08").digest("hex");
const trabajo = {
  id: randomUUID(),
  reserva: randomUUID(),
  destinatario: "caja@example.invalid",
  asunto: "[STOCKEX] Cierre de caja #17 - 28/11/2026",
};
trabajo.texto = `Texto de prueba · Referencia ${trabajo.id}`;
trabajo.html = `<p>Correo sintético · Referencia ${trabajo.id}</p>`;
const diario = "STOCKEX_OPERACION";
const respuesta = (status, datos) => ({
  getResponseCode: () => status,
  getContentText: () => JSON.stringify(datos || {}),
  getHeaders: () => ({"Content-Type": "application/json"}),
});

function simulador({cuota = 100, obtenerCuota, enviar, peticion, bloquear = false} = {}) {
  const propiedades = new Map([["STOCKEX_ORIGEN", origen], ["STOCKEX_SECRETO", secreto]]);
  const llamadas = [], correos = [], logs = [], esperas = [], nonces = new Set();
  let entregado = false;
  const servicios = {
    PropertiesService: {getScriptProperties: () => ({
      getProperty: clave => propiedades.get(clave) ?? null,
      setProperty: (clave, valor) => propiedades.set(clave, valor),
      deleteProperty: clave => propiedades.delete(clave),
    })},
    LockService: {getScriptLock: () => ({
      tryLock: () => !bloquear,
      releaseLock() {},
    })},
    Utilities: {
      getUuid: randomUUID,
      sleep: ms => esperas.push(ms),
      Charset: {UTF_8: "UTF-8"},
      computeHmacSha256Signature: (cuerpo, clave) =>
        [...createHmac("sha256", clave).update(cuerpo).digest()].map(x => x > 127 ? x - 256 : x),
    },
    MailApp: {
      getRemainingDailyQuota: obtenerCuota || (() => cuota),
      sendEmail: correo => {
        correos.push(correo);
        enviar?.(correo);
      },
    },
    UrlFetchApp: {fetch: (url, opciones) => {
      const ruta = new URL(url).pathname;
      const headers = opciones.headers;
      const nonce = headers["X-Stockex-Nonce"];
      const mensaje = ["POST", ruta, headers["X-Stockex-Timestamp"], nonce, opciones.payload].join("\n");
      assert.equal(url, origen + ruta);
      assert.equal(opciones.followRedirects, false);
      assert.equal(opciones.validateHttpsCertificates, true);
      assert.equal(opciones.timeoutSeconds, 85);
      assert.equal(headers["X-Stockex-Signature"], createHmac("sha256", secreto).update(mensaje).digest("hex"));
      assert(!nonces.has(nonce));
      nonces.add(nonce);
      const operacion = ruta.split("/").at(-2);
      const datos = JSON.parse(opciones.payload);
      llamadas.push({operacion, datos});
      const particular = peticion?.(operacion, datos);
      if (particular) return particular;
      if (operacion !== "reservar") return respuesta(204);
      if (entregado) return respuesta(204);
      entregado = true;
      return respuesta(200, trabajo);
    }},
    console: {warn: mensaje => logs.push(mensaje)},
  };
  runInNewContext(codigo, servicios);
  return {propiedades, llamadas, correos, logs, esperas, procesar: servicios.procesarCierres};
}

test("una reserva autorizada envía las dos versiones una sola vez", () => {
  const sim = simulador();
  sim.procesar();
  assert.deepEqual(sim.llamadas.map(l => l.operacion), ["reservar", "iniciar", "confirmar", "reservar"]);
  assert.equal(sim.llamadas[2].datos.resultado, "enviado");
  assert.equal(sim.correos.length, 1);
  assert.deepEqual(
    [sim.correos[0].to, sim.correos[0].body, sim.correos[0].htmlBody],
    [trabajo.destinatario, trabajo.texto, trabajo.html],
  );
  assert(!sim.propiedades.has(diario));
});

test("si se pierde la confirmación, el siguiente disparo confirma el diario antes de reservar", () => {
  let timeout = true;
  const sim = simulador({peticion: operacion => {
    if (operacion === "confirmar" && timeout) {
      timeout = false;
      throw new Error("timeout con cuerpo privado");
    }
  }});
  sim.procesar();
  assert.equal(JSON.parse(sim.propiedades.get(diario)).fase, "enviado");
  assert(!sim.propiedades.get(diario).includes(trabajo.destinatario));
  sim.procesar();
  assert.deepEqual(sim.llamadas.map(l => l.operacion), ["reservar", "iniciar", "confirmar", "confirmar", "reservar"]);
  assert.equal(sim.correos.length, 1);
  assert(!sim.propiedades.has(diario));
  assert(!sim.logs.join().includes("privado"));
});

test("un timeout de autorización conserva prueba de que MailApp no fue llamado", () => {
  const sim = simulador({peticion: operacion => {
    if (operacion === "iniciar") throw new Error("timeout");
  }});
  sim.procesar();
  assert.equal(JSON.parse(sim.propiedades.get(diario)).fase, "reservado");
  sim.procesar();
  assert.equal(sim.llamadas[2].datos.resultado, "sin_envio");
  assert.equal(sim.correos.length, 0);
  assert(!sim.propiedades.has(diario));
});

test("una interrupción al invocar MailApp queda incierta y el script no repite el correo", () => {
  const sim = simulador();
  sim.propiedades.set(diario, JSON.stringify({id: trabajo.id, reserva: trabajo.reserva, fase: "invocando"}));
  // La API simulada devuelve cola vacía, igual que Django para un envío incierto.
  const reiniciado = simulador({peticion: op => op === "reservar" ? respuesta(204) : null});
  reiniciado.propiedades.set(diario, sim.propiedades.get(diario));
  reiniciado.procesar();
  assert.equal(reiniciado.llamadas[0].datos.resultado, "proveedor");
  assert.equal(reiniciado.correos.length, 0);
  assert(!reiniciado.propiedades.has(diario));
});

test("una excepción tras invocar MailApp se informa sin copiar el error del proveedor", () => {
  const sim = simulador({enviar: () => { throw new Error("destino y secreto privados"); }});
  sim.procesar();
  assert.equal(sim.llamadas.at(-1).datos.resultado, "proveedor");
  assert.equal(sim.correos.length, 1);
  assert(!sim.logs.join().includes("privados"));
});

test("cuota agotada y error de prevalidación no autorizan ni invocan MailApp", () => {
  for (const [opciones, resultado] of [
    [{cuota: 0}, "cuota"],
    [{obtenerCuota: () => { throw new Error("prevalidación"); }}, "previo"],
  ]) {
    const sim = simulador(opciones);
    sim.procesar();
    assert.deepEqual(sim.llamadas.map(l => l.operacion), ["reservar", "confirmar"]);
    assert.equal(sim.llamadas[1].datos.resultado, resultado);
    assert.equal(sim.correos.length, 0);
  }
});

test("ejecución concurrente, respuesta inválida y arranque suspendido no envían correo", () => {
  const bloqueado = simulador({bloquear: true});
  bloqueado.procesar();
  assert.equal(bloqueado.llamadas.length, 0);
  for (const invalida of [
    respuesta(200, {...trabajo, destinatario: "caja@example.invalid\r\nCc: intruso@example.invalid"}),
    respuesta(503),
    respuesta(302),
  ]) {
    const sim = simulador({peticion: () => invalida});
    sim.procesar();
    assert.equal(sim.llamadas.length, invalida.getResponseCode() === 503 ? 2 : 1);
    assert.equal(sim.correos.length, 0);
  }
});


test("un arranque en frío admite una sola espera con una nueva firma", () => {
  let frio = true;
  const sim = simulador({peticion: operacion => {
    if (operacion !== "reservar" || !frio) return null;
    frio = false;
    return {...respuesta(200), getHeaders: () => ({"Content-Type": "text/html"})};
  }});
  sim.procesar();
  assert.equal(sim.esperas.length, 1);
  assert(sim.esperas[0] <= 65000 && sim.esperas[0] > 0);
  assert.deepEqual(sim.llamadas.map(l => l.operacion), ["reservar", "reservar", "iniciar", "confirmar", "reservar"]);
  assert.equal(sim.correos.length, 1);
});
