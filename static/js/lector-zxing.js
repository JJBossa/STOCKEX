import {prepareZXingModule, readBarcodes} from "../vendor/zxing-wasm/reader/index.js";

const binario = new URL("../vendor/zxing-wasm/reader/zxing_reader.wasm", import.meta.url);

export function prepararMotor() {
    return prepareZXingModule({overrides: {locateFile: () => binario.href}, fireImmediately: true});
}

export async function decodificar(pixeles) {
    const opciones = {tryHarder: true, tryRotate: true, maxNumberOfSymbols: 1};
    const [ean] = await readBarcodes(pixeles, {...opciones, formats: ["EAN13"]});
    if (ean?.isValid) return {texto: ean.text, formato: "EAN13"};
    const [otro] = await readBarcodes(pixeles, {...opciones, formats: ["EAN8", "UPCA", "UPCE", "Code128", "Code39"]});
    if (!otro?.isValid) return null;
    if (otro.format === "UPCE") {
        const texto = otro.extra && JSON.parse(otro.extra).UPCE;
        return texto ? {texto, formato: "UPCE"} : null;
    }
    if (otro.format === "UPCA" && /^0\d{12}$/.test(otro.text)) {
        return {texto: otro.text.slice(1), formato: "UPCA"};
    }
    return {texto: otro.text, formato: otro.format};
}
