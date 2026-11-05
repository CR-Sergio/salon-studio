"""Validación y normalización de fotos de recinto (DEC P-30 + HEIC, 06/11/2026).

Acepta JPEG, PNG, WebP y HEIC/HEIF; máx. 25 MB; lado corto ≥ 1024 px. Corrige la orientación (EXIF) y guarda un JPEG
nuevo SIN metadatos: así se va el GPS y cualquier otro dato del teléfono.
"""
import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 25 * 2**20
MIN_SHORT_SIDE = 1024
MAX_LONG_SIDE = 4096  # tope de trabajo (salida máxima del SRS §2.3: 4K); evita que una foto de 48 MP agote la memoria del pipeline
ALLOWED = {"JPEG", "PNG", "WEBP", "HEIF"}  # pillow-heif reporta HEIC como HEIF
Image.MAX_IMAGE_PIXELS = 80_000_000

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
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))
            fmt = img.format
            if fmt not in ALLOWED:
                raise PhotoError("Formato no aceptado: usa JPEG, PNG, WebP o HEIC")
            img = ImageOps.exif_transpose(img)  # también carga los pixeles: aquí truena un archivo dañado
    except PhotoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, SyntaxError):
        raise PhotoError("El archivo no es una imagen válida")
    if min(img.size) < MIN_SHORT_SIDE:
        raise PhotoError(f"La foto es muy pequeña ({img.width}×{img.height}); el lado corto debe medir al menos {MIN_SHORT_SIDE} px")
    img = img.convert("RGB")
    img.thumbnail((MAX_LONG_SIDE, MAX_LONG_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92, optimize=True)  # sin exif=: el archivo nuevo no lleva metadatos
    return out.getvalue(), img.size
