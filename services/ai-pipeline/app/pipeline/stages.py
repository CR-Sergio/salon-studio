"""Pasos 1 y 2 del SRS §2.3 con los modelos de P-31.

Cada paso carga su modelo, lo usa y lo suelta (`with loaded(...)`) antes del siguiente: en 6 GB de VRAM no caben
juntos y así los tiempos medidos son los de una GPU modesta real. Con AI_FAKE_MODELS=1 se usan salidas sintéticas.

Segmentación (DEC 06/11/2026, tras la prueba con una foto real):
- Se busca solo el vocabulario de la zona de la foto (vocabulary.json), menos las clases que el ADMIN desactivó.
- Umbral de confianza por clase. Objetos delgados (sillas, vajilla) se detectan también por mosaicos, a mayor resolución.
- Grounding DINO hace una pasada por clase (en lote), así la etiqueta de cada caja no se mezcla con otra clase.
- Una máscara de SAM por caja: las sillas se recortan con margen (más pixeles por silla); las superficies grandes
  (piso, pasto, fondo) usan la unión de las máscaras múltiples de SAM para no quedar a medias.
- Unión por clase, limpieza (cierre, huecos, motas) y traslapes por prioridad. "fondo" queda marcado como protegido.
"""
import hashlib
import json
import math
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline.gpu import device, fake, free_vram

HERE = Path(__file__).parent
LOCK = json.loads((HERE / "models.lock.json").read_text())
_VOCAB_RAW = (HERE / "vocabulary.json").read_bytes()
VOCAB = json.loads(_VOCAB_RAW)
VOCAB_VERSION = hashlib.sha256(_VOCAB_RAW).hexdigest()[:12]  # entra en la versión de las máscaras (caché del Sprint 6)
CLASSES: dict[str, dict] = VOCAB["classes"]
CLASS_ID = {name: c["id"] for name, c in CLASSES.items()}
PROTECTED = [name for name, c in CLASSES.items() if c.get("protected")]
TABLEWARE = ("vajilla", "copa", "cubierteria", "servilleta")  # piezas sobre la mesa (DEC 07/11/2026: clases separadas)
TABLEWARE_IDS = [CLASS_ID[n] for n in TABLEWARE]
SAM_BATCH = 4  # con 8 la GTX 1660 se quedaba sin memoria al re-segmentar el render (métricas)
DET_BATCH = 2


def _pretrained(cls, key: str, **kw):
    m = LOCK[key]
    return cls.from_pretrained(m["repo"], revision=m["revision"], **kw)


@contextmanager
def loaded(key: str):
    """Carga (procesador, modelo) en la GPU y los libera al salir."""
    from transformers import (AutoImageProcessor, AutoModelForDepthEstimation, AutoModelForZeroShotObjectDetection,
                              AutoProcessor, Sam2Model, Sam2Processor)

    classes = {"depth": (AutoImageProcessor, AutoModelForDepthEstimation),
               "detector": (AutoProcessor, AutoModelForZeroShotObjectDetection),
               "segmenter": (Sam2Processor, Sam2Model)}[key]
    processor = _pretrained(classes[0], key)
    model = _pretrained(classes[1], key).to(device()).eval()  # fp32: las GTX 16xx dan resultados negros en fp16
    try:
        yield processor, model
    finally:
        del model, processor
        free_vram()


# ---------- vocabulario ----------
def zone_classes(area_type: str | None, disabled: list[str] | None = None) -> list[str]:
    """Clases que se buscan en una foto: las de su zona, menos las desactivadas a mano. Sin zona: todas."""
    names = VOCAB["zones"].get(area_type or "", list(CLASSES))
    return [n for n in names if n not in set(disabled or [])]


# ---------- paso 1 ----------
def depth(image: Image.Image) -> np.ndarray:
    """Paso 1 · Depth-Map (Depth Anything V2 Small): profundidad relativa float32 del tamaño de la foto (cerca = mayor)."""
    w, h = image.size
    if fake():
        return np.tile(np.linspace(0, 1, h, dtype=np.float32)[:, None], (1, w))
    import torch

    with loaded("depth") as (processor, model), torch.inference_mode():
        inputs = processor(images=image, return_tensors="pt").to(model.device)
        out = processor.post_process_depth_estimation(model(**inputs), target_sizes=[(h, w)])
        return out[0]["predicted_depth"].float().cpu().numpy()


# ---------- paso 2a: detección ----------
def iou(a: list[float], b: list[float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def nms(dets: list[dict], thr: float = 0.5) -> list[dict]:
    """Quita cajas repetidas de la misma clase (vista completa + mosaicos), se queda con la de mayor confianza."""
    kept: list[dict] = []
    for d in sorted(dets, key=lambda d: -d["score"]):
        if all(k["label"] != d["label"] or iou(k["box"], d["box"]) < thr for k in kept):
            kept.append(d)
    return kept


def tiles(w: int, h: int) -> list[tuple[int, int, int, int]]:
    """Mosaico con traslape para ver objetos delgados a mayor resolución (Grounding DINO reduce la foto a ~800 px)."""
    cfg = VOCAB["tiles"]
    if max(w, h) < cfg["min_long_side"]:
        return []
    n, ov = cfg["grid"], cfg["overlap"]
    tw, th = math.ceil(w / n * (1 + ov)), math.ceil(h / n * (1 + ov))
    xs = [round(i * (w - tw) / (n - 1)) for i in range(n)]
    ys = [round(j * (h - th) / (n - 1)) for j in range(n)]
    return [(x, y, x + tw, y + th) for y in ys for x in xs]


def _cut_by_tile(box: list[float], tile: tuple[int, int, int, int], w: int, h: int, margin: float = 3) -> bool:
    """Una caja que toca un borde interior del mosaico está cortada: se ve completa en otro mosaico o en la vista total."""
    x0, y0, x1, y1 = tile
    return ((x0 > 0 and box[0] <= x0 + margin) or (y0 > 0 and box[1] <= y0 + margin)
            or (x1 < w and box[2] >= x1 - margin) or (y1 < h and box[3] >= y1 - margin))


def detect(image: Image.Image, names: list[str]) -> list[dict]:
    """Paso 2a · Grounding DINO: cajas de las clases pedidas, cada una con su confianza, filtradas por su umbral."""
    w, h = image.size
    if not names:
        return []
    if fake():
        demo = {"piso": [0, h * 0.6, w, h], "mesa": [w * 0.2, h * 0.5, w * 0.4, h * 0.7], "fondo": [0, 0, w, h * 0.4]}
        return [{"label": n, "score": 0.8, "box": demo[n]} for n in names if n in demo]
    import torch

    found: list[dict] = []
    with loaded("detector") as (processor, model), torch.inference_mode():
        def run(img: Image.Image, wanted: list[str], ox: int = 0, oy: int = 0) -> list[dict]:
            """Una pasada por clase, en lote: con todas las clases en un solo prompt el modelo mezcla frases
            ("table tablecloth table top") y la etiqueta queda ambigua."""
            results = []
            for k in range(0, len(wanted), DET_BATCH):  # lotes chicos: con 6 a la vez la GTX 1660 se queda sin memoria
                part = wanted[k:k + DET_BATCH]
                inputs = processor(images=[img] * len(part), text=[" ".join(f"{p}." for p in CLASSES[n]["prompts"]) for n in part],
                                   padding=True, return_tensors="pt").to(model.device)
                results += processor.post_process_grounded_object_detection(
                    model(**inputs), inputs.input_ids, threshold=min(CLASSES[n]["threshold"] for n in part),
                    text_threshold=VOCAB["text_threshold"], target_sizes=[(img.height, img.width)] * len(part))
            out = []
            for label, r in zip(wanted, results):
                phrases = r.get("text_labels") or r.get("labels") or [""] * len(r["scores"])
                for box, score, phrase in zip(r["boxes"].tolist(), r["scores"].tolist(), phrases):
                    if score >= CLASSES[label]["threshold"]:  # umbral por clase
                        out.append({"label": label, "score": round(score, 3), "phrase": str(phrase),  # frase del prompt (p. ej. "plate")
                                    "box": [round(box[0] + ox, 1), round(box[1] + oy, 1), round(box[2] + ox, 1), round(box[3] + oy, 1)]})
            return out

        found += run(image, names)
        thin = [n for n in names if CLASSES[n].get("thin")]
        for t in tiles(w, h) if thin else []:
            found += [d for d in run(image.crop(t), thin, t[0], t[1]) if not _cut_by_tile(d["box"], t, w, h)]
    return plausible(nms(found))


def _contained(inner: list[float], outer: list[float]) -> float:
    ix = max(0.0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    iy = max(0.0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    return ix * iy / max((inner[2] - inner[0]) * (inner[3] - inner[1]), 1e-6)


def plausible(dets: list[dict]) -> list[dict]:
    """Filtros de sentido común (prueba con salon-base-01, 07/11/2026): un "camino de mesa" con la misma caja que el
    mantel ES el mantel; una pieza de vajilla metida en la caja de una silla es parte de su respaldo (las varillas
    parecen cubiertos o copas)."""
    manteles = [d["box"] for d in dets if d["label"] == "mantel"]
    sillas = [d["box"] for d in dets if d["label"] == "silla"]
    out = []
    for d in dets:
        if d["label"] == "camino" and any(iou(d["box"], m) > 0.5 for m in manteles):
            continue
        if d["label"] in TABLEWARE and any(_contained(d["box"], s_) >= 0.8 for s_ in sillas):
            continue
        out.append(d)
    return out


# ---------- paso 2b: máscaras ----------
def _crop_box(box: list[float], w: int, h: int, margin: float = 0.12) -> tuple[int, int, int, int]:
    bw, bh = box[2] - box[0], box[3] - box[1]
    mx, my = max(16, bw * margin), max(16, bh * margin)
    return (max(0, int(box[0] - mx)), max(0, int(box[1] - my)), min(w, math.ceil(box[2] + mx)), min(h, math.ceil(box[3] + my)))


def pick_mask(masks: np.ndarray, scores: np.ndarray, box: list[float], offset: tuple[int, int] = (0, 0),
              most_complete: bool = False) -> np.ndarray:
    """Elige una de las 3 máscaras de SAM. Se descarta la que se sale de su caja (suele ser el fondo).
    `most_complete` (sillas y mesa, "complete" en vocabulary.json): la más grande entre las confiables, porque con una caja SAM a veces da solo una parte
    (el marco sin el cojín); para lo demás, la de mejor puntaje."""
    ox, oy = offset
    region = np.zeros(masks.shape[1:], bool)
    x0, y0, x1, y1 = _crop_box([box[0] - ox, box[1] - oy, box[2] - ox, box[3] - oy], masks.shape[2], masks.shape[1], margin=0.05)
    region[y0:y1, x0:x1] = True
    areas = masks.reshape(len(masks), -1).sum(axis=1)
    inside = [k for k in range(len(masks)) if areas[k] and (masks[k] & ~region).sum() <= 0.1 * areas[k]]
    ok = [k for k in inside if scores[k] >= scores.max() - 0.12] or inside or list(range(len(masks)))
    best = max(ok, key=lambda k: areas[k]) if most_complete else max(ok, key=lambda k: scores[k])
    return masks[best] & region


def segment(image: Image.Image, detections: list[dict]) -> list[np.ndarray]:
    """Paso 2b · SAM 2: una máscara booleana del tamaño de la foto por cada caja."""
    w, h = image.size
    if fake() or not detections:
        out = []
        for d in detections:
            m = np.zeros((h, w), bool)
            x0, y0, x1, y1 = (int(v) for v in d["box"])
            m[y0:y1, x0:x1] = True
            out.append(m)
        return out
    import torch

    masks: list[np.ndarray | None] = [None] * len(detections)
    crops_idx = [i for i, d in enumerate(detections) if CLASSES[d["label"]].get("crop")]
    whole = [i for i, d in enumerate(detections) if not CLASSES[d["label"]].get("crop") and not CLASSES[d["label"]]["stuff"]]
    stuff = [i for i, d in enumerate(detections) if CLASSES[d["label"]]["stuff"]]
    with loaded("segmenter") as (processor, model), torch.inference_mode():
        # objetos delgados: cada caja en su recorte (SAM lo lleva a 1024 px: una silla Chiavari gana resolución)
        for start in range(0, len(crops_idx), SAM_BATCH):
            batch = crops_idx[start:start + SAM_BATCH]
            crops = [_crop_box(detections[i]["box"], w, h) for i in batch]
            images = [image.crop(c) for c in crops]
            boxes = [[[detections[i]["box"][0] - c[0], detections[i]["box"][1] - c[1],
                       detections[i]["box"][2] - c[0], detections[i]["box"][3] - c[1]]] for i, c in zip(batch, crops)]
            inputs = processor(images=images, input_boxes=boxes, return_tensors="pt").to(model.device)
            outputs = model(**inputs, multimask_output=True)
            post = processor.post_process_masks(outputs.pred_masks.cpu(), inputs["original_sizes"])
            for j, (i, c) in enumerate(zip(batch, crops)):
                full = np.zeros((h, w), bool)
                full[c[1]:c[3], c[0]:c[2]] = pick_mask(post[j][0].numpy().astype(bool), outputs.iou_scores.cpu()[j, 0].numpy(),
                                                       detections[i]["box"], (c[0], c[1]),
                                                       most_complete=bool(CLASSES[detections[i]["label"]].get("complete")))
                masks[i] = full
        # demás objetos (mesa, vajilla…): pasadas sobre la foto completa, una máscara por caja. Solo las clases
        # "complete" piden las 3 máscaras (escalarlas a la foto completa cuesta: con 49 piezas de vajilla son segundos)
        for group, multi in (([i for i in whole if CLASSES[detections[i]["label"]].get("complete")], True),
                             ([i for i in whole if not CLASSES[detections[i]["label"]].get("complete")], False)):
            if not group:
                continue
            inputs = processor(images=image, input_boxes=[[detections[i]["box"] for i in group]], return_tensors="pt").to(model.device)
            outputs = model(**inputs, multimask_output=multi)
            post = processor.post_process_masks(outputs.pred_masks.cpu(), inputs["original_sizes"])[0]  # (n, 3 o 1, H, W)
            for k, i in enumerate(group):
                masks[i] = pick_mask(post[k].numpy().astype(bool), outputs.iou_scores.cpu()[0, k].numpy(), detections[i]["box"],
                                     most_complete=multi)
        # superficies: la foto completa, unión de las máscaras múltiples confiables dentro de su caja
        if stuff:
            inputs = processor(images=image, input_boxes=[[detections[i]["box"] for i in stuff]], return_tensors="pt").to(model.device)
            outputs = model(**inputs, multimask_output=True)
            all_masks = processor.post_process_masks(outputs.pred_masks.cpu(), inputs["original_sizes"])[0]  # (n, 3, H, W)
            scores = outputs.iou_scores.cpu()[0]  # (n, 3)
            for k, i in enumerate(stuff):
                good = scores[k] >= max(0.5, float(scores[k].max()) - 0.15)
                m = all_masks[k][good].any(dim=0).numpy()
                x0, y0, x1, y1 = _crop_box(detections[i]["box"], w, h, margin=0.02)
                clip = np.zeros((h, w), bool)
                clip[y0:y1, x0:x1] = True
                masks[i] = m & clip
    return [m if m is not None else np.zeros((h, w), bool) for m in masks]


# ---------- unión, limpieza y prioridad ----------
def normalized_depth(depth: np.ndarray) -> np.ndarray:
    """Profundidad relativa 0-1 (Depth Anything: mayor = más cerca)."""
    lo, hi = float(depth.min()), float(depth.max())
    return ((depth - lo) / (hi - lo)).astype(np.float32) if hi > lo else np.zeros_like(depth, np.float32)


def cleanup(mask: np.ndarray, close_px: int, fill_holes_pct: float, min_component_pct: float) -> np.ndarray:
    """Cierre morfológico, relleno de agujeros pequeños y fuera motas sueltas. Los porcentajes son del área de la foto."""
    from scipy import ndimage

    if not mask.any():
        return mask
    total = mask.size
    if close_px > 0:
        yy, xx = np.ogrid[-close_px:close_px + 1, -close_px:close_px + 1]
        mask = ndimage.binary_closing(mask, structure=(xx * xx + yy * yy) <= close_px * close_px)
    holes, n = ndimage.label(~mask)
    if n:
        sizes = ndimage.sum_labels(np.ones_like(mask), holes, index=np.arange(1, n + 1))
        border = set(np.unique(np.concatenate([holes[0], holes[-1], holes[:, 0], holes[:, -1]]))) - {0}
        small = [i + 1 for i, s in enumerate(sizes) if s < total * fill_holes_pct / 100 and i + 1 not in border]
        mask = mask | np.isin(holes, small)
    parts, n = ndimage.label(mask)
    if n:
        sizes = ndimage.sum_labels(mask, parts, index=np.arange(1, n + 1))
        mask = np.isin(parts, [i + 1 for i, s in enumerate(sizes) if s >= total * min_component_pct / 100])
    return mask


def compose(shape: tuple[int, int], detections: list[dict], masks: list[np.ndarray],
            depth: np.ndarray | None = None) -> tuple[np.ndarray, dict]:
    """Mapa de etiquetas (PNG de 8 bits con el id de cada clase; 0 = sin etiqueta) y resumen por clase.

    Superficies (piso, fondo, pista…): se pintan primero, por prioridad.
    Objetos (P-34, DEC 06/11/2026): donde se traslapan objetos distintos gana el más cercano a la cámara según la
    profundidad del paso 1 (mediana de cada objeto); si la diferencia es pequeña (uno encima de otro, como la vajilla
    sobre el mantel) decide la prioridad: vajilla > mantel > mesa > silla. Sin profundidad, solo la prioridad."""
    total = shape[0] * shape[1]
    labels = np.zeros(shape, np.uint8)
    unions: dict[str, np.ndarray] = {}
    for det, m in zip(detections, masks):
        det["area_pct"] = round(100 * float(m.sum()) / total, 2)
        unions[det["label"]] = unions.get(det["label"], np.zeros(shape, bool)) | m
    clean = {n: cleanup(u, CLASSES[n]["close_px"], CLASSES[n]["fill_holes_pct"], VOCAB["min_component_pct"]) for n, u in unions.items()}
    for name in sorted((n for n in clean if CLASSES[n]["stuff"]), key=lambda n: CLASSES[n]["priority"]):
        labels[clean[name]] = CLASSES[name]["id"]

    near = normalized_depth(depth) if depth is not None else None
    # cada objeto, con su silueta limpia; lo que la limpieza agregó a la clase cuenta como un objeto más de esa clase
    pieces: list[tuple[str, np.ndarray]] = []
    for name in (n for n in clean if not CLASSES[n]["stuff"]):
        own = [m & clean[name] for d, m in zip(detections, masks) if d["label"] == name]
        rest = clean[name] & ~np.logical_or.reduce(own) if own else clean[name]
        pieces += [(name, m) for m in own + [rest] if m.any()]
    win_prio = np.full(shape, -1, np.int16)
    win_depth = np.zeros(shape, np.float32)
    tol = VOCAB.get("depth_tolerance", 0.04)
    for name, m in pieces:
        prio = CLASSES[name]["priority"]
        d = float(np.median(near[m])) if near is not None else 0.0
        if near is None:
            take = m & (prio > win_prio)
        else:
            cur_d = win_depth[m]
            cur_p = win_prio[m]
            closer = d - cur_d > tol
            tie = np.abs(d - cur_d) <= tol
            take_local = (cur_p < 0) | closer | (tie & (prio > cur_p))
            take = np.zeros(shape, bool)
            take[m] = take_local
        labels[take] = CLASSES[name]["id"]
        win_prio[take] = prio
        win_depth[take] = d
    summary = {}
    for name in unions:
        dets = [d for d in detections if d["label"] == name]
        summary[name] = {"id": CLASSES[name]["id"], "color": CLASSES[name]["color"], "count": len(dets),
                         "max_score": max(d["score"] for d in dets), "area_pct": round(100 * float((labels == CLASSES[name]["id"]).sum()) / total, 2),
                         "protected": bool(CLASSES[name].get("protected"))}
    return labels, summary
