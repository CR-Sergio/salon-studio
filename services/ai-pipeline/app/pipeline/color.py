"""Color del render (DEC 06/11/2026, revisión de calidad del Sprint 6).

- `grade`: el `lighting_preset` (SRS §5) como corrección fotométrica GLOBAL — temperatura de color, exposición,
  contraste y saturación, pixel por pixel. No mueve nada de lugar: la geometría y la estructura de la foto (y del
  "fondo" protegido, SRS §1.1) quedan intactas; solo cambia el tono, como lo haría la luz del salón.
- Lab (D65) para medir el color del material: `delta` pesa poco la luminosidad (la luz puede oscurecer o aclarar) y
  mucho el tono y la saturación (el material no cambia: roble sigue siendo roble).
"""
import numpy as np

# ganancias por canal en luz lineal (temperatura), exposición, contraste y saturación
GRADES = {
    "WARM": {"gains": (1.08, 1.0, 0.84), "exposure": 1.0, "contrast": 1.04, "saturation": 1.05},
    "AMBER": {"gains": (1.12, 0.94, 0.68), "exposure": 0.82, "contrast": 1.08, "saturation": 1.08},
    "RGB_PARTY": {"gains": (1.02, 0.82, 1.16), "exposure": 0.7, "contrast": 1.12, "saturation": 1.2},
    "NATURAL_DAY": {"gains": (0.98, 1.0, 1.04), "exposure": 1.06, "contrast": 1.0, "saturation": 1.0},
}
L_WEIGHT = 0.3  # en `delta`: la luminosidad cuenta 30 %; tono y saturación, completos

_M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
_WHITE = np.array([0.95047, 1.0, 1.08883])


def to_linear(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def grade(rgb: np.ndarray, preset: str) -> np.ndarray:
    """uint8 (…, 3) → uint8 (…, 3) con la luz del preset."""
    g = GRADES[preset]
    lin = to_linear(rgb.astype(np.float32) / 255) * np.array(g["gains"], np.float32) * g["exposure"]
    out = to_srgb(lin)
    out = (out - 0.5) * g["contrast"] + 0.5
    gray = (out * np.array([0.299, 0.587, 0.114], np.float32)).sum(-1, keepdims=True)
    out = gray + (out - gray) * g["saturation"]
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    xyz = to_linear(rgb.astype(np.float32) / 255) @ _M.T.astype(np.float32) / _WHITE.astype(np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_rgb(lab: np.ndarray) -> np.ndarray:
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.2069, f ** 3, (f - 16 / 116) / 7.787) * _WHITE.astype(np.float32)
    lin = xyz @ np.linalg.inv(_M).T.astype(np.float32)
    return (to_srgb(lin) * 255 + 0.5).astype(np.uint8)


def delta(a: np.ndarray, b: np.ndarray) -> float:
    d = np.asarray(a, np.float32) - np.asarray(b, np.float32)
    return float(np.sqrt((L_WEIGHT * d[0]) ** 2 + d[1] ** 2 + d[2] ** 2))


def hex_rgb(h: str) -> np.ndarray:
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.uint8)


def rgb_hex(rgb) -> str:
    return "#" + "".join(f"{int(v):02x}" for v in rgb)


def dominant(pixels: np.ndarray) -> str:
    """Color representativo (mediana en Lab) de un conjunto de pixeles RGB (n, 3)."""
    lab = rgb_to_lab(pixels.reshape(-1, 3))
    return rgb_hex(lab_to_rgb(np.median(lab, axis=0)))


NAMES = {  # para el texto del prompt: el color del catálogo con palabras
    "white": (245, 245, 240), "ivory": (240, 234, 214), "cream": (238, 226, 196), "beige": (215, 195, 160),
    "champagne": (230, 210, 170), "gold": (205, 165, 70), "silver": (192, 192, 192), "gray": (128, 128, 128),
    "charcoal": (60, 60, 60), "black": (20, 20, 20), "brown": (110, 75, 45), "light oak brown": (175, 130, 85),
    "dark walnut brown": (80, 55, 35), "terracotta": (190, 95, 60), "rust": (160, 70, 40), "burgundy": (110, 25, 40),
    "red": (190, 30, 40), "pink": (230, 160, 180), "blush": (235, 195, 190), "dusty rose": (195, 130, 135),
    "orange": (230, 130, 40), "mustard": (200, 160, 40), "yellow": (240, 210, 60), "sage green": (150, 170, 130),
    "olive green": (110, 115, 60), "emerald green": (20, 110, 70), "green": (60, 140, 60), "teal": (30, 120, 120),
    "navy blue": (30, 40, 80), "blue": (50, 90, 170), "light blue": (160, 190, 220), "lavender": (180, 160, 210),
    "purple": (110, 60, 140),
}
_NAMES_LAB = rgb_to_lab(np.array(list(NAMES.values()), np.uint8))


def color_name(h: str) -> str:
    lab = rgb_to_lab(hex_rgb(h))
    return list(NAMES)[int(np.argmin(((_NAMES_LAB - lab) ** 2).sum(-1)))]
