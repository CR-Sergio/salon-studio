"""Paso 4 del SRS §2.3 · Inpainting condicional (ControlNet Depth + IP-Adapter) y paso 5 (Upscaling 2K/4K).

- Vista previa (P-23): UNet de **SDXL-Lightning de 4 pasos**. Alta calidad: el UNet de **SDXL completo** con más pasos y
  luego Real-ESRGAN ×4 (4K) y su versión 2K.
- IP-Adapter con **una máscara por insumo** (cada región toma la textura de su insumo, sin mezclarse).
- Solo se repinta la silueta completa de lo que se reemplaza, ampliada unos pixeles (DEC 06/11/2026); "fondo" nunca se
  repinta fuera de esas siluetas.
- Revisión de calidad del Sprint 6 (DEC 06/11/2026, MrM):
  1. Sin alucinaciones: prompt negativo explícito (comida, bebida, flores, frutas, objetos extra) y vajilla/cristalería
     vacías; además el IP-Adapter ve solo el insumo recortado de su foto de muestra (texture.material).
  2. Material constante: el texto lleva el material y el color del catálogo y, tras componer, se mide el color de cada
     insumo opaco contra su muestra (bajo la misma luz); si se sale de la tolerancia, se corrige su tono ahí dentro.
  3. Forma nueva: dentro de lo que se reemplaza la profundidad se difumina (no amarra la silueta vieja); en piso,
     mesa, mantel y fondo queda firme.
  4. Mantel con caída: la zona es la cubierta MÁS la caída por los lados, calculada con la mesa y la profundidad.
  5. Luz uniforme: el preset también es una corrección fotométrica global (color.grade) de toda la foto.
  6. Bordes difuminados al componer.
- P-35 (Sprint 7): modo "agregar" — los centros de mesa se generan en la franja central de la cubierta.
- GTX 1660 (6 GB): carga por fases — textos → imagen de referencia → UNet — liberando VRAM entre fases, VAE fp16-fix y
  CPU offload del UNet. Con más VRAM (RunPod) el mismo código deja todo en la GPU.
"""
import hashlib
import json
import logging
import os
import time
from contextlib import contextmanager
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.pipeline import color, erase, fetch_image, jpeg, matting, metrics, place, put, setting, tableware
from app.pipeline import texture as tex
from app.pipeline.gpu import device, fake, free_vram, gpu_info
from app.pipeline.stages import CLASS_ID, LOCK, TABLEWARE_IDS

WORKING_LONG_SIDE = 1024
LEVELS = {  # P-23: Lightning para la vista previa; SDXL completo para la alta calidad
    "PREVIEW": {"steps": 4, "guidance": 1.5},
    "HIGH": {"steps": 24, "guidance": 5.0},
}
CONTROLNET_SCALE = 0.55
IP_ADAPTER_SCALE = 0.9
DILATE_PX = 6  # "silueta ampliada unos pixeles" (DEC 06/11/2026)
FEATHER_PX = 4  # costuras: rampa de mezcla dentro de la ampliación
INSERT_STRENGTH = float(os.environ.get("RENDER_INSERT_STRENGTH", "0.45"))  # cambio 4: denoise 0.3–0.5 sobre el recorte pegado
CONTROL_MODES = [1, 3]  # ControlNet Union ProMax: 1 = profundidad, 3 = canny (bordes)
BACKGROUND_PX = 3  # fuera de la silueta nueva + 3 px, la foto original (con la luz del preset)
SOFT_DEPTH_PX = 24  # profundidad difuminada dentro de lo que se reemplaza (forma nueva)
FIRM = {"mesa", "mantel", "piso", "pista", "escenario"}  # superficies: su geometría manda
ERASE = {"silla", "arco", "entrada", "carpa"}  # cambio 2: objetos cuya forma cambia; se borran antes de insertar
# DEC 07/11/2026: las sillas se GENERAN en su lugar (Sprint 7, ControlNet Depth); "recorte" (rechazado) queda para pruebas
CHAIR_MODE = os.environ.get("RENDER_CHAIR_MODE", "sprint7")
UNION = CHAIR_MODE == "recorte"  # ControlNet Union (bordes + profundidad) solo tiene sentido con el recorte pegado
ZOOM = os.environ.get("RENDER_ZOOM", "1") == "1"  # Fase 3a (MrM 07/11/2026): cada objeto en su recorte ampliado
ZOOM_SIDE = 1024
ZOOM_MARGIN = 0.15
IP_PLUS = os.environ.get("RENDER_IP_PLUS", "1") == "1"  # Fase 3a: IP-Adapter Plus (257 tokens por muestra, más detalle)
OPAQUE = {"silla", "mesa", "mantel", "pista", "escenario", "arco", "entrada", "carpa"}  # la cristalería deja ver lo de atrás
DRAPE_RATIO = 0.45  # caída del mantel: 45 % de la altura de la mesa (~35 cm en una mesa de 76 cm)
DRAPE_DEPTH_TOL = 0.02
STRIP = 0.3  # centro de mesa (P-35): franja de ±30 % del ancho de la cubierta alrededor de su eje
STRIP_TRIM = 0.12  # sin las puntas de la mesa
RING_OUT_PX, RING_IN_PX = 5, 2  # anillo alrededor de cada plato compuesto: sombras afuera, reflejos en el borde
RING_STRENGTH = 0.3
ZEST_STRENGTH = 0.9  # cambio 7: el mantel se genera casi completo desde su sombreado en gris
DETAIL_STRENGTH = 0.3  # ...y una pasada suave de detalle sobre la tela  # inpainting suave: integra sin redibujar el plato
COLOR_TOLERANCE = 12.0  # delta Lab (color.delta) entre el insumo en el render y su muestra bajo la misma luz
LIGHTING = {  # SRS §5 lighting_preset → descripción de la escena (además de color.grade)
    "WARM": "warm golden evening lighting, soft ambient glow",
    "AMBER": "amber candlelight, intimate romantic atmosphere",
    "RGB_PARTY": "colorful RGB party lighting, vibrant celebration",
    "NATURAL_DAY": "bright natural daylight, soft shadows",
}
CLASS_NOUN = {"mesa": "banquet table", "mantel": "tablecloth", "silla": "chairs", "vajilla": "tableware",
              "pista": "dance floor", "escenario": "stage", "arco": "decorative arch", "entrada": "entrance", "carpa": "tent", "piso": "floor"}
NEGATIVE = ("food, fruit, grapes, drinks, wine, juice, beer, liquid in glasses, ice, candles, people, hands, text, logo, "
            "watermark, clutter, extra objects, deformed, blurry, cartoon")
NEGATIVE_FLORAL = "flowers, petals, leaves, plants, bouquet, "  # se quita si el cliente eligió un arreglo floral
RENDER_KEYS = ("sdxl_base", "render_unet", "vae", "controlnet_depth", "controlnet_union", "ip_adapter", "embedder", "upscaler", "eraser")
log = logging.getLogger("ai-pipeline.render")
MODELS_VERSION = hashlib.sha256(json.dumps({k: LOCK[k]["revision"] for k in RENDER_KEYS}, sort_keys=True).encode()
                                + json.dumps([LEVELS, CONTROLNET_SCALE, IP_ADAPTER_SCALE, DILATE_PX, FEATHER_PX, SOFT_DEPTH_PX,
                                              DRAPE_RATIO, STRIP, COLOR_TOLERANCE, NEGATIVE, color.GRADES, RING_STRENGTH,
                                              tableware.COUNT_TOLERANCE, tableware.SCALE_TOLERANCE]).encode()).hexdigest()[:12]
Progress = Callable[[int], None] | None


def working_size(w: int, h: int) -> tuple[int, int]:
    """Lado largo 1024 y ambos lados múltiplos de 64 (lo que pide el UNet de SDXL)."""
    s = WORKING_LONG_SIDE / max(w, h)
    return max(64, round(w * s / 64) * 64), max(64, round(h * s / 64) * 64)


def _mask_img(mask: np.ndarray) -> Image.Image:
    return Image.fromarray(mask.astype(np.uint8) * 255)


def dilate(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0 or not mask.any():
        return mask
    return np.asarray(_mask_img(mask).filter(ImageFilter.MaxFilter(px * 2 + 1))) > 127


def erode(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0 or not mask.any():
        return mask
    return np.asarray(_mask_img(mask).filter(ImageFilter.MinFilter(px * 2 + 1))) > 127


def feather(region: np.ndarray, px: int = FEATHER_PX) -> np.ndarray:
    """Alfa de mezcla: 1 adentro, rampa suave hacia el borde de la región y 0 afuera (nada fuera de ella cambia)."""
    inner = erode(region, px)
    alpha = np.asarray(_mask_img(inner).filter(ImageFilter.GaussianBlur(px)), np.float32) / 255
    return np.where(region, np.maximum(alpha, inner * 1.0), 0.0).astype(np.float32)


def composite(base: Image.Image, generated: Image.Image, region: np.ndarray) -> Image.Image:
    """Fuera de la región cada pixel es el de `base` (la foto con la luz del preset); en el borde, mezcla difuminada."""
    alpha = feather(region)[..., None]
    out = np.asarray(base, np.float32) * (1 - alpha) + np.asarray(generated, np.float32) * alpha
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))


def plan(payload: dict, labels: np.ndarray) -> tuple[list[dict], list[dict]]:
    """Paso 3 · Embedding Match: qué insumo va en qué clase de la foto. Devuelve (asignaciones, avisos)."""
    present = {name: cid for name, cid in payload["photo"]["class_ids"].items() if (labels == cid).any()}
    assignments, warnings, taken = [], [], {}
    for item in payload["items"]:
        candidates = [c for c in item["candidates"] if c in present]
        if not candidates:
            warnings.append({"item_id": item["id"], "code": "NO_TARGET",
                             "message": f"En esta foto no hay dónde poner «{item['name']}»."})
            continue
        try:
            if item.get("patch_url"):
                img, hex_color = fetch_image(item["patch_url"]), item.get("color")
            else:
                img, hex_color, _ = tex.material(tex.fetch_texture(item["texture_url"]), item.get("category"))
        except Exception as exc:  # cualquier falla de la textura se reporta (nunca se inventa una)
            reason = str(exc) if isinstance(exc, tex.TextureError) else "la imagen no se pudo descargar"  # mensajes fijos
            if not isinstance(exc, tex.TextureError):
                status_code = getattr(getattr(exc, "response", None), "status_code", "")
                log.warning("Textura de %s: %s %s", item["id"], type(exc).__name__, status_code)  # sin URL: puede traer una firma
            warnings.append({"item_id": item["id"], "code": "TEXTURE_ERROR", "message": f"No se pudo leer la textura de «{item['name']}»: {reason}."})
            continue
        mode = item.get("mode", "REPLACE")
        emb = np.asarray(item["embedding"], np.float32) if item.get("embedding") else tex.embed_images([img])[0]
        target, scores = tex.match(emb, candidates)
        kind = tableware.item_kind(item["name"]) if target == "vajilla" or mode == "SET" else None
        slot = f"{target}+{mode}" + (f"+{kind}" if mode == "SET" else "")  # un centro de mesa no le quita su lugar al mantel
        if slot in taken:
            warnings.append({"item_id": item["id"], "code": "DUPLICATE_TARGET",
                             "message": f"«{item['name']}» y «{taken[slot]}» van en el mismo lugar ({target}); se usó «{taken[slot]}»."})
            continue
        taken[slot] = item["name"]
        assignments.append({"item_id": item["id"], "name": item["name"], "category": item.get("category"), "mode": mode,
                            "class": target, "class_id": present[target], "scores": scores, "patch": img,
                            "kind": kind,
                            "color": hex_color or _patch_color(img)})
    return assignments, warnings


def _patch_color(img: Image.Image) -> str:
    """Color del insumo sin el fondo gris neutro del recorte (tex.NEUTRAL): con él, la silla de roble salía #808080."""
    arr = np.asarray(img.convert("RGB"))
    fg = arr[np.abs(arr.astype(np.int16) - tex.NEUTRAL).max(-1) > 3]
    return color.dominant(fg if len(fg) >= 50 else arr)


# ---------- zonas: caída del mantel y franja del centro de mesa ----------
def drape(top: np.ndarray, labels: np.ndarray, depth: np.ndarray, ratio: float = DRAPE_RATIO) -> tuple[np.ndarray, np.ndarray]:
    """Caída del mantel por los lados visibles: debajo del borde inferior de la cubierta, columna por columna, una
    altura proporcional a la de la mesa (del borde al piso, medido con las patas). Solo donde lo de atrás está a la
    misma distancia o más lejos que el borde (lo que está más cerca, como una silla al frente, queda delante).
    Devuelve (máscara de la caída, profundidad de control: un plano vertical a la distancia del borde)."""
    h, w = top.shape
    out, plane = np.zeros_like(top), depth.copy()
    cols = np.nonzero(top.any(axis=0))[0]
    if len(cols) < 2:
        return out, plane
    rows = np.arange(h)[:, None]
    bottom = h - 1 - np.argmax(top[::-1, cols], axis=0)  # borde inferior de la cubierta en cada columna
    legs = (labels[:, cols] == CLASS_ID["mesa"]) & (rows > bottom[None, :])
    has = legs.any(axis=0)
    if has.sum() >= 2:
        floor = h - 1 - np.argmax(legs[::-1], axis=0)
        height = np.interp(cols, cols[has], (floor - bottom)[has].astype(float))
    else:  # sin patas visibles: la altura de una mesa es ~75 % del grosor aparente de su cubierta
        height = np.full(len(cols), 0.75 * float(np.median(top[:, cols].sum(axis=0))))
    length = np.round(ratio * height).astype(int)
    band = (rows <= bottom[None, :]) & (rows > bottom[None, :] - 5) & top[:, cols]
    edge = np.array([np.median(depth[band[:, i], c]) if band[:, i].any() else depth[bottom[i], c] for i, c in enumerate(cols)])
    zone = (rows > bottom[None, :]) & (rows <= (bottom + length)[None, :]) & (depth[:, cols] <= edge[None, :] + DRAPE_DEPTH_TOL)
    out[:, cols] = zone
    plane[:, cols] = np.where(zone, edge[None, :], depth[:, cols])
    return out, plane


def placement(surface: np.ndarray, strip: float = STRIP, trim: float = STRIP_TRIM) -> np.ndarray:
    """P-35 · Zona de colocación de los centros de mesa: franja central de la cubierta a lo largo de su eje largo,
    sin las puntas, más una elevación hacia arriba (el arreglo tiene altura) que no sale de la cubierta."""
    ys, xs = np.nonzero(surface)
    out = np.zeros_like(surface)
    if len(xs) < 50:
        return out
    pts = np.stack([xs, ys], 1).astype(np.float32)
    mean = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - mean, full_matrices=False)
    s, t = (pts - mean) @ vt[0], (pts - mean) @ vt[1]
    n = 40
    idx = np.clip(((s - s.min()) / max(float(s.max() - s.min()), 1e-6) * n).astype(int), 0, n - 1)
    keep = np.zeros(len(pts), bool)
    for b in range(int(n * trim), n - int(n * trim)):
        sel = idx == b
        if sel.any():
            tb = t[sel]
            keep[sel] = np.abs(tb - (tb.min() + tb.max()) / 2) <= strip * (tb.max() - tb.min()) / 2
    out[ys[keep], xs[keep]] = True
    if out.any():
        lift = max(1, int(np.median(out.sum(axis=0)[out.any(axis=0)]) * 0.6))
        up = out.copy()
        for k in range(1, lift + 1):
            up[:-k] |= out[k:]
        out = up & surface
    return out


def table_top(mask: np.ndarray) -> np.ndarray:
    """La cubierta como polígono convexo de lo que se ve de ella (una mesa rectangular en perspectiva es convexa):
    rellena lo que tapaban las sillas que se borraron."""
    from scipy.spatial import ConvexHull, QhullError

    ys, xs = np.nonzero(mask)
    if len(xs) < 10:
        return mask
    pts = np.stack([xs, ys], 1)
    try:
        hull = pts[ConvexHull(pts).vertices]
    except QhullError:
        return mask
    img = Image.new("L", (mask.shape[1], mask.shape[0]), 0)
    ImageDraw.Draw(img).polygon([tuple(map(float, p)) for p in hull], fill=255)
    return np.asarray(img) > 127


def smooth(mask: np.ndarray, px: int = 3) -> np.ndarray:
    """Borde liso: cierre y desenfoque con umbral (quita el serrucho columna por columna de la caída)."""
    if not mask.any():
        return mask
    closed = dilate(erode(dilate(mask, px), px), 0)
    return np.asarray(_mask_img(closed).filter(ImageFilter.GaussianBlur(px)), np.float32) / 255 > 0.5


def zest_init(base: Image.Image, region: np.ndarray, fall: np.ndarray | None, target_l: float | None = None) -> Image.Image:
    """Cambio 7 (ZeST, MIT): la tela parte del sombreado en gris de la escena, sin su color; en la caída, un degradado
    vertical desde el borde (más oscuro hacia abajo). El material lo pone el IP-Adapter con la muestra de tela."""
    arr = np.asarray(base, np.float32)
    lum = arr @ np.array([0.299, 0.587, 0.114], np.float32)
    if fall is not None and fall.any():
        rows = np.arange(lum.shape[0], dtype=np.float32)[:, None]
        cols = fall.any(axis=0)
        top = np.where(cols, np.argmax(fall, axis=0), 0).astype(np.float32)
        bottom = np.where(cols, fall.shape[0] - 1 - np.argmax(fall[::-1], axis=0), 1).astype(np.float32)
        t = np.clip((rows - top[None, :]) / np.maximum(bottom - top, 1)[None, :], 0, 1)
        edge = np.median(lum[region & ~fall]) if (region & ~fall).any() else 160.0
        lum = np.where(fall, edge * (0.85 - 0.3 * t), lum)
    if target_l is not None and region.any():  # el sombreado relativo se queda; el brillo es el de la tela del catálogo
        lum = np.where(region, lum * (target_l / max(float(np.median(lum[region])), 1.0)), lum)
    gray = np.repeat(lum[..., None], 3, axis=-1)
    return Image.fromarray(np.clip(np.where(region[..., None], gray, arr) + 0.5, 0, 255).astype(np.uint8))


FREE_MIN = 0.35  # cambio 8: fracción mínima libre de la franja central para poner un centro de mesa


def free_spot(zone: np.ndarray, insts: list[dict], vajilla: np.ndarray, depth: np.ndarray,
              keep: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """DEC 06/11/2026 (mesa montada, modo secundario): el centro de mesa va en la línea central, solo en el espacio
    LIBRE de vajilla; si no hay suficiente, no se pone (el render pide la foto vacía). Orden por profundidad: lo que
    está más cerca que el arreglo lo sigue tapando; lo de atrás queda detrás del arreglo."""
    from scipy import ndimage

    if not zone.any():
        return zone, keep
    pieces = np.logical_or.reduce([i["mask"] for i in insts] or [vajilla])
    free = zone & ~dilate(pieces, 4)
    if free.sum() < FREE_MIN * zone.sum():
        return np.zeros_like(zone), keep
    lab, n = ndimage.label(free)
    spot = lab == 1 + int(np.argmax(ndimage.sum(free, lab, range(1, n + 1))))
    d = float(np.median(depth[spot]))
    behind = np.logical_or.reduce([i["mask"] for i in insts if float(np.median(depth[i["mask"]])) < d - 0.01] or [zone & False])
    return spot, keep & ~(behind & dilate(spot, 2))


def regions(labels: np.ndarray, depth: np.ndarray, assignments: list[dict],
            insts: list[dict] = (), image: Image.Image | None = None) -> tuple[list[np.ndarray], np.ndarray, np.ndarray]:
    """Silueta de cada insumo, profundidad de control (difuminada donde cambia la forma, firme en superficies) y la
    vajilla que se conserva de la foto (va encima de todo: el mantel nunca borra la vajilla)."""
    sils, control = [], depth.copy()
    vajilla = np.isin(labels, TABLEWARE_IDS)
    replaced = {a["kind"] for a in assignments if a["class"] == "vajilla"}
    # con piezas detectadas se conserva solo la máscara de cada pieza no elegida (la etiqueta "vajilla" del mapa trae
    # bordes del mantel o la mesa viejos: dejaba un halo blanco alrededor de cubiertos y copas)
    keep = np.logical_or.reduce([i["mask"] for i in insts if i["kind"] not in replaced] or [vajilla & False]) if insts else vajilla.copy()
    if insts and image is not None and (replaced or any(a["category"] == "MANTELERIA_TEXTILES" for a in assignments)):
        keep &= ~tableware.see_through(image, labels, [CLASS_ID["mantel"], CLASS_ID["mesa"]], insts, tuple(replaced))
    for a in assignments:
        m = labels == a["class_id"]
        if a["mode"] == "SET":  # Vestir: el lugar puesto que calculó setting.places
            m = a["sil"]
        elif a["class"] == "vajilla":
            if a["kind"] == "plato" and insts:  # se compone por instancia (tableware.warp), no se difunde
                m = np.logical_or.reduce([tableware.ellipse_mask(labels.shape, p["ellipse"]) for p in tableware.plates(insts)] or [m & False])
            elif insts:
                m = np.logical_or.reduce([i["mask"] for i in insts if i["kind"] == a["kind"]] or [m & False])
        elif a["mode"] == "ADD":
            m, keep = free_spot(placement(table_top(m | vajilla)), insts, vajilla, depth, keep)  # la línea central de TODA la cubierta
        elif a["category"] == "MANTELERIA_TEXTILES" and a["class"] == "mantel":
            m = table_top(m | vajilla)  # cambio 7: la cubierta completa, también donde la tapaban las sillas viejas
            fall, control = drape(m, labels, control)
            a["drape"] = smooth(fall)  # cambio 7: borde de la caída suavizado (el dentado era aliasing de la máscara)
            m = m | a["drape"] | (vajilla & ~keep)  # bajo la vajilla que no se conserva también va mantel nuevo
        sils.append(m)
    for i, a in enumerate(assignments):  # lo que se agrega va encima de lo que se reemplaza
        if a["mode"] == "ADD":
            for j, b in enumerate(assignments):
                if b["mode"] not in ("ADD", "SET"):
                    sils[j] = sils[j] & ~sils[i]
    soft = np.asarray(Image.fromarray((depth * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(SOFT_DEPTH_PX)), np.float32) / 255
    for i, (a, s) in enumerate(zip(assignments, sils)):
        if a.get("placed"):  # cambio 3: la silueta NUEVA (del catálogo) con profundidad plana sobre la escena limpia
            sils[i] = np.logical_or.reduce([p["new"] for p in a["placed"]])
            for p in a["placed"]:
                control = np.where(p["new"], p["depth"], control)
        elif a["mode"] == "ADD" or a["class"] not in FIRM:
            control = np.where(dilate(s, DILATE_PX), soft, control)
    return sils, control, keep


# ---------- color del material ----------
def anchor(image: Image.Image, assignments: list[dict], sils: list[np.ndarray], lighting: str) -> tuple[Image.Image, list[dict]]:
    """Mide el color de cada insumo opaco contra su muestra bajo la misma luz; si se sale de la tolerancia, mueve el
    tono de esa región hacia el del catálogo (conserva sombras y textura: solo desplaza su promedio en Lab)."""
    lab = color.rgb_to_lab(np.asarray(image))
    checks, touched = [], np.zeros(lab.shape[:2], bool)
    for a, s in zip(assignments, sils):
        if a["mode"] in ("ADD", "SET") or a["class"] not in OPAQUE or s.sum() < 50:
            continue
        target = color.rgb_to_lab(color.grade(color.hex_rgb(a["color"])[None, None], lighting))[0, 0]
        before = np.median(lab[s], axis=0)
        d0 = color.delta(before, target)
        if d0 > COLOR_TOLERANCE:
            shift = (target - before) * np.array([0.5, 1.0, 1.0], np.float32)
            lab = lab + feather(s, 2)[..., None] * shift
            touched |= s
        after = np.median(lab[s], axis=0)
        checks.append({"item_id": a["item_id"], "class": a["class"], "lighting": lighting, "target": a["color"],
                       "delta_before": round(d0, 1), "delta": round(color.delta(after, target), 1),
                       "corrected": d0 > COLOR_TOLERANCE, "ok": color.delta(after, target) <= COLOR_TOLERANCE})
    if not touched.any():
        return image, checks
    return Image.fromarray(np.where(touched[..., None], color.lab_to_rgb(lab), np.asarray(image))), checks  # fuera, ni un pixel cambia


# ---------- prompt ----------
SET_TEXT = {"cubierto": "polished {words} cutlery, a fork and a knife lying flat on the tablecloth beside the plate",
            "servilleta": "a folded {words} cloth napkin with a metal napkin ring lying on the tablecloth",
            "copa": "one empty clear crystal wine glass with {words} rim standing on the tablecloth",
            "plato": "a {words} charger plate"}


def describe(a: dict) -> str:
    words, tone = tex.material_words(a["name"]), color.color_name(a["color"])
    if a["mode"] == "SET":
        return SET_TEXT[a["kind"]].format(words=words)
    if a["mode"] == "ADD":
        return f"low elegant {words} floral centerpiece arrangement along the center of the table"
    if a["class"] == "vajilla":
        return f"empty clean {words} plates and empty clear glasses, nothing inside"
    if a["class"] == "mantel":
        return f"plain smooth {words} {tone} tablecloth draping over the table edges with natural fabric folds"
    return f"{words} {CLASS_NOUN.get(a['class'], a['class'])}, {tone} color"


def prompts(assignments: list[dict], lighting: str) -> tuple[str, str]:
    positive = ", ".join(["professional photograph of an elegant event venue, accurate real materials"]
                         + [describe(a) for a in assignments] + [LIGHTING[lighting], "photorealistic, sharp focus"])
    floral = any(a["mode"] == "ADD" or a.get("category") == "DISENO_FLORAL" for a in assignments)
    return positive, ("" if floral else NEGATIVE_FLORAL) + NEGATIVE


# ---------- difusión (por fases, para caber en 6 GB) ----------
def _prompt_embeds(prompt: str, negative: str, cfg: bool):
    import torch
    from diffusers import StableDiffusionXLPipeline
    from transformers import CLIPTextModel, CLIPTextModelWithProjection, CLIPTokenizer

    m = LOCK["sdxl_base"]
    kw = dict(revision=m["revision"], torch_dtype=torch.float16, variant="fp16")
    te1 = CLIPTextModel.from_pretrained(m["repo"], subfolder="text_encoder", **kw).to(device())
    te2 = CLIPTextModelWithProjection.from_pretrained(m["repo"], subfolder="text_encoder_2", **kw).to(device())
    pipe = StableDiffusionXLPipeline(vae=None, text_encoder=te1, text_encoder_2=te2, unet=None, scheduler=None,
                                     tokenizer=CLIPTokenizer.from_pretrained(m["repo"], subfolder="tokenizer", revision=m["revision"]),
                                     tokenizer_2=CLIPTokenizer.from_pretrained(m["repo"], subfolder="tokenizer_2", revision=m["revision"]))
    try:
        with torch.inference_mode():
            return pipe.encode_prompt(prompt, negative_prompt=negative, device=device(), num_images_per_prompt=1,
                                      do_classifier_free_guidance=cfg)  # (embeds, neg, pooled, neg_pooled)
    finally:
        del pipe, te1, te2
        free_vram()


def _image_embeds(patches: list[Image.Image], cfg: bool):
    """Embeddings del IP-Adapter (CLIP ViT-H) de cada textura: (1, n_insumos, 1024); con CFG, [vacío, textura]."""
    import torch
    from transformers import CLIPImageProcessor, CLIPVisionModelWithProjection

    m = LOCK["ip_adapter"]
    enc = CLIPVisionModelWithProjection.from_pretrained(m["repo"], subfolder="models/image_encoder", revision=m["revision"],
                                                        torch_dtype=torch.float16).to(device())
    try:
        with torch.inference_mode():
            pixels = CLIPImageProcessor()(images=patches, return_tensors="pt").pixel_values.to(device(), torch.float16)
            if IP_PLUS:  # Plus: tokens de la penúltima capa; el "vacío" es la codificación de una imagen en ceros
                def hidden(px):
                    return enc(px, output_hidden_states=True).hidden_states[-2].unsqueeze(0)

                e = hidden(pixels)
                return torch.cat([hidden(torch.zeros_like(pixels)), e]) if cfg else e
            e = enc(pixels).image_embeds.unsqueeze(0)
            return torch.cat([torch.zeros_like(e), e]) if cfg else e
    finally:
        del enc
        free_vram()


def _unet(level: str):
    import torch
    from accelerate import init_empty_weights
    from diffusers import UNet2DConditionModel
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file

    base = LOCK["sdxl_base"]
    if level == "HIGH":  # P-23: SDXL completo
        return UNet2DConditionModel.from_pretrained(base["repo"], subfolder="unet", revision=base["revision"], variant="fp16",
                                                    torch_dtype=torch.float16)
    light = LOCK["render_unet"]
    with init_empty_weights():
        unet = UNet2DConditionModel.from_config(UNet2DConditionModel.load_config(base["repo"], subfolder="unet", revision=base["revision"]))
    unet.load_state_dict(load_file(hf_hub_download(light["repo"], light["files"][0], revision=light["revision"])), assign=True)
    return unet.to(torch.float16)


def gtx16_fix(gpu: dict) -> None:
    """GTX 16xx: los kernels optimizados de atención y las convoluciones fp16 de cuDNN dan NaN (imagen negra)."""
    import torch

    if "GTX 16" in (gpu.get("gpu") or ""):
        torch.backends.cuda.enable_flash_sdp(False)
        torch.backends.cuda.enable_mem_efficient_sdp(False)
        torch.backends.cuda.enable_math_sdp(True)
        torch.backends.cudnn.enabled = os.environ.get("RENDER_GTX16_CUDNN", "off") != "off"


@contextmanager
def _diffuser(level: str):
    """Carga el pipeline una vez y entrega run(...): la pasada principal y el anillo de los platos usan el mismo."""
    import torch
    import json as _json

    from diffusers import (AutoencoderKL, ControlNetModel, ControlNetUnionModel, EulerDiscreteScheduler,
                           StableDiffusionXLControlNetInpaintPipeline, StableDiffusionXLControlNetUnionInpaintPipeline)
    from diffusers.image_processor import IPAdapterMaskProcessor
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file

    cfg = LEVELS[level]
    base = LOCK["sdxl_base"]
    unet = _unet(level)
    if UNION:
        cn = LOCK["controlnet_union"]  # cambio 3: ControlNet Union SDXL ProMax (xinsir, Apache-2.0): profundidad + bordes
        conf = _json.loads(open(hf_hub_download(cn["repo"], cn["files"][0], revision=cn["revision"])).read())
        dtype = torch.get_default_dtype()
        torch.set_default_dtype(torch.float16)  # se construye directo en fp16 (2.5 GB): con init_empty_weights quedaba un buffer en "meta"
        try:
            controlnet = ControlNetUnionModel.from_config(conf)
        finally:
            torch.set_default_dtype(dtype)
        controlnet.load_state_dict(load_file(hf_hub_download(cn["repo"], cn["files"][1], revision=cn["revision"])))
    else:  # DEC 07/11/2026: ControlNet Depth, como en el Sprint 7
        cn = LOCK["controlnet_depth"]
        controlnet = ControlNetModel.from_pretrained(cn["repo"], revision=cn["revision"], variant="fp16", torch_dtype=torch.float16)
    vae = AutoencoderKL.from_pretrained(LOCK["vae"]["repo"], revision=LOCK["vae"]["revision"], torch_dtype=torch.float16)
    scheduler = EulerDiscreteScheduler.from_pretrained(base["repo"], subfolder="scheduler", revision=base["revision"],
                                                       **({"timestep_spacing": "trailing"} if level == "PREVIEW" else {}))
    pipe = (StableDiffusionXLControlNetUnionInpaintPipeline if UNION else StableDiffusionXLControlNetInpaintPipeline)(vae=vae, text_encoder=None, text_encoder_2=None, tokenizer=None, tokenizer_2=None,
                                                      unet=unet, controlnet=controlnet, scheduler=scheduler)
    ipa = LOCK["ip_adapter"]
    pipe.load_ip_adapter(ipa["repo"], subfolder="sdxl_models", weight_name="ip-adapter-plus_sdxl_vit-h.safetensors" if IP_PLUS else "ip-adapter_sdxl_vit-h.safetensors",
                         image_encoder_folder=None, revision=ipa["revision"])
    pipe.set_ip_adapter_scale(IP_ADAPTER_SCALE)
    gpu = gpu_info()
    gtx16_fix(gpu)
    free = gpu.get("vram_free_mb", 0)
    mode = "gpu" if free > 14000 else "model_offload" if free > 9000 else "sequential_offload"
    if mode == "gpu":
        pipe.to(device())
    elif mode == "model_offload":
        pipe.enable_model_cpu_offload()
    else:
        pipe.enable_sequential_cpu_offload()  # 6 GB: el UNet (4.9 GB) no cabe entero; se pasa por partes
        # ControlNet Union usa nn.MultiheadAttention, que el offload secuencial deja en "meta": va entero en la GPU (2.5 GB)
        from accelerate.hooks import remove_hook_from_module

        if UNION:
            remove_hook_from_module(pipe.controlnet, recurse=True)
        pipe.vae.enable_tiling()  # el decodificado a 1024 px no cabe junto al ControlNet

    def run(image, mask, control, embeds, ip_embeds, ip_masks, seed: int, strength: float = 1.0, progress: Progress = None):
        masks = IPAdapterMaskProcessor().preprocess(ip_masks, height=image.height, width=image.width)
        masks = [masks.reshape(1, masks.shape[0], masks.shape[2], masks.shape[3])]
        steps = cfg["steps"]

        n_steps = max(1, int(steps * strength))

        def on_step(_pipe, i, _t, kw):
            if progress:
                progress(10 + round(75 * (i + 1) / n_steps))
            if UNION and mode == "sequential_offload" and i + 1 >= n_steps:
                pipe.controlnet.to("cpu")  # libera 2.5 GB antes de decodificar con el VAE
                free_vram()
            return kw

        if UNION and mode == "sequential_offload":
            pipe.controlnet.to(device())
        extra = {"control_mode": CONTROL_MODES} if UNION else {}
        control = control if UNION else control[0]  # Depth: solo la profundidad

        embeds_, neg, pooled, neg_pooled = embeds
        with torch.inference_mode():
            return pipe(prompt_embeds=embeds_, negative_prompt_embeds=neg, pooled_prompt_embeds=pooled, negative_pooled_prompt_embeds=neg_pooled,
                        image=image, mask_image=mask, control_image=control, ip_adapter_image_embeds=[ip_embeds], **extra,
                        cross_attention_kwargs={"ip_adapter_masks": masks}, num_inference_steps=steps, guidance_scale=cfg["guidance"],
                        strength=strength, controlnet_conditioning_scale=CONTROLNET_SCALE, height=image.height, width=image.width,
                        generator=torch.Generator("cpu").manual_seed(seed), callback_on_step_end=on_step).images[0].resize(image.size)

    try:
        yield run, mode
    finally:
        del pipe, unet, controlnet, vae
        free_vram()


def _fake_inpaint(image: Image.Image, assignments: list[dict], sils: list[np.ndarray], lighting: str) -> Image.Image:
    """Modelos falsos: cada región se llena con el color de su insumo bajo la luz del preset (determinista)."""
    out = np.asarray(image).copy()
    for a, r in zip(assignments, sils):
        out[dilate(r, DILATE_PX)] = color.grade(color.hex_rgb(a["color"])[None, None], lighting)[0, 0]
    return Image.fromarray(out)


def compose_plates(image: Image.Image, sample: Image.Image, plate_list: list[dict], lighting: str) -> Image.Image:
    """Cada plato de la foto, cubierto por la muestra del catálogo llevada a su elipse (tamaño y posición reales)."""
    src = tableware.sample_ellipse(sample)
    lit = Image.fromarray(color.grade(np.asarray(sample.convert("RGB")), lighting))
    out = np.asarray(image, np.float32).copy()
    for p in plate_list:
        rgb, alpha = tableware.warp(lit, src, p["ellipse"], image.size)
        alpha = alpha * ~p["occluded"] if "occluded" in p else alpha  # Vestir: la silla de adelante tapa el plato
        out = out * (1 - alpha[..., None]) + rgb.astype(np.float32) * alpha[..., None]
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))


def _crop_box(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    mx, my = int((x1 - x0) * ZOOM_MARGIN) + 8, int((y1 - y0) * ZOOM_MARGIN) + 8
    return max(0, x0 - mx), max(0, y0 - my), min(mask.shape[1], x1 + mx), min(mask.shape[0], y1 + my)


def zoomed(run, base: Image.Image, region: np.ndarray, objects: list[np.ndarray], control: list[Image.Image], embeds, ip_embeds,
           ip_regions: list[np.ndarray], seed: int, strength: float = 1.0) -> Image.Image:
    """Fase 3a (MrM 07/11/2026): cada objeto (una silla, la cubierta, un lugar puesto) en su propio recorte ampliado a
    ~ZOOM_SIDE px y devuelto a su lugar con borde suave; fuera de `region` nada cambia. Lo que no cae en ningún objeto
    va en un recorte más. Sin ZOOM, una pasada sobre la foto entera (Sprint 7)."""
    if not ZOOM:
        return composite(base, run(base, _mask_img(region), control, embeds, ip_embeds, [_mask_img(r) for r in ip_regions], seed,
                                   strength=strength), region)
    parts = [p for p in (region & dilate(o, DILATE_PX) for o in sorted(objects, key=lambda o: np.nonzero(o)[0].mean())) if p.sum() >= 50]
    rest = region & ~np.logical_or.reduce(parts or [region & False])
    parts += [rest] if rest.sum() >= 50 else []
    out = base
    for k, part in enumerate(parts):  # de lo más lejano (arriba) a lo más cercano
        x0, y0, x1, y1 = _crop_box(part)
        f = ZOOM_SIDE / max(x1 - x0, y1 - y0)
        size = (max(64, round((x1 - x0) * f / 8) * 8), max(64, round((y1 - y0) * f / 8) * 8))

        def cut(img: Image.Image) -> Image.Image:
            return img.crop((x0, y0, x1, y1)).resize(size, Image.Resampling.LANCZOS)

        def cut_mask(m: np.ndarray) -> Image.Image:
            return _mask_img(m[y0:y1, x0:x1]).resize(size, Image.Resampling.NEAREST)

        gen = run(cut(out), cut_mask(part), [cut(c) for c in control], embeds, ip_embeds, [cut_mask(r & part) for r in ip_regions],
                  seed + k, strength=strength)
        full = np.asarray(out).copy()
        full[y0:y1, x0:x1] = np.asarray(gen.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS))
        out = composite(out, Image.fromarray(full), part)
    return out


def paint(image: Image.Image, depth: np.ndarray, assignments: list[dict], sils: list[np.ndarray], control: np.ndarray,
          lighting: str, seed: int, level: str = "PREVIEW", progress: Progress = None, keep: np.ndarray | None = None,
          plate_list: list[dict] = (), original: Image.Image | None = None,
          glass_alpha: np.ndarray | None = None, objects: list[np.ndarray] = ()) -> tuple[Image.Image, str, list[dict]]:
    """Paso 4: la foto con la luz del preset; lo que se reemplaza, pintado con su insumo y compuesto con bordes
    difuminados; los platos, compuestos por instancia con un anillo suave de sombras; la vajilla que no se eligió,
    encima tal cual; y el color del material verificado. Devuelve (imagen, modo de memoria, verificaciones de color)."""
    graded = Image.fromarray(color.grade(np.asarray(image), lighting))  # 5. luz uniforme en toda la escena (foto limpia)
    kept = color.grade(np.asarray(original if original is not None else image), lighting)  # la vajilla que se conserva, de la foto
    plate_item = next((a for a in assignments if a.get("kind") == "plato"), None) if plate_list else None
    compose = INSERT_STRENGTH < 1  # cambio 4: se pega el recorte real y la difusión solo armoniza
    inserted = [bool(a.get("placed")) and compose for a in assignments]
    cloth = next((a for a in assignments if a.get("drape") is not None), None)  # cambio 7: el mantel va en su propia pasada
    diffused = [a is not plate_item and not ins and a["mode"] != "SET" and (fake() or a is not cloth) for a, ins in zip(assignments, inserted)]
    staged = [a["mode"] == "SET" and a is not plate_item for a in assignments]  # Vestir: después del mantel, encima de él
    keep = np.zeros(sils[0].shape, bool) if keep is None else keep
    ga = (np.zeros(keep.shape, np.float32) if glass_alpha is None else glass_alpha)[..., None]

    def on_top(img) -> Image.Image:
        """Lo que se conserva, encima: piezas opacas tal cual y copas con su alfa (cambio 6: se ve lo nuevo a través)."""
        out = np.where(keep[..., None], kept, np.asarray(img)).astype(np.float32)
        return Image.fromarray(np.clip(out * (1 - ga) + kept * ga + 0.5, 0, 255).astype(np.uint8))
    # Cambio 1 (reporte de fidelidad): lo que se conserva (copas, cubiertos, servilletas) no entra al inpainting ni al
    # anillo de los platos; se compone al final, entero
    protect = dilate(keep | (ga[..., 0] > 0), 2)
    def region(a, s):  # cambio 3: lo que se inserta usa la unión de la silueta vieja y la nueva
        return np.logical_or.reduce([p["insert"] for p in a["placed"]]) if a.get("placed") else dilate(s, DILATE_PX)

    paint_regions = [region(a, s) if d else np.zeros_like(s) for a, s, d in zip(assignments, sils, diffused)]  # debajo de las piezas también: se tapan al final
    insert_regions = [region(a, s) if ins else np.zeros_like(s) for a, s, ins in zip(assignments, sils, inserted)]
    union = np.logical_or.reduce(paint_regions)
    insert_union = np.logical_or.reduce(insert_regions)
    set_regions = [dilate(s, 2) & ~protect if st else np.zeros_like(s) for s, st in zip(sils, staged)]
    set_union = np.logical_or.reduce(set_regions)
    rings = np.zeros(union.shape, bool)
    for p in plate_list if plate_item is not None else ():
        e = tableware.ellipse_mask(union.shape, p["ellipse"])
        rings |= dilate(e, RING_OUT_PX) & ~erode(e, RING_IN_PX)
    rings &= ~protect & ~np.logical_or.reduce([p["occluded"] for p in plate_list if "occluded" in p] or [rings & False])
    # ...y el fondo (de la foto limpia) vuelve FUERA de la silueta nueva (borde suave): el follaje o el pasto nunca se regeneran
    new_area = feather(dilate(np.logical_or.reduce(sils), BACKGROUND_PX), BACKGROUND_PX)[..., None]

    def background(img: Image.Image) -> Image.Image:
        out = np.asarray(graded, np.float32) * (1 - new_area) + np.asarray(img, np.float32) * new_area
        return on_top(np.clip(out + 0.5, 0, 255).astype(np.uint8))

    def paste(img: Image.Image) -> Image.Image:
        """Cambio 4: el recorte real del catálogo en perspectiva, de lo más lejano a lo más cercano."""
        out = np.asarray(img, np.float32).copy()
        for a, ins in zip(assignments, inserted):
            for p in a.get("placed") or () if ins else ():
                lit = color.grade(np.clip(p["rgb"], 0, 255).astype(np.uint8), lighting).astype(np.float32)
                out = out * (1 - p["alpha"][..., None]) + lit * p["alpha"][..., None]
        return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))

    def assemble(generated: Image.Image, base: Image.Image | None = None) -> Image.Image:
        out = base if base is not None else (composite(graded, generated, union) if union.any() else graded)
        if any(inserted):
            out = paste(out)
        if plate_item is not None:
            out = compose_plates(out, plate_item["patch"], plate_list, lighting)
        return on_top(out)  # la vajilla que se conserva, encima

    if fake():
        final, mode = assemble(_fake_inpaint(graded, [a for a, d, st in zip(assignments, diffused, staged) if d or st],
                                             [s for s, d, st in zip(sils, diffused, staged) if d or st], lighting)), "fake"
    else:
        cfg = LEVELS[level]["guidance"] > 1
        positive, negative = prompts(assignments, lighting)
        embeds = _prompt_embeds(positive, negative, cfg)
        if progress:
            progress(5)
        ip_embeds = _image_embeds([a["patch"] for a in assignments], cfg)
        depth_img = Image.fromarray(np.stack([(np.clip(control, 0, 1) * 255).astype(np.uint8)] * 3, axis=-1))
        # bordes: la escena limpia con los artículos nuevos ya puestos (sus bordes guían la forma, cambio 3)
        guide = paste(graded) if any(a.get("placed") for a in assignments) else graded
        edge = place.edges(np.asarray(guide))
        edge &= ~np.logical_or.reduce([r for a, r in zip(assignments, paint_regions) if not a.get("placed")] or [edge & False])  # sin bordes de lo viejo que se regenera
        edge_img = Image.fromarray(np.stack([edge.astype(np.uint8) * 255] * 3, axis=-1))
        ctrl = [depth_img, edge_img]
        with _diffuser(level) as (run, mode):
            base = zoomed(run, graded, union, list(objects), ctrl, embeds, ip_embeds, paint_regions, seed) if union.any() else graded
            generated = base
            if cloth is not None:  # cambio 7: material de la muestra sobre el sombreado; luego detalle; borde liso
                ci = assignments.index(cloth)
                c_region = dilate(sils[ci], DILATE_PX)  # también debajo de copas y piezas: van encima al final
                target = color.grade(color.hex_rgb(cloth["color"])[None, None], lighting)[0, 0].astype(np.float32)
                c_regs = [c_region if j == ci else np.zeros_like(c_region) for j in range(len(assignments))]
                tela = zoomed(run, zest_init(base, sils[ci], cloth["drape"], float(target @ np.array([0.299, 0.587, 0.114]))), c_region,
                              [c_region], ctrl, embeds, ip_embeds, c_regs, seed, strength=ZEST_STRENGTH)
                base = composite(base, tela, c_region)
                base = zoomed(run, base, c_region, [c_region], ctrl, embeds, ip_embeds, c_regs, seed + 1, strength=DETAIL_STRENGTH)
            if set_union.any():  # Vestir: cubiertos, servilletas y copas, cada lugar en su recorte, sobre el mantel nuevo
                base = zoomed(run, base, set_union, list(objects), ctrl, embeds, ip_embeds, set_regions, seed + 2)
            final = assemble(generated, base)
            if insert_union.any():  # cambio 4: armonizar (luz, bordes y sombra) sin reinventar el artículo
                soft = run(final, _mask_img(insert_union), ctrl, embeds, ip_embeds, [_mask_img(r) for r in insert_regions], seed,
                           strength=INSERT_STRENGTH)
                final = composite(final, soft, insert_union)
                final = on_top(final)
            if rings.any():  # anillo suave: sombras y reflejos del plato nuevo sobre el mantel, sin redibujarlo
                # sin textura en el anillo: con la del plato, el IP-Adapter "alargaba" el plato (borde doble, +20 % de área)
                ring_masks = [_mask_img(np.zeros_like(rings)) for _ in assignments]
                soft = run(final, _mask_img(rings), ctrl, embeds, ip_embeds, ring_masks, seed, strength=RING_STRENGTH)
                final = composite(final, soft, rings)
                final = on_top(final)
    # el color de cada material se mide y corrige solo en él: ni los platos compuestos ni lo que se conserva
    covered = keep | (ga[..., 0] > 0)
    for p in plate_list if plate_item is not None else ():
        covered |= tableware.ellipse_mask(covered.shape, p["ellipse"])
    final, checks = anchor(background(final), assignments, [s_ & ~covered for s_ in sils], lighting)
    return final, mode, checks


def vestir(assignments: list[dict], labels: np.ndarray, depth: np.ndarray, chairs: list[np.ndarray]) -> list[dict]:
    """Modo Vestir (mode SET): la silueta de cada pieza = sus lugares puestos (setting.places) sobre la mesa más grande;
    devuelve los platos base como elipses para compose_plates (vacío si no hay piezas que colocar)."""
    from scipy import ndimage

    sets = [a for a in assignments if a["mode"] == "SET"]
    if not sets:
        return []
    lab, n = ndimage.label(np.isin(labels, [CLASS_ID["mantel"], CLASS_ID["mesa"]]))
    # shortcut: una sola mesa (la más grande) por foto; para varias, un lugar por silla en la mesa más cercana a cada silla
    table = table_top(lab == 1 + int(np.argmax(ndimage.sum(lab > 0, lab, range(1, n + 1))))) if n else labels < 0
    spots = setting.places(table, chairs, depth)
    for p in spots:
        p["plato"] = tableware.ellipse_mask(labels.shape, p["plate"]) & ~p["occluded"]
    for a in sets:
        a["sil"] = np.logical_or.reduce([p[a["kind"]] for p in spots] or [labels < 0])
        a["places"] = [np.logical_or.reduce([p[k] for k in ("plato", "cubierto", "servilleta", "copa")]) for p in spots]
    return [{"ellipse": p["plate"], "occluded": p["occluded"]} for p in spots] if any(a["kind"] == "plato" for a in sets) else []


def places_of(assignments: list[dict]) -> list[np.ndarray]:
    return next((a["places"] for a in assignments if a.get("places")), [])


def render(payload: dict, progress: Progress = None) -> dict:
    """RENDER_PREVIEW y RENDER_HIGH. La alta calidad sube además la versión 4K (Real-ESRGAN x4) y la 2K."""
    t0 = time.perf_counter()
    level = payload.get("level", "PREVIEW")
    photo = fetch_image(payload["photo"]["source_url"])
    size = working_size(*photo.size)
    image = photo.resize(size, Image.Resampling.LANCZOS)
    labels = np.asarray(fetch_image(payload["photo"]["segmentation_url"]).convert("L").resize(size, Image.Resampling.NEAREST))
    assignments, warnings = plan(payload, labels)
    if not assignments:
        raise ValueError("Ningún insumo se pudo representar: " + " ".join(w["message"] for w in warnings))
    depth = np.asarray(fetch_image(payload["photo"]["depth_url"]).convert("L").resize(size, Image.Resampling.BILINEAR), np.float32) / 255
    insts = tableware.instances(image) if np.isin(labels, TABLEWARE_IDS).any() else []
    before = tableware.plates(insts)
    # cambio 2: borrar lo que se reemplaza (con su sombra) y volver a medir la profundidad sobre la foto limpia
    # CHAIR_MODE="sprint7" (bake-off, DEC 06/11/2026): las sillas se generan con SDXL dentro de su silueta como en el
    # Sprint 7 (sin borrar ni pegar el recorte, que MrM rechazó); las demás protecciones siguen iguales
    erase_cls = ERASE - ({"silla"} if CHAIR_MODE == "sprint7" else set())
    erase_mask = np.logical_or.reduce([dilate(labels == a["class_id"], erase.ERASE_PX) for a in assignments
                                       if a["mode"] == "REPLACE" and a["class"] in erase_cls] or [labels < 0])
    if any(a["mode"] == "ADD" and a.get("category") == "DISENO_FLORAL" for a in assignments):  # Reestilizar: el centro nuevo reemplaza al existente
        erase_mask |= dilate(labels == CLASS_ID["centro"], erase.ERASE_PX)
    clean, clean_depth = erase.clean(image, erase_mask)
    for a in assignments:  # cambio 3: cada instancia vieja recibe el artículo del catálogo en perspectiva
        if a["mode"] == "REPLACE" and a["class"] in erase_cls and clean_depth is not None:
            a["placed"] = place.place_all(image, a["patch"], a["class"], labels, depth, clean_depth)
    depth = depth if clean_depth is None else clean_depth
    chairs = place.instances(image, "silla", labels) if (labels == CLASS_ID["silla"]).any() else []
    plate_list = vestir(assignments, labels, depth, chairs) or before
    sils, control, keep = regions(labels, depth, assignments, insts, image)
    # cambio 6: si cambia lo que está detrás de las copas (plato o mantel), van con matting; si falla, enteras con aviso
    replaced = {a.get("kind") for a in assignments if a["class"] == "vajilla"}
    behind = "plato" in replaced or any(a["category"] == "MANTELERIA_TEXTILES" for a in assignments)
    glasses = [i["mask"] for i in insts if i["kind"] == "copa" and "copa" not in replaced] if behind else []
    glass_alpha, glass_ok = matting.alphas(image, glasses)
    for m, ok in zip(glasses, glass_ok):
        if ok:
            keep &= ~m
    glass_alpha = glass_alpha * np.logical_or.reduce([m for m, ok in zip(glasses, glass_ok) if ok] or [keep & False])
    if glasses and not all(glass_ok):
        warnings.append({"item_id": None, "code": "GLASS_FALLBACK",
                         "message": f"Cristalería original en {len(glass_ok) - sum(glass_ok)} copa(s): el plato o el mantel detrás puede no coincidir."})
    for a, s in zip(assignments, sils):
        if a["mode"] == "ADD" and not s.any():
            warnings.append({"item_id": a["item_id"], "code": "NO_SPACE",
                             "message": f"Esta foto no tiene espacio libre en el centro de la mesa para «{a['name']}»: sube una foto de la mesa vacía."})
        if a["class"] == "vajilla" and not s.any():
            warnings.append({"item_id": a["item_id"], "code": "NO_TARGET",
                             "message": f"No se encontraron piezas de ese tipo en la vajilla de esta foto para «{a['name']}»."})
    t1 = time.perf_counter()
    final, mode, checks = paint(clean, depth, assignments, sils, control, payload["lighting_preset"], int(payload["seed"]), level,
                                progress, keep, plate_list, original=image, glass_alpha=glass_alpha, objects=chairs + places_of(assignments))
    tableware_check = tableware.verify(before, tableware.plates(tableware.instances(final))) if before else None
    # cambio 5: métricas por objeto (verificación principal); color y conteo de platos quedan como extra
    object_checks, objects_good = {}, True
    for a in assignments:
        if a.get("placed"):
            rep_ = metrics.objects(final, a["class"], a["placed"], a["patch"])
            object_checks[a["item_id"]] = rep_
            if not metrics.objects_ok(rep_, a["placed"]):
                objects_good = False
                warnings.append({"item_id": a["item_id"], "code": "OBJECT_MISMATCH",
                                 "message": f"Algunas piezas de «{a['name']}» no se parecen lo suficiente a su foto del catálogo o salieron cortadas; revisa el render."})
    touched = erase_mask | np.logical_or.reduce([dilate(s, DILATE_PX) for s in sils]) | np.logical_or.reduce(
        [p["insert"] for a in assignments for p in a.get("placed") or ()] or [erase_mask & False])
    background_check = metrics.background(final, color.grade(np.asarray(image), payload["lighting_preset"]), touched)
    if not background_check["ok"]:
        warnings.append({"item_id": None, "code": "BACKGROUND_CHANGED", "message": "El fondo del render cambió más de lo esperado fuera de lo que se eligió."})
    cloth_a = next((a for a in assignments if a.get("drape") is not None), None)
    texture_check = (metrics.texture(final, sils[assignments.index(cloth_a)] & ~dilate(np.isin(labels, TABLEWARE_IDS) | keep, 4), cloth_a["patch"])
                     if cloth_a else None)  # solo tela: sin platos, copas ni piezas encima
    if tableware_check and not tableware_check["ok"]:
        warnings.append({"item_id": None, "code": "TABLEWARE_MISMATCH",
                         "message": (f"La vajilla del render no coincide con la foto ({tableware_check['plates_after']} platos de "
                                     f"{tableware_check['plates_before']}, escala {tableware_check['scale']}). Revísalo antes de adjuntarlo.")})
    for c in checks:
        if not c["ok"]:
            name = next(a["name"] for a in assignments if a["item_id"] == c["item_id"])
            warnings.append({"item_id": c["item_id"], "code": "COLOR_MISMATCH",
                             "message": f"El color de «{name}» en el render no coincide del todo con su muestra; revisa la foto de textura."})
    t2 = time.perf_counter()
    out = {"width": size[0], "height": size[1]}
    if level == "HIGH":  # paso 5 (SRS §2.3): Upscaling 2K/4K
        from app.pipeline import upscale

        if progress:
            progress(88)
        big = upscale.x4(final)
        two_k = big.resize((big.width // 2, big.height // 2), Image.Resampling.LANCZOS)
        put(payload["upload_4k_url"], jpeg(big), "image/jpeg")
        put(payload["upload_url"], jpeg(two_k), "image/jpeg")
        out = {"width": two_k.width, "height": two_k.height, "width_4k": big.width, "height_4k": big.height}
    else:
        put(payload["upload_url"], jpeg(final), "image/jpeg")
    t3 = time.perf_counter()
    if progress:
        progress(100)
    return {**out, "level": level, "memory_mode": mode, "models_version": MODELS_VERSION,
            "assignments": [{**{k: v for k, v in a.items() if k not in ("patch", "placed", "drape", "sil", "places")}, "instances": len(a.get("placed") or [])}
                            for a in assignments], "warnings": warnings,
            "color_checks": checks, "tableware_check": tableware_check, "erased_pct": round(100 * float(erase_mask.mean()), 2),
            "glasses_matted": int(sum(glass_ok)), "glasses_kept": int(len(glass_ok) - sum(glass_ok)),
            "object_checks": object_checks, "background_check": background_check, "texture_check": texture_check,
            "checks_ok": objects_good and background_check["ok"] and all(c["ok"] for c in checks)
                         and (tableware_check is None or tableware_check["ok"]), "repainted_pct": round(100 * float(np.logical_or.reduce([dilate(s, DILATE_PX) for s in sils]).mean()), 2),
            "prepare_ms": round((t1 - t0) * 1000), "diffusion_ms": round((t2 - t1) * 1000), "upscale_ms": round((t3 - t2) * 1000),
            "gpu": gpu_info().get("gpu")}


def embed_item(payload: dict) -> dict:
    """EMBED_ITEM (P-27): al dar de alta una textura en el catálogo → solo el insumo (recortado), su color y su embedding."""
    img, hex_color, how = tex.material(tex.fetch_texture(payload["texture_url"]), payload.get("category"))
    put(payload["patch_upload_url"], jpeg(img), "image/jpeg")
    return {"embedding": [round(float(v), 6) for v in tex.embed_images([img])[0]], "texture_url": payload["texture_url"],
            "color": hex_color, "patch_mode": how}
