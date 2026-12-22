"""Validación y normalización de fotos de recinto (DEC P-30 + HEIC, 06/11/2026).

Acepta JPEG, PNG, WebP y HEIC/HEIF; máx. 25 MB; lado corto ≥ 1024 px. Corrige la orientación (EXIF) y guarda un JPEG
nuevo SIN metadatos: así se va el GPS y cualquier otro dato del teléfono.
"""
import io

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 25 * 2**20
MIN_SHORT_SIDE = 1024
MAX_LONG_SIDE = 4096  # tope de trabajo (salida máxima del SRS §2.3: 4K); evita que una foto de 48 MP agote la memoria del pipeline
ALLOWED = {"JPEG", "PNG", "WEBP", "HEIF"}  # pillow-heif reporta HEIC como HEIF
MAX_PIXELS = 50_000_000  # una foto de 48 MP cabe; más grande se rechaza antes de decodificarla
Image.MAX_IMAGE_PIXELS = MAX_PIXELS  # segunda red: Pillow truena en 2× este valor

_heif_ready = False


class PhotoError(ValueError):
    pass


def normalize(data: bytes) -> tuple[bytes, tuple[int, int]]:
    """Devuelve (JPEG sin metadatos, (ancho, alto)) o lanza PhotoError con un mensaje para el usuario."""
    global _heif_ready
    if not _heif_ready:
        from pillow_heif import register_heif_opener

        register_heif_opener()
        _heif_ready = True
    if len(data) > MAX_BYTES:
        raise PhotoError("La foto pesa más de 25 MB")
    try:
        img = Image.open(io.BytesIO(data))  # solo lee el encabezado: todavía no hay pixeles en memoria
        original = img.size
        if img.format not in ALLOWED:
            raise PhotoError("Formato no aceptado: usa JPEG, PNG, WebP o HEIC")
        if img.width * img.height > MAX_PIXELS:  # tope explícito, sin depender de filtros de avisos globales
            raise PhotoError("La foto tiene demasiados pixeles (máximo 50 megapixeles)")
        if min(img.size) < MIN_SHORT_SIDE:
            raise PhotoError(f"La foto es muy pequeña ({img.width}×{img.height}); el lado corto debe medir al menos {MIN_SHORT_SIDE} px")
        img.draft("RGB", (MAX_LONG_SIDE, MAX_LONG_SIDE))  # JPEG: decodifica ya reducido (menos memoria); otros formatos lo ignoran
        img = ImageOps.exif_transpose(img)  # también carga los pixeles: aquí truena un archivo dañado
    except PhotoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise PhotoError("El archivo no es una imagen válida")
    img = img.convert("RGB")
    img.thumbnail((MAX_LONG_SIDE, MAX_LONG_SIDE), Image.Resampling.LANCZOS)
    if min(img.size) < MIN_SHORT_SIDE:
        raise PhotoError(f"La foto es muy alargada ({original[0]}×{original[1]}); al reducirla a {MAX_LONG_SIDE} px de largo, el lado corto quedaría bajo {MIN_SHORT_SIDE} px")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92, optimize=True)  # sin exif=: el archivo nuevo no lleva metadatos
    return out.getvalue(), img.size
