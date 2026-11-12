"""Controles alrededor de FLUX.2 [klein] 4B (P-36/P-37, MrM 08/11/2026). Funciones puras (numpy/PIL), sin modelos, para
que el mismo código corra en el arnés local y en Kaggle; el producto los adoptará en la integración.

1. Recorte: FLUX solo ve la mesa elegida y sus sillas (con margen para la caída y los respaldos); nada afuera cambia.
2. Zona editable estricta dentro del recorte: la cubierta con su caída, las siluetas de sus sillas y la altura del
   centro/copas SOLO sobre la proyección de la cubierta. Lo de afuera se restaura, con el color de FLUX igualado al de la
   foto en esa misma zona (sin escalones de luz).
3. Conteo: sillas del resultado contra las originales (el detector corre aparte); reintento con otra semilla.
4. Instrucción precisa (sillas y lugares exactos, forma de la mesa, no mover muebles, quitar lo anterior, no tocar el piso).
5. Piso: fuera de la zona (sin reflejos ni cambio de material).
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

from app.pipeline import color

TABLE_LABELS = ("mantel", "mesa", "vajilla", "copa", "cubierteria", "servilleta", "centro", "camino")
MIN_TABLE = 0.004  # una mesa ocupa al menos 0.4 % de la foto
SURFACE_MIN = 0.2  # ...y al menos 20 % de ella es mantel o mesa
FRAGMENT_GAP = 0.15  # fragmentos de la misma mesa: separados a lo más por 15 % del ancho (el respaldo de una silla)
CHAIR_REACH = 0.02  # una silla es de la mesa si, dilatada 2 % del ancho de la foto, la toca...
DEPTH_TOL = 0.06  # ...y su base está a la profundidad de la mesa (± 6 % del rango)
MARGIN = 0.10  # margen del recorte a cada lado
LIFT_CHAIR = 0.45  # altura sobre la cubierta para el centro bajo y las copas: ~45 % de la altura de una silla (~40 cm)
LIFT_TABLE = 0.3  # sin sillas: 30 % de la altura de la mesa
LIFT_INSET = 0.10  # la franja no llega a las orillas de la cubierta (ahí no hay centro ni copas altas)
CHAIR_DILATE = 6
ZONE_DILATE = 4
FEATHER = 3
WORK_LONG = 1024  # lado largo del recorte que ve FLUX (resolución de trabajo, múltiplo de 16)
STD_CLAMP = (0.7, 1.4)


def tables(labels: np.ndarray, class_id: dict) -> list[np.ndarray]:
    """Mesas candidatas: cada componente conexo de mantel/mesa/vajilla/centro con al menos SURFACE_MIN de mantel o mesa
    (una lámpara, una rosa o un candelabro detectados como "centro" no son mesas)."""
    group = np.isin(labels, [class_id[c] for c in TABLE_LABELS if c in class_id])
    surface = np.isin(labels, [class_id["mantel"], class_id["mesa"]])
    lab, n = ndimage.label(group)
    return [c for c in (lab == k for k in range(1, n + 1))
            if c.sum() >= MIN_TABLE * labels.size and (c & surface).sum() >= SURFACE_MIN * c.sum()]


def suggest(cands: list[np.ndarray], depth: np.ndarray) -> int:
    """P-37: sugerencia inicial = la mesa más cercana a la cámara (mayor profundidad relativa: cerca = mayor)."""
    return int(np.argmax([float(np.median(depth[c])) for c in cands])) if cands else -1


def pick(cands: list[np.ndarray], point: tuple[int, int]) -> int:
    """P-37: el clic del vendedor en A05 elige la mesa que contiene el punto (o la más cercana a él)."""
    x, y = point
    for k, c in enumerate(cands):
        if c[y, x]:
            return k
    return int(np.argmin([np.min((np.nonzero(c)[1] - x) ** 2 + (np.nonzero(c)[0] - y) ** 2) for c in cands])) if cands else -1


def with_fragments(cands: list[np.ndarray], k: int, depth: np.ndarray) -> np.ndarray:
    """La mesa elegida junto con sus fragmentos: las sillas de adelante parten el mantel en varios componentes (a la
    misma altura en la foto, separados por poco y a la misma profundidad). Sin esto quedaba media mesa sin cambiar."""
    table = cands[k].copy()
    rng = float(np.percentile(depth, 95) - np.percentile(depth, 5)) or 1.0
    w = table.shape[1]
    rows = np.nonzero(cands[k].any(1))[0]
    d0 = float(np.median(depth[cands[k]]))
    for j, c in enumerate(cands):
        if j == k:
            continue
        r = np.nonzero(c.any(1))[0]
        overlap = max(0, min(rows[-1], r[-1]) - max(rows[0], r[0]) + 1) / max(1, min(len(r), len(rows)))
        xs_t, xs_c = np.nonzero(table.any(0))[0], np.nonzero(c.any(0))[0]
        gap = max(0, max(xs_c[0] - xs_t[-1], xs_t[0] - xs_c[-1]))
        if overlap >= 0.5 and gap <= FRAGMENT_GAP * w and abs(float(np.median(depth[c])) - d0) <= DEPTH_TOL * rng:
            table |= c
    return table


def top_hull(table: np.ndarray) -> np.ndarray:
    """La mesa como polígono convexo (rellena lo que tapan las sillas)."""
    from scipy.spatial import ConvexHull, QhullError

    ys, xs = np.nonzero(table)
    if len(xs) < 10:
        return table
    pts = np.stack([xs, ys], 1)
    try:
        hull = pts[ConvexHull(pts).vertices]
    except QhullError:
        return table
    img = Image.new("L", (table.shape[1], table.shape[0]), 0)
    ImageDraw.Draw(img).polygon([tuple(map(float, p)) for p in hull], fill=255)
    return np.asarray(img) > 127


def chairs_of(table: np.ndarray, chairs: list[np.ndarray], depth: np.ndarray) -> list[np.ndarray]:
    """Sillas de la mesa: tocan la mesa en la imagen Y su base está a la profundidad de la mesa (las de una mesa de
    atrás pueden tocarla en la imagen, pero su base queda más lejos)."""
    if not table.any():
        return []
    near = ndimage.binary_dilation(table, iterations=max(2, int(CHAIR_REACH * table.shape[1])))
    lo = float(np.percentile(depth[table], 5))
    rng = float(np.percentile(depth, 95) - np.percentile(depth, 5)) or 1.0
    out = []
    for c in chairs:
        if not (c & near).any():
            continue
        ys = np.nonzero(c.any(1))[0]
        band = max(2, (ys[-1] - ys[0]) // 10)
        base = c.copy()
        base[:ys[-1] - band] = False  # el 10 % de abajo: las patas, donde la silla toca el piso
        d = float(np.median(depth[base]))
        if d >= lo - DEPTH_TOL * rng:  # solo se descartan las de atrás: las del primer plano están más cerca que la mesa
            out.append(c)
    return out


def zone(table: np.ndarray, chairs: list[np.ndarray], floor: np.ndarray) -> np.ndarray:
    """Zona editable: cubierta con su caída + siluetas de sus sillas + altura sobre la cubierta (solo en sus columnas).
    El piso queda fuera (control 5): solo entra el anillo de dilatación que toca a la mesa o a las sillas."""
    top = top_hull(table)
    core = top | np.logical_or.reduce([ndimage.binary_dilation(c, iterations=CHAIR_DILATE) for c in chairs] or [top & False])
    rows = np.nonzero(top.any(1))[0]
    if len(rows):
        heights = [np.ptp(np.nonzero(c.any(1))[0]) + 1 for c in chairs]
        lift = int(LIFT_CHAIR * np.median(heights)) if heights else int(LIFT_TABLE * (rows[-1] - rows[0] + 1))
        xs = np.nonzero(top.any(0))[0]
        inset = int(LIFT_INSET * (xs[-1] - xs[0] + 1))
        cols = np.zeros(top.shape[1], bool)
        cols[xs[0] + inset:xs[-1] - inset + 1] = True
        first = np.argmax(top, axis=0)  # primera fila de la cubierta en cada columna
        yy = np.arange(top.shape[0])[:, None]
        core |= cols[None, :] & (yy < first[None, :]) & (yy >= first[None, :] - lift)
    z = ndimage.binary_dilation(core, iterations=ZONE_DILATE)
    return z & ~(floor & ~core)


def crop_box(zone_mask: np.ndarray, margin: float = MARGIN) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(zone_mask)
    h, w = zone_mask.shape
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    mx, my = int((x1 - x0) * margin) + 8, int((y1 - y0) * margin) + 8
    return max(0, x0 - mx), max(0, y0 - my), min(w, x1 + mx), min(h, y1 + my)


def work_size(box: tuple[int, int, int, int], long_side: int = WORK_LONG) -> tuple[int, int]:
    w, h = box[2] - box[0], box[3] - box[1]
    k = long_side / max(w, h)
    return max(16, round(w * k / 16) * 16), max(16, round(h * k / 16) * 16)


def color_match(gen: np.ndarray, ref: np.ndarray, keep: np.ndarray) -> np.ndarray:
    """Igualar el color de FLUX al de la foto en los pixeles que se restauran (media y desviación en Lab): la luz que FLUX
    cambió por su cuenta no deja escalones en el borde de la zona."""
    if keep.sum() < 500:
        return gen
    g, r = color.rgb_to_lab(gen), color.rgb_to_lab(ref)
    out = g.copy()
    for c in range(3):
        gs, rs = g[..., c][keep], r[..., c][keep]
        k = float(np.clip(rs.std() / max(gs.std(), 1e-3), *STD_CLAMP))
        out[..., c] = (g[..., c] - gs.mean()) * k + rs.mean()
    return color.lab_to_rgb(out)


def feather(mask: np.ndarray, px: int = FEATHER) -> np.ndarray:
    a = np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(px)), np.float32) / 255
    return np.where(mask, np.maximum(a, ndimage.binary_erosion(mask, iterations=px)), 0.0).astype(np.float32)


def paste(photo: np.ndarray, gen_crop: np.ndarray, box: tuple[int, int, int, int], zone_mask: np.ndarray,
          match: bool = False) -> np.ndarray:
    """La salida de FLUX (del tamaño del recorte) dentro de la zona; afuera, la foto tal cual. El igualado de color de
    todo el recorte (match) queda apagado: jalaba el terracota hacia el tono de la foto (paso 2, MrM 11/11/2026)."""
    x0, y0, x1, y1 = box
    sub = zone_mask[y0:y1, x0:x1]
    ref = photo[y0:y1, x0:x1]
    gen = color_match(gen_crop, ref, ~ndimage.binary_dilation(sub, iterations=6)) if match else gen_crop
    a = feather(sub)[..., None]
    out = photo.astype(np.float32).copy()
    out[y0:y1, x0:x1] = ref * (1 - a) + gen * a
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


CLOTH_CHROMA = 12.0  # pixeles de tela: a menos de 12 unidades a*b* de la mediana de la mesa (sin platos, copas ni flores)


def cloth_pixels(img: np.ndarray, table: np.ndarray) -> np.ndarray:
    """La tela dentro de la máscara de la mesa: el grupo de color dominante (lo de otro color son piezas encima)."""
    if table.sum() < 200:
        return table & False
    lab = color.rgb_to_lab(img)
    med = np.median(lab[table][:, 1:], axis=0)
    return table & (np.hypot(lab[..., 1] - med[0], lab[..., 2] - med[1]) <= CLOTH_CHROMA)


def recolor(img: np.ndarray, table: np.ndarray, target_lab: np.ndarray) -> np.ndarray:
    """Paso 2: lleva a*, b* de la tela hacia el color pedido; L (luz y pliegues) intacta. Solo dentro de la tela."""
    cloth = cloth_pixels(img, table)
    if cloth.sum() < 100:
        return img
    lab = color.rgb_to_lab(img)
    shift = np.asarray(target_lab[1:], np.float32) - np.median(lab[cloth][:, 1:], axis=0)
    a = feather(cloth, 2)[..., None]
    lab[..., 1:] = lab[..., 1:] + a * shift
    return np.where(cloth[..., None] | (a > 0), color.lab_to_rgb(lab), img)


def chairs_in(masks: list[np.ndarray], zone_mask: np.ndarray, frac: float = 0.5) -> int:
    """Sillas detectadas con al menos la mitad dentro de la zona."""
    return sum(1 for m in masks if m.sum() and (m & zone_mask).sum() >= frac * m.sum())


SHEET = ("image 3 (top-left: tablecloth, top-middle: charger plate, top-right: napkin with ring, bottom-left: cutlery, "
         "bottom-middle: wine glass, bottom-right: centerpiece)")


def prompt(mode: str, n: int, shape: str, cloth_hex: str = "") -> str:
    """Control 4: instrucción con cantidades exactas y prohibiciones explícitas."""
    chairs = (f"Replace each of its {n} chairs with the wooden cross-back chair of image 2 (aged oak wood, X-shaped backrest, rattan "
              f"seat): exactly {n} chairs, in the same positions, each facing the table. ") if n else ""
    places = f"exactly {n} place settings, one in front of each chair" if n else "place settings around the table"
    tone = f" in color {cloth_hex}" if cloth_hex else ""  # hex amarrado al objeto (guía de BFL)
    if mode == "vestir":
        body = (f"Cover the table with the smooth terracotta velvet tablecloth{tone} shown in {SHEET}, draping to the floor. Set {places}, at "
                "realistic scale: the gold-rim charger plate, the folded cloth napkin with a metal ring, gold cutlery on both sides of the "
                "plate and one gold-rim crystal wine glass. Put one low cylindrical centerpiece with pastel roses in the center of the table. ")
    else:
        body = (f"Replace its tablecloth with the smooth terracotta velvet tablecloth{tone} shown in {SHEET}. Remove all the existing glassware, "
                f"plates, napkins and cutlery and the existing centerpiece, and set {places}: the gold-rim charger plate, the folded cloth "
                "napkin with a metal ring, gold cutlery and one gold-rim crystal wine glass. Put one low cylindrical centerpiece with pastel "
                "roses in the center, replacing the old one. ")
    return (f"Image 1 is a crop of a real photo of an event hall showing one {shape} table and its chairs. Edit only this table and its "
            f"chairs. {chairs}{body}Keep the table {shape}, with the same size and position. Do not add, remove or move any furniture. "
            "Do not change the floor: same material, no new reflections. Do not change walls, other tables, people or anything else. "
            "Warm lighting. Photorealistic photo.")
