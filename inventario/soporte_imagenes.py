from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from struct import unpack_from
import warnings

from django.core.exceptions import ValidationError
from PIL import Image, ImageOps

MIB = 1024 * 1024
MAX_IMAGENES = 3
MAX_ENTRADA = 5 * MIB
MAX_SALIDA = 3 * MIB
MAX_CUERPO = 16 * MIB
MAX_LADO = 6000
MAX_PIXELES = 16_000_000
LADO_OPTIMIZADO = 2560
FORMATOS = ("JPEG", "PNG", "WEBP")


@dataclass(frozen=True)
class ImagenSoporte:
    contenido: bytes
    mime: str

    @property
    def resumen(self):
        return sha256(self.contenido).hexdigest()


def _validar_dimensiones(ancho, alto):
    if (
        min(ancho, alto) < 1
        or max(ancho, alto) > MAX_LADO
        or ancho * alto > MAX_PIXELES
    ):
        raise ValidationError(
            "La imagen supera el límite de 6.000 píxeles por lado o 16 megapíxeles. "
            "Redúcela y vuelve a seleccionarla."
        )


def _entero(datos, inicio, largo):
    fin = inicio + largo
    return int.from_bytes(datos[inicio:fin], "little")


def _validar_cabecera_webp(entrada):
    # libwebp can allocate its canvas while opening a RIFF, before Pillow reports size.
    if int.from_bytes(entrada[4:8], "little") + 8 != len(entrada):
        raise ValueError("Longitud RIFF inválida")
    datos = memoryview(entrada)
    cursor = 12
    while cursor + 8 <= len(datos):
        etiqueta, largo = unpack_from("<4sI", datos, cursor)
        inicio = cursor + 8
        cursor = inicio + largo + largo % 2
        if cursor > len(datos):
            raise ValueError("Bloque WebP incompleto")
        if etiqueta in (b"ANIM", b"ANMF"):
            raise ValidationError("Selecciona una imagen sin animación.")
        if etiqueta == b"VP8X":
            if largo != 10:
                raise ValueError("Cabecera VP8X inválida")
            if datos[inicio] & 2:
                raise ValidationError("Selecciona una imagen sin animación.")
            ancho = 1 + _entero(datos, inicio + 4, 3)
            alto = 1 + _entero(datos, inicio + 7, 3)
            _validar_dimensiones(ancho, alto)
        elif etiqueta == b"VP8 ":
            if largo < 10 or _entero(datos, inicio + 3, 3) != 0x2A019D:
                raise ValueError("Cabecera VP8 inválida")
            ancho = _entero(datos, inicio + 6, 2) & 0x3FFF
            alto = _entero(datos, inicio + 8, 2) & 0x3FFF
            _validar_dimensiones(ancho, alto)
        elif etiqueta == b"VP8L":
            if largo < 5 or datos[inicio] != 0x2F:
                raise ValueError("Cabecera VP8L inválida")
            medidas = _entero(datos, inicio + 1, 4)
            _validar_dimensiones(1 + (medidas & 0x3FFF), 1 + ((medidas >> 14) & 0x3FFF))
    if cursor != len(datos):
        raise ValueError("Datos WebP incompletos")


def normalizar_imagen(archivo):
    if archivo.size > MAX_ENTRADA:
        raise ValidationError("Cada fotografía debe pesar como máximo 5 MiB.")
    try:
        entrada = archivo.read(MAX_ENTRADA + 1)
        if len(entrada) > MAX_ENTRADA:
            raise ValidationError("Cada fotografía debe pesar como máximo 5 MiB.")
        if entrada.startswith(b"RIFF") and entrada[8:12] == b"WEBP":
            _validar_cabecera_webp(entrada)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(entrada), formats=FORMATOS) as original:
                _validar_dimensiones(*original.size)
                if getattr(original, "n_frames", 1) != 1:
                    raise ValidationError("Selecciona una imagen sin animación.")
                formato = original.format
                original.verify()
            with Image.open(BytesIO(entrada), formats=(formato,)) as original:
                imagen = ImageOps.exif_transpose(original)
        imagen.thumbnail((LADO_OPTIMIZADO, LADO_OPTIMIZADO), Image.Resampling.LANCZOS)
        # Encoding from pixels discards EXIF, ICC, comments and PNG text chunks.
        imagen = imagen.convert("RGBA" if imagen.has_transparency_data else "RGB")
        imagen.info.clear()
        salida = BytesIO()
        if formato != "JPEG":
            imagen.save(salida, "WEBP", lossless=True, method=2)
            if salida.tell() <= MAX_SALIDA:
                return ImagenSoporte(salida.getvalue(), "image/webp")
        salida = BytesIO()
        if imagen.mode == "RGBA":
            fondo = Image.new("RGB", imagen.size, "white")
            fondo.paste(imagen, mask=imagen.getchannel("A"))
            imagen = fondo
        imagen.save(salida, "JPEG", quality=90, subsampling=0, optimize=True)
        if salida.tell() > MAX_SALIDA:
            salida = BytesIO()
            imagen.save(salida, "JPEG", quality=83, subsampling=0, optimize=True)
        if salida.tell() > MAX_SALIDA:
            raise ValidationError(
                "No se pudo reducir la imagen a 3 MiB. Recórtala o redúcela."
            )
        return ImagenSoporte(salida.getvalue(), "image/jpeg")
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ValidationError(
            "La imagen supera el límite de dimensiones permitido."
        ) from error
    except (OSError, SyntaxError, ValueError, OverflowError, RuntimeError) as error:
        raise ValidationError(
            "Selecciona una imagen JPEG, PNG o WebP válida y sin daños."
        ) from error
