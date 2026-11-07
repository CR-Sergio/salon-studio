"""Cambios 3 y 4 del reporte de fidelidad (DEC 06/11/2026): el artículo del catálogo puesto en la escena.

- Cada instancia vieja (p. ej. cada silla, Grounding DINO + SAM) recibe el recorte REAL de la foto de catálogo
  (texture.cutout: el objeto sobre gris neutro), escalado a su tamaño y en su lugar: apoyado en el piso si se ve
  completa, o desde el borde superior si la mesa le tapa las patas (sillas del otro lado de la mesa).
- La máscara de inserción es la UNIÓN de la silueta vieja y la nueva, dilatada (INSERT_PX): el respaldo nuevo cabe.
- Orden por profundidad: lo que está más cerca que la silla (mesa, mantel, vajilla) la sigue tapando.
- Bordes para ControlNet Union (canny) y profundidad plana de cada silla nueva sobre la escena limpia.
"""
import numpy as np
from PIL import Image
from scipy import ndimage

from app.pipeline import stages
from app.pipeline import texture as tex
from app.pipeline.gpu import fake

INSERT_PX = 12  # "dilatada 8–16 px"
FRONT_TOL = 0.02  # diferencia de profundidad (0-1) para decir que algo está delante de la silla


def cutout_rgba(patch: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Del recorte sobre gris neutro: RGB y alfa del objeto (los huecos entre varillas quedan transparentes)."""
    arr = np.asarray(patch.convert("RGB"))
    m = np.abs(arr.astype(np.int16) - tex.NEUTRAL).max(axis=-1) > 18  # shortcut: un artículo gris neutro se confunde con el fondo
    m = ndimage.binary_opening(m, iterations=1)
    lab, n = ndimage.label(m)
    if n:
        m = lab == 1 + int(np.argmax(ndimage.sum(m, lab, range(1, n + 1))))
    ys, xs = np.nonzero(m)
    if len(xs) < 50:
        return arr, np.ones(arr.shape[:2], np.float32)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    alpha = ndimage.gaussian_filter(m.astype(np.float32), 0.7)[y0:y1, x0:x1]
    return arr[y0:y1, x0:x1], np.clip(alpha, 0, 1)


ZOOM_MIN_AREA = 0.02  # cajas que ocupan más de 2 % de la foto se revisan con zoom
MASK_NMS = 0.6  # dos máscaras que se traslapan más que esto son la misma silla


def _zoom(image: Image.Image, cls: str, box: list[float]) -> list[dict]:
    """Segunda pasada sobre el recorte de una caja: en una fila de sillas encimadas el detector da una sola caja para
    varias; con zoom las separa (en "Prueba mesas", la fila derecha: de 2 cajas a 5 sillas)."""
    x0, y0, x1, y1 = box
    mx, my = (x1 - x0) * 0.12, (y1 - y0) * 0.12
    c = (max(0, int(x0 - mx)), max(0, int(y0 - my)), min(image.width, int(x1 + mx)), min(image.height, int(y1 + my)))
    k = min(2.0, 1024 / max(c[2] - c[0], c[3] - c[1]))
    crop = image.crop(c).resize((max(1, int((c[2] - c[0]) * k)), max(1, int((c[3] - c[1]) * k))), Image.Resampling.LANCZOS)
    return [{**d, "box": [c[0] + d["box"][0] / k, c[1] + d["box"][1] / k, c[0] + d["box"][2] / k, c[1] + d["box"][3] / k]}
            for d in stages.detect(crop, [cls]) if d["label"] == cls]


def instances(image: Image.Image, cls: str, labels: np.ndarray | None) -> list[np.ndarray]:
    """Máscaras de cada instancia de la clase (lo visible según el mapa de etiquetas, si se da)."""
    dets = [d for d in stages.detect(image, [cls]) if d["label"] == cls]
    big = [d for d in dets if (d["box"][2] - d["box"][0]) * (d["box"][3] - d["box"][1]) > ZOOM_MIN_AREA * image.width * image.height]
    for d in big if not fake() else ():
        dets += _zoom(image, cls, d["box"])
    if not dets:
        return []
    dets = stages.nms(sorted(dets, key=lambda d: -d["score"]), 0.6)
    masks = stages.segment(image, dets)
    if labels is not None:
        masks = [m & (labels == stages.CLASS_ID[cls]) for m in masks]
    kept: list[np.ndarray] = []
    for d, m in sorted(zip(dets, masks), key=lambda t: -t[0]["score"]):  # NMS por máscara: la misma silla con dos cajas
        if m.sum() >= 200 and all((m & k).sum() / max(1, min(m.sum(), k.sum())) < MASK_NMS for k in kept):
            kept.append(m)
    return kept


def place(rgb: np.ndarray, alpha: np.ndarray, old: np.ndarray, front: np.ndarray, size: tuple[int, int]) -> dict:
    """El recorte del catálogo sobre la instancia vieja `old`. `front`: lo que está delante y la sigue tapando."""
    w, h = size
    ys, xs = np.nonzero(old)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    ch, cw = alpha.shape
    bottom_row = old[y1 - 1]
    below = front[min(h - 1, y1 + 2)]
    hidden_legs = (below & bottom_row).sum() > 0.3 * max(1, bottom_row.sum())  # la mesa le tapa la parte de abajo
    if hidden_legs:  # se escala por el ancho y se apoya arriba
        s = (x1 - x0) / cw
        top = y0
    else:  # se escala por la altura y se apoya en el piso
        s = (y1 - y0) / ch
        top = y1 - round(ch * s)
    nw, nh = max(1, round(cw * s)), max(1, round(ch * s))
    left = round((x0 + x1) / 2 - nw / 2)
    canvas_rgb = np.zeros((h, w, 3), np.float32)
    canvas_a = np.zeros((h, w), np.float32)
    small_rgb = np.asarray(Image.fromarray(rgb).resize((nw, nh), Image.Resampling.LANCZOS), np.float32)
    small_a = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).resize((nw, nh), Image.Resampling.LANCZOS), np.float32) / 255
    sx0, sy0 = max(0, -left), max(0, -top)
    dx0, dy0 = max(0, left), max(0, top)
    dx1, dy1 = min(w, left + nw), min(h, top + nh)
    if dx1 > dx0 and dy1 > dy0:
        canvas_rgb[dy0:dy1, dx0:dx1] = small_rgb[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
        canvas_a[dy0:dy1, dx0:dx1] = small_a[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
    canvas_a[front] = 0  # orden por profundidad: lo de enfrente sigue enfrente
    new = canvas_a > 0.5
    return {"rgb": canvas_rgb, "alpha": canvas_a, "new": new, "old": old, "hidden_legs": bool(hidden_legs),
            "insert": ndimage.binary_dilation(old | new, iterations=INSERT_PX)}


def row_depth(old: np.ndarray, depth: np.ndarray) -> np.ndarray:
    """Profundidad de la silla vieja fila por fila (el respaldo está más lejos que el asiento o las patas): la mesa la
    tapa solo donde de verdad está más cerca que ESA parte de la silla. Fuera de su alto, la fila más cercana."""
    rows = np.nonzero(old.any(axis=1))[0]
    med = np.array([np.median(depth[r][old[r]]) for r in rows])
    return np.interp(np.arange(old.shape[0]), rows, med)


def place_all(image: Image.Image, patch: Image.Image, cls: str, labels: np.ndarray, depth: np.ndarray, clean_depth: np.ndarray) -> list[dict]:
    """Una colocación por instancia, de la más lejana a la más cercana (las cercanas se pintan encima)."""
    rgb, alpha = cutout_rgba(patch)
    surfaces = np.isin(labels, [stages.CLASS_ID["mesa"], stages.CLASS_ID["mantel"], stages.CLASS_ID["vajilla"]])
    placed = []
    for old in instances(image, cls, labels):
        d = float(np.median(depth[old]))
        front = surfaces & (clean_depth > row_depth(old, depth)[:, None] + FRONT_TOL)
        p = place(rgb, alpha, old, front, image.size)
        p["depth"] = d
        placed.append(p)
    return sorted(placed, key=lambda p: p["depth"])


def edges(img: np.ndarray, thr: float = 0.12) -> np.ndarray:
    """Mapa de bordes (blanco sobre negro) para ControlNet Union en modo canny."""
    g = np.asarray(Image.fromarray(img.astype(np.uint8)).convert("L"), np.float32) / 255
    g = ndimage.gaussian_filter(g, 1.0)
    mag = np.hypot(ndimage.sobel(g, 0), ndimage.sobel(g, 1))
    return mag > thr * max(float(mag.max()), 1e-6)
