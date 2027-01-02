"""Marca de cada empresa (DEC 23/12/2026 "Personalización por empresa").

De dos colores que escribe el dueño de la plataforma sale toda la paleta del portal, B04 y el PDF. El color se aclara u
oscurece lo necesario para que el texto siempre cumpla WCAG AA (IDENTIDAD_VISUAL.md): cualquier color de marca sirve.
Funciones puras.
"""
import colorsys
import io

from PIL import Image, ImageOps, UnidentifiedImageError

DEFAULT_PALETTE = {"primary": "#2036C7", "soft": "#C6CEFF", "ink": "#1B2CA0", "dark": "#1E31B8"}  # IDENTIDAD_VISUAL.md
PREVIOUS_PALETTE = {"primary": "#7B5811", "dark": "#121C2A"}  # de fábrica hasta el 01/01/2027
WHITE = "#FFFFFF"
AA = 4.5
MENU = 9.0  # el menú también lleva texto blanco al 70 %: con 9:1 ese texto sigue en AA
GREY = "#E8E8E5"
VISIBLE = 1.4  # el color suave marca fechas y etapas sobre blanco: tiene que distinguirse
LOGO_MAX_BYTES = 3 * 2**20
LOGO_BOX = (480, 160)


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _luminance(color: str) -> float:
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in _rgb(color)))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _with_lightness(color: str, lightness: float) -> str:
    h, _, s = colorsys.rgb_to_hls(*(v / 255 for v in _rgb(color)))
    return "#" + "".join(f"{round(v * 255):02X}" for v in colorsys.hls_to_rgb(h, lightness, s))


def _shift(color: str, against: str, ratio: float, step: float) -> str:
    """Mueve la luminosidad de `step` en `step` hasta llegar al contraste; el color original si ya cumple."""
    result, lightness = color.upper(), colorsys.rgb_to_hls(*(v / 255 for v in _rgb(color)))[1]
    while contrast(result, against) < ratio and (lightness > 0 if step < 0 else lightness < 1):
        lightness = min(1.0, max(0.0, lightness + step))
        result = _with_lightness(color, lightness)
    return result


def _active(menu: str, button: str) -> str:
    """El fondo de la opción actual del menú lateral (bg-gold/25 sobre el color del menú)."""
    return "#" + "".join(f"{round(0.75 * m + 0.25 * b):02X}" for m, b in zip(_rgb(menu), _rgb(button)))


def company_colors(primary: str | None, dark: str | None) -> tuple[str, str]:
    """Los dos colores de una empresa. Quien guardó uno solo ya se veía con el otro de la paleta anterior, y lo conserva."""
    factory = PREVIOUS_PALETTE if primary or dark else DEFAULT_PALETTE
    return primary or factory["primary"], dark or factory["dark"]


def palette(primary: str | None, dark: str | None) -> dict[str, str]:
    primary, dark = (None if c and c.upper() == DEFAULT_PALETTE[k] else c for k, c in (("primary", primary), ("dark", dark)))
    if not primary and not dark:
        return dict(DEFAULT_PALETTE)
    menu = _shift(dark or DEFAULT_PALETTE["dark"], WHITE, MENU, -0.02)
    if not primary:
        return {**DEFAULT_PALETTE, "dark": menu}
    button = _shift(primary, GREY, AA, -0.02)
    def lightest() -> str:
        return min(menu, _active(menu, button), key=lambda c: contrast(c, WHITE))

    while contrast(lightest(), WHITE) < AA * VISIBLE * 1.03:  # deja un color suave que cumple con el menú y con el blanco
        menu = _shift(menu, WHITE, contrast(menu, WHITE) + 0.1, -0.02)
    soft = _shift(_shift(_with_lightness(primary, 0.78), lightest(), AA, 0.02), WHITE, VISIBLE, -0.005)
    return {"primary": button, "soft": soft, "ink": _shift(button, soft, AA, -0.02), "dark": menu}


class LogoError(ValueError):
    pass


def _shows_on_white(img: Image.Image) -> bool:
    """El logo va sobre blanco en el menú, la propuesta y el PDF: algo de lo que se ve tiene que contrastar."""
    on_white = Image.alpha_composite(Image.new("RGBA", img.size, WHITE), img).convert("L")
    dark = sum(on_white.histogram()[:215])
    return dark >= img.width * img.height * 0.005


def normalize_logo(data: bytes) -> bytes:
    """PNG nuevo, sin metadatos y a lo más de 480×160. SVG no: puede traer scripts."""
    if len(data) > LOGO_MAX_BYTES:
        raise LogoError("El logo pesa más de 3 MB")
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in {"PNG", "JPEG", "WEBP"}:
            raise LogoError("Usa un logo PNG, JPG o WebP")
        if img.width * img.height > 25_000_000:
            raise LogoError("El logo tiene demasiados pixeles")
        img = ImageOps.exif_transpose(img).convert("RGBA")
    except LogoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise LogoError("El archivo no es una imagen válida")
    img.thumbnail(LOGO_BOX, Image.Resampling.LANCZOS)
    if not _shows_on_white(img):
        raise LogoError("Ese logo es casi blanco y no se vería. Sube la versión para fondos claros")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
