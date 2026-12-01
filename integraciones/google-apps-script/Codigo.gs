const RUTA_CORREO = "/integraciones/correos-cierre/v1/";
const TIMEOUT_HTTP = 85;
const ESPERA_ARRANQUE_MS = 65000;
const DIARIO = "STOCKEX_OPERACION";
const MAX_PDF = 512 * 1024;
const MAX_PDF_BASE64 = Math.ceil(MAX_PDF / 3) * 4;
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const FASES = new Set(["reservado", "invocando", "enviado", "cuota", "previo", "proveedor", "sin_envio"]);

function configuracionCorreo_(props) {
  const origen = props.getProperty("STOCKEX_ORIGEN");
  const secreto = props.getProperty("STOCKEX_SECRETO");
  const lote = props.getProperty("STOCKEX_LOTE") || "3";
  const documentos = props.getProperty("STOCKEX_DOCUMENTOS") || "false";
  if (!/^https:\/\/[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$/i.test(origen || "") ||
      !/^[0-9a-f]{64}$/.test(secreto || "") || !/^[1-5]$/.test(lote) || !["true", "false"].includes(documentos)) {
    throw new Error("configuracion");
  }
  return {origen, secreto, lote: Number(lote), documentos: documentos === "true", props};
}

function solicitarCorreo_(config, operacion, datos) {
  const ruta = RUTA_CORREO + operacion + "/";
  const cuerpo = JSON.stringify(datos);
  const fecha = String(Math.floor(Date.now() / 1000));
  const nonce = Utilities.getUuid().toLowerCase();
  const prefijo = ["POST", ruta, fecha, nonce, ""].join("\n");
  const firma = Utilities.computeHmacSha256Signature(
    prefijo + cuerpo, config.secreto, Utilities.Charset.UTF_8
  ).map(octeto => (octeto & 255).toString(16).padStart(2, "0")).join("");
  return UrlFetchApp.fetch(config.origen + ruta, {
    method: "post",
    contentType: "application/json",
    headers: {"X-Stockex-Timestamp": fecha, "X-Stockex-Nonce": nonce, "X-Stockex-Signature": firma},
    payload: cuerpo,
    followRedirects: false,
    validateHttpsCertificates: true,
    muteHttpExceptions: true,
    timeoutSeconds: TIMEOUT_HTTP,
  });
}

function esJsonCorreo_(respuesta) {
  return Object.entries(respuesta.getHeaders()).some(([nombre, valor]) =>
    nombre.toLowerCase() === "content-type" && /^application\/json(?:\s*;|$)/i.test(String(valor))
  );
}

// El arranque en frío permite un único reintento de reserva o confirmación por ejecución.
function consultarCorreo_(config, operacion, datos) {
  const comienzo = Date.now();
  let respuesta;
  try {
    respuesta = solicitarCorreo_(config, operacion, datos);
  } catch (error) {
    if (!config.puedeCalentar) throw error;
  }
  const status = respuesta?.getResponseCode();
  if (respuesta && ![502, 503, 504].includes(status) &&
      !(status === 200 && !esJsonCorreo_(respuesta))) return respuesta;

  const espera = Math.max(0, ESPERA_ARRANQUE_MS - (Date.now() - comienzo));
  if (!config.puedeCalentar || Date.now() + espera + TIMEOUT_HTTP * 1000 >= config.limite) {
    if (respuesta) return respuesta;
    throw new Error("conexion");
  }
  config.puedeCalentar = false;
  if (espera) Utilities.sleep(espera);
  return solicitarCorreo_(config, operacion, datos);
}

function leerRespuestaCorreo_(respuesta, maximo) {
  const texto = respuesta.getContentText("UTF-8");
  if (!esJsonCorreo_(respuesta) || texto.length > maximo) throw new Error("respuesta");
  return JSON.parse(texto);
}

function trabajoCorreo_(respuesta, documentos) {
  if (respuesta.getResponseCode() === 204) return null;
  if (respuesta.getResponseCode() !== 200) throw new Error("reserva");
  const trabajo = leerRespuestaCorreo_(respuesta, documentos ? MAX_PDF_BASE64 + 64000 : 64000);
  const adjunto = trabajo?.archivo;
  const campos = "asunto,destinatario,html,id,reserva,texto";
  if (!trabajo ||
      Object.keys(trabajo).sort().join(",") !== (adjunto && documentos ? "archivo," + campos : campos) ||
      typeof trabajo.id !== "string" || !UUID_V4.test(trabajo.id) ||
      typeof trabajo.reserva !== "string" || !UUID_V4.test(trabajo.reserva) ||
      typeof trabajo.destinatario !== "string" || trabajo.destinatario.length > 254 ||
      !/^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+\.[a-z0-9-]+$/.test(trabajo.destinatario) ||
      typeof trabajo.asunto !== "string" ||
      !(adjunto
        ? /^\[STOCKEX\] (Cotización|Comprobante de venta) #[^\r\n]{1,50}$/.test(trabajo.asunto)
        : /^\[STOCKEX\] Cierre de caja #[1-9][0-9]* - [0-9]{2}\/[0-9]{2}\/[0-9]{4}$/.test(trabajo.asunto)) ||
      typeof trabajo.texto !== "string" || !trabajo.texto.includes(trabajo.id) ||
      typeof trabajo.html !== "string" || !trabajo.html.includes(trabajo.id)) {
    throw new Error("trabajo");
  }
  if (adjunto && (
      Object.keys(adjunto).sort().join(",") !== "nombre,pdf" ||
      typeof adjunto.nombre !== "string" || !/^(cotizacion|comprobante-venta)-[1-9][0-9]{0,18}\.pdf$/.test(adjunto.nombre) ||
      typeof adjunto.pdf !== "string" || adjunto.pdf.length > MAX_PDF_BASE64)) {
    throw new Error("adjunto");
  }
  return trabajo;
}

function guardarCorreo_(config, {id, reserva}, fase) {
  const registro = {id, reserva, fase};
  config.props.setProperty(DIARIO, JSON.stringify(registro));
  return registro;
}

function confirmarCorreo_(config, {id, reserva, fase}, recuperarDiario = false) {
  const resultado = {reservado: "sin_envio", invocando: "proveedor"}[fase] || fase;
  const solicitar = recuperarDiario ? consultarCorreo_ : solicitarCorreo_;
  const respuesta = solicitar(config, "confirmar", {id, reserva, resultado});
  const status = respuesta.getResponseCode();
  if (status === 204 ||
      (status === 409 && leerRespuestaCorreo_(respuesta, 256).error === "reserva_no_vigente")) {
    config.props.deleteProperty(DIARIO);
    if (status === 409) console.warn("STOCKEX: reserva ya resuelta o vencida.");
    return;
  }
  throw new Error("confirmacion");
}

function conciliarDiarioCorreo_(config) {
  const pendiente = config.props.getProperty(DIARIO);
  if (pendiente === null) return;
  const registro = JSON.parse(pendiente);
  if (!registro || Object.keys(registro).sort().join(",") !== "fase,id,reserva" ||
      typeof registro.id !== "string" || !UUID_V4.test(registro.id) ||
      typeof registro.reserva !== "string" || !UUID_V4.test(registro.reserva) ||
      !FASES.has(registro.fase)) throw new Error("diario");
  confirmarCorreo_(config, registro, true);
}

function intentarCorreo_(config, trabajo, limite) {
  const reservado = guardarCorreo_(config, trabajo, "reservado");
  let cuota, archivo;
  try {
    cuota = MailApp.getRemainingDailyQuota();
    if (cuota > 0 && trabajo.archivo) {
      const contenido = Utilities.base64Decode(trabajo.archivo.pdf);
      if (contenido.length > MAX_PDF || contenido.slice(0, 5).join(",") !== "37,80,68,70,45") {
        throw new Error("pdf");
      }
      archivo = Utilities.newBlob(contenido, "application/pdf", trabajo.archivo.nombre);
    }
  } catch (_) {
    confirmarCorreo_(config, guardarCorreo_(config, trabajo, "previo"));
    return false;
  }
  if (cuota < 1) {
    confirmarCorreo_(config, guardarCorreo_(config, trabajo, "cuota"));
    return false;
  }

  const respuesta = solicitarCorreo_(config, "iniciar", {id: trabajo.id, reserva: trabajo.reserva});
  if (respuesta.getResponseCode() !== 204 || Date.now() >= limite) {
    confirmarCorreo_(config, reservado);
    return false;
  }

  guardarCorreo_(config, trabajo, "invocando");
  let fase = "enviado";
  try {
    MailApp.sendEmail({
      to: trabajo.destinatario,
      subject: trabajo.asunto,
      body: trabajo.texto,
      htmlBody: trabajo.html,
      name: "STOCKEX",
      ...(archivo ? {attachments: [archivo]} : {}),
    });
  } catch (_) {
    fase = "proveedor";
  }
  confirmarCorreo_(config, guardarCorreo_(config, trabajo, fase));
  return fase === "enviado";
}

// Función del disparador. Un proyecto y un propietario aislados para esta integración.
function procesarCierres() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const config = configuracionCorreo_(PropertiesService.getScriptProperties());
    const limite = Date.now() + 4 * 60 * 1000;
    config.limite = limite;
    config.puedeCalentar = true;
    conciliarDiarioCorreo_(config);
    for (let i = 0; i < config.lote && Date.now() < limite; i += 1) {
      const capacidad = config.documentos ? {documentos: true} : {};
      const trabajo = trabajoCorreo_(consultarCorreo_(config, "reservar", capacidad), config.documentos);
      if (trabajo === null || !intentarCorreo_(config, trabajo, limite)) break;
    }
  } catch (_) {
    console.warn("STOCKEX: procesamiento interrumpido. Se conserva el diario para revisión o recuperación.");
  } finally {
    lock.releaseLock();
  }
}

function instalarDisparadorCierres() {
  configuracionCorreo_(PropertiesService.getScriptProperties());
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    desactivarDisparadorCierres();
    ScriptApp.newTrigger("procesarCierres").timeBased().everyMinutes(15).create();
  } finally {
    lock.releaseLock();
  }
}

function desactivarDisparadorCierres() {
  for (const trigger of ScriptApp.getProjectTriggers()) {
    if (trigger.getHandlerFunction() === "procesarCierres") ScriptApp.deleteTrigger(trigger);
  }
}
