"""Vajilla por instancia y determinista (DEC 06/11/2026, revisión de MrM de la tira de calidad · Op §4 fidelidad).

La difusión no sabe cuántos lugares hay en la mesa: con la vajilla como una sola región inventaba dos charolas gigantes
y borraba platos, servilletas, cubiertos y copas. Ahora:
- Cada pieza de vajilla se detecta (Grounding DINO + SAM, como el paso 2) y se clasifica: plato, copa, cubierto o
  servilleta (SigLIP sin entrenamiento extra, con la forma de la caja para desempatar).
- Los platos que se reemplazan se componen de forma determinista: se ajusta una elipse a cada plato de la foto y se
  pone encima la muestra del plato del catálogo transformada (homografía afín elipse→elipse) al tamaño y posición
  reales. La difusión solo integra sombras y reflejos en un anillo alrededor (render.py).
- Lo que no se eligió (copas, cubiertos, servilletas o los platos mismos) se conserva tal cual de la foto.
- Verificación: se vuelve a detectar la vajilla en el render; el número de platos debe coincidir (±1) y el área de
  cada plato debe quedar dentro de ±25 % de la original.
"""
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

from app.pipeline import stages
from app.pipeline import texture as tex
from app.pipeline.gpu import fake

KINDS = {"plato": "a photo of a dinner plate", "copa": "a photo of a wine glass", "cubierto": "a photo of a fork, knife or spoon",
         "servilleta": "a photo of a folded cloth napkin"}
COUNT_TOLERANCE = 1
SCALE_TOLERANCE = 0.25
MIN_PLATE_PX = 150  # una "pieza" más chica no es un plato que se pueda medir


def item_kind(name: str) -> str:
    """Qué pieza es un insumo de vajilla, por su nombre del catálogo."""
    n = name.lower()
    if any(w in n for w in ("copa", "vaso", "cristalería", "cristaleria")):
        return "copa"
    if any(w in n for w in ("cubierto", "cubertería", "cuberteria", "tenedor", "cuchillo", "cuchara")):
        return "cubierto"
    if "servilleta" in n:
        return "servilleta"
    return "plato"


def _shape_kind(box: list[float]) -> str | None:
    w, h = box[2] - box[0], box[3] - box[1]
    if max(w, h) > 3.5 * max(min(w, h), 1):
        return "cubierto"  # largo y delgado
    if h > 1.4 * w:
        return "copa"  # más alta que ancha
    return None


LABEL_KIND = {"copa": "copa", "cubierteria": "cubierto", "servilleta": "servilleta"}  # "vajilla" (platos) va por la frase
PHRASE_KIND = {"plate": "plato", "wine glass": "copa", "goblet": "copa", "cutlery": "cubierto", "napkin": "servilleta"}


def classify(image: Image.Image, dets: list[dict]) -> list[str]:
    """Tipo de cada pieza: la frase del prompt con la que la encontró Grounding DINO ("plate", "napkin"…). En la
    foto real es exacta; recortar y volver a clasificar con SigLIP fallaba (la servilleta negra tapa el plato)."""
    kinds = [LABEL_KIND.get(d["label"]) or PHRASE_KIND.get(d.get("phrase", "").strip()) for d in dets]
    if all(kinds):
        return kinds
    if fake():
        return [k or _shape_kind(d["box"]) or "plato" for k, d in zip(kinds, dets)]
    crops = []
    for d in dets:
        x0, y0, x1, y1 = d["box"]
        mx, my = (x1 - x0) * 0.1, (y1 - y0) * 0.1
        crops.append(image.crop((max(0, x0 - mx), max(0, y0 - my), min(image.width, x1 + mx), min(image.height, y1 + my))))
    sims = tex.embed_images(crops) @ tex.embed_texts(list(KINDS.values())).T
    names = list(KINDS)
    return [k or (_shape_kind(d["box"]) if _shape_kind(d["box"]) == "cubierto" else names[int(np.argmax(s))])
            for k, d, s in zip(kinds, dets, sims)]


def instances(image: Image.Image) -> list[dict]:
    """Piezas de vajilla de la imagen: caja, máscara (SAM, sin huecos) y tipo."""
    dets = [d for d in stages.detect(image, list(stages.TABLEWARE)) if d["label"] in stages.TABLEWARE]
    if not dets:
        return []
    masks = stages.segment(image, dets)
    kinds = classify(image, dets)
    return [{"box": d["box"], "score": d["score"], "mask": ndimage.binary_fill_holes(m), "kind": k} for d, m, k in zip(dets, masks, kinds)]


# ---------- elipses ----------
def ellipse(mask: np.ndarray) -> dict | None:
    """Elipse con los mismos momentos que la máscara: centro, semiejes (a ≥ b) y ángulo del eje mayor."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 20:
        return None
    cx, cy = xs.mean(), ys.mean()
    vals, vecs = np.linalg.eigh(np.cov(np.stack([xs - cx, ys - cy])))
    return {"cx": float(cx), "cy": float(cy), "a": float(2 * np.sqrt(max(vals[1], 1e-6))), "b": float(2 * np.sqrt(max(vals[0], 1e-6))),
            "theta": float(np.arctan2(vecs[1, 1], vecs[0, 1])), "area": int(mask.sum())}


def ellipse_mask(shape: tuple[int, int], e: dict) -> np.ndarray:
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    dx, dy = xx - e["cx"], yy - e["cy"]
    c, s = np.cos(e["theta"]), np.sin(e["theta"])
    u, v = dx * c + dy * s, -dx * s + dy * c
    return (u / e["a"]) ** 2 + (v / e["b"]) ** 2 <= 1


def plates(insts: list[dict]) -> list[dict]:
    """Un plato por lugar: los platos anidados (el plato sobre el plato base) cuentan como uno, el más grande."""
    cands = sorted([dict(i, ellipse=ellipse(i["mask"])) for i in insts if i["kind"] == "plato" and i["mask"].sum() >= MIN_PLATE_PX],
                   key=lambda i: -i["mask"].sum())
    out = []
    for p in cands:
        e = p["ellipse"]
        if e and not any(ellipse_mask(o["mask"].shape, o["ellipse"])[int(e["cy"]), int(e["cx"])] for o in out):
            x0, y0, x1, y1 = p["box"]
            out.append({**p, "box_area": float((x1 - x0) * (y1 - y0))})
    return out


def see_through(image: Image.Image, labels: np.ndarray, surface_ids: list[int], insts: list[dict],
                replaced: tuple[str, ...] = ()) -> np.ndarray:
    """Lo que dentro de un cubierto o una copa es la mesa vieja (entre tenedor y cuchillo, a través del cristal) o el
    plato viejo detrás de la copa: no se conserva, así se ve el mantel o el plato nuevo. Solo zonas sólidas (apertura
    morfológica): bordes, reflejos y el tallo se quedan, para que la pieza no se rompa. Sin esto quedaba un halo del
    mantel viejo y restos de los platos viejos, que la verificación contaba como platos de más."""
    from app.pipeline import color

    lab = color.rgb_to_lab(np.asarray(image))
    refs = []
    surface = np.isin(labels, surface_ids)
    if surface.sum() >= 100:
        refs.append(lab[surface])
    if "plato" in replaced:
        old = np.logical_or.reduce([i["mask"] for i in insts if i["kind"] == "plato"] or [surface & False])
        bright = old & (lab[..., 0] > 70)  # la loza; no la servilleta oscura ni el plato base dorado
        if bright.sum() >= 100:
            refs.append(lab[bright])
    out = np.zeros(labels.shape, bool)
    if not refs:
        return out
    near = np.zeros(labels.shape, bool)
    for px in refs:
        ref = np.median(px, axis=0)
        spread = np.median(np.abs(px - ref), axis=0)
        near |= np.sqrt((((lab - ref) / np.maximum(spread * 3, 6)) ** 2).sum(-1)) < 1
    for i in insts:
        if i["kind"] in ("cubierto", "servilleta"):  # las copas se conservan enteras (cambio 1); el plato detrás, con matting (cambio 6)
            out |= ndimage.binary_opening(i["mask"] & near, iterations=1)
    return out


def sample_ellipse(sample: Image.Image) -> dict:
    """La elipse del plato en la muestra del catálogo (recorte sobre gris neutro): el componente del centro."""
    arr = np.asarray(sample, np.int16)
    m = np.abs(arr - tex.NEUTRAL).max(axis=-1) > 20  # shortcut: un plato gris neutro se confundiría con el fondo; guardar la máscara si pasa
    m = ndimage.binary_opening(m, iterations=2)
    lab, n = ndimage.label(m)
    if n:
        center = lab[lab.shape[0] // 2, lab.shape[1] // 2]
        keep = center if center else 1 + int(np.argmax(ndimage.sum(m, lab, range(1, n + 1))))
        e = ellipse(ndimage.binary_fill_holes(lab == keep))
        if e and e["a"] > 20:
            return e
    h, w = arr.shape[:2]
    return {"cx": w / 2, "cy": h / 2, "a": w * 0.45, "b": h * 0.45, "theta": 0.0, "area": 0}


def warp(sample: Image.Image, src: dict, dst: dict, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """La muestra del plato llevada de su elipse a la del plato de la foto (homografía afín: elipse → elipse).
    Devuelve (RGB del tamaño de la foto, alfa 0-1 con borde suave)."""
    def basis(e):
        c, s = np.cos(e["theta"]), np.sin(e["theta"])
        return np.array([[c, -s], [s, c]]) @ np.diag([e["a"], e["b"]])

    a = basis(dst) @ np.linalg.inv(basis(src))  # destino = a · (origen − c_src) + c_dst
    inv = np.linalg.inv(a)
    t = np.array([src["cx"], src["cy"]]) - inv @ np.array([dst["cx"], dst["cy"]])
    coeffs = (inv[0, 0], inv[0, 1], t[0], inv[1, 0], inv[1, 1], t[1], 0.0, 0.0)  # PIL: de la salida a la entrada
    rgb = np.asarray(sample.convert("RGB").transform(size, Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC))
    inside = ellipse_mask((size[1], size[0]), dst)
    alpha = np.asarray(Image.fromarray(inside.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(1)), np.float32) / 255
    return rgb, alpha * inside


def verify(before: list[dict], after: list[dict]) -> dict:
    """Conteo (±1) y escala (±25 % del área de cada plato original, emparejado por cercanía). El área es la de la caja
    del detector: con SAM, en la foto la máscara toma el plato base completo y en el render a veces solo el plato de
    encima (la muestra del catálogo es un juego de dos), y la medida no era comparable."""
    scale = []
    for p in before:
        e = p["ellipse"]
        near = [q for q in after if np.hypot(q["ellipse"]["cx"] - e["cx"], q["ellipse"]["cy"] - e["cy"]) < max(e["b"], 8)]
        if near:
            q = min(near, key=lambda q: np.hypot(q["ellipse"]["cx"] - e["cx"], q["ellipse"]["cy"] - e["cy"]))
            scale.append(round(q.get("box_area", q["ellipse"]["area"]) / max(p.get("box_area", e["area"]), 1), 2))
    count_ok = abs(len(after) - len(before)) <= COUNT_TOLERANCE
    scale_ok = all(abs(r - 1) <= SCALE_TOLERANCE for r in scale)
    return {"plates_before": len(before), "plates_after": len(after), "count_ok": count_ok, "scale": scale, "scale_ok": scale_ok,
            "ok": count_ok and scale_ok}
