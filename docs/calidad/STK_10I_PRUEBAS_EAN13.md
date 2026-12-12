# STK-10I · Pruebas complementarias con fotografías EAN-13

## Fotografías originales

Los tres JPEG de `STK-10I_fotos_originales_EAN13.zip` miden 1152 × 1536 píxeles. ZXing-C++ los decodificó completos, en su orientación de origen y sin ajustes previos. Las mediciones de Chromium 156 corresponden a diez pasadas tras inicializar el motor. El cronómetro abarca la decodificación de píxeles y excluye la apertura del JPEG, la preparación del lienzo y el acceso al catálogo.

| Fotografía | Producto | Resultado exacto | Orientación | Mediana de lectura |
| --- | --- | --- | --- | --- |
| `IMG_2482.jpeg` | Coca-Cola | `7801610001523`, control 3 | Vertical | 3,6 ms |
| `IMG_2481.jpeg` | Pisco especial 35°, 1 litro | `7802175455912`, control 2 | Horizontal | 3,0 ms |
| `IMG_2484.jpeg` | Vino Santa Rita, 2 litros | `7804330005925`, control 5 | Horizontal | 3,1 ms |

La inicialización del motor con el binario local tomó 9,0 ms. Los rangos de lectura fueron 3,6–4,0 ms para Coca-Cola, 2,9–3,4 ms para el pisco y 2,9–4,8 ms para Santa Rita. Son mediciones del entorno de pruebas.

## Resolución, giro y condiciones difíciles

| Variante de los originales | Coca-Cola | Pisco | Santa Rita |
| --- | --- | --- | --- |
| Giro de 90°, 180° o 270° | Exacta en los tres giros | Exacta en los tres giros | Exacta en los tres giros |
| Giro de 15° de la foto completa | Sin lectura | Exacta | Sin lectura |
| Tamaño al 75 % | Exacta | Exacta | Exacta |
| Tamaño al 50 % | Resultado variable entre corridas | Exacta | Sin lectura |
| Contraste al 50 % | Exacta | Exacta | Sin lectura |
| Reflejo simulado superpuesto a las barras | Exacta | Sin lectura | Sin lectura |
| Recorte alrededor de la etiqueta, con márgenes | Exacta | Exacta | Exacta |
| Recorte al 50 % del tamaño | Exacta | Sin lectura | Exacta |
| Recorte al 50 % de contraste | Exacta | Exacta | Exacta |
| Recorte a 15° | Exacta | Exacta | Sin lectura |

Coca-Cola tiene el código vertical y un reflejo intenso fuera de las barras. La etiqueta del pisco presenta curvatura y la lectura dejó de responder con el reflejo simulado sobre el código. En Santa Rita, la etiqueta curvada tiene menor contraste y sufre más ante el giro leve. Los recortes recuperaron lecturas en algunas condiciones y fallaron en otras. El escáner alterna el fotograma completo con un recorte centrado, mantiene la búsqueda en las dos orientaciones y ofrece linterna cuando el dispositivo la declara. Queda por medir en dispositivos la utilidad de corregir una inclinación leve y de ajustar el contraste de forma adaptativa.

## Integración y controles

El flujo de Chromium alimentó el escáner real de STOCKEX con fotogramas repetidos de cada JPEG mediante una pista simulada. Cada sesión de cámara agregó una unidad y la pista terminó al detectar el código. Dos lecturas HID emuladas por etiqueta agregaron otras dos unidades. El carrito temporal quedó con tres unidades por producto y cero POST financieros o ventas guardadas. Los tres registros reutilizaron el importe de control que ya empleaban las pruebas de POS. La coincidencia con el catálogo se hizo por SKU exacto y contempló códigos ausentes, inactivos, ambiguos, precio inválido y una coincidencia parcial que debía descartarse.

Como controles adicionales se validaron los dígitos verificadores, incluido un símbolo con las barras del último dígito alteradas y un diagnóstico de checksum de ZXing. Se comprobó la lectura de EAN-8, UPC-A, UPC-E, Code 128 y Code 39, y la exclusión de QR. Los símbolos EAN-13 sintéticos de 3 píxeles por módulo funcionaron con giro, reflejo y curvatura simulados. Al reducirlos a 1,5 píxeles por módulo quedaron sin lectura.

Las lecturas de JPEG y las pistas simuladas dejan pendiente la validación con cámara física. [Guía del escáner y procedimiento en dispositivos](../funcionalidades/STK_10I_LECTURA_CODIGOS_BARRAS.md)

## Repetir la prueba

Desde la raíz del repositorio, con el entorno de Django activo y Chromium instalado mediante Playwright o disponible mediante `CHROMIUM_PATH`.

```sh
deps_stk10i=$(mktemp -d)
npm install --prefix "$deps_stk10i" playwright@1.57.0 zxing-wasm@3.1.9 bwip-js@4.11.4
"$deps_stk10i/node_modules/.bin/playwright" install chromium

STK10I_NODE_MODULES="$deps_stk10i/node_modules" node tests/browser/codigos-stk10i.mjs \
  "/ruta/IMG_2482.jpeg" "/ruta/IMG_2481.jpeg" "/ruta/IMG_2484.jpeg"
```

El ensayo con archivos utiliza los tres originales en el orden Coca-Cola, pisco y Santa Rita. Si falla un original o aparece una coincidencia incorrecta, el comando informa el fallo. Al omitir los archivos se ejecuta el grupo independiente con imágenes sintéticas.
