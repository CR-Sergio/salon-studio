"""Trabajos del pipeline (mismo código en LOCAL y en el worker de RunPod).

- PREPROCESS (Sprint 5, SRS §2.3 pasos 1 y 2): baja la foto por URL firmada, calcula profundidad y máscaras, y sube
  los resultados a las URLs firmadas que manda core-api. El pipeline no conoce el almacenamiento ni la base.
- TEST: inferencia pequeña para el botón "Probar conexión" del panel.
- BENCHMARK: n renders de vista previa y su p50/p95 contra la meta de < 4 s (Plan Fase 2 §3).
- EMBED_ITEM (Sprint 6, P-27): textura de un insumo → parche + embedding (render.embed_item).
- RENDER_PREVIEW (Sprint 6, SRS §2.3 pasos 3 y 4) y RENDER_HIGH (Sprint 7, + paso 5 Upscaling 2K/4K): render.render.
  `progress(pct)` (opcional) avisa el avance; el worker lo reporta a core-api para la barra de A05.
"""
import io
import math
import time

import httpx
import numpy as np
from PIL import Image

from app.pipeline import stages
from app.pipeline.gpu import gpu_info

Image.MAX_IMAGE_PIXELS = 50_000_000  # las fotos ya vienen normalizadas por core-api; esto frena imágenes bomba
MAX_DOWNLOAD = 30 * 2**20
PREVIEW_LONG_SIDE = 1024


def run_job(kind: str, payload: dict, progress=None) -> dict:
    if kind == "PREPROCESS":
        return preprocess(payload)
    if kind == "TEST":
        return test(payload)
    if kind == "BENCHMARK":
        return benchmark(payload)
    if kind in ("RENDER_PREVIEW", "RENDER_HIGH", "EMBED_ITEM"):
        from app.pipeline import render  # import tardío: diffusers solo se carga cuando se usa

        if kind == "EMBED_ITEM":
            return render.embed_item(payload)
        return render.render({**payload, "level": "HIGH" if kind == "RENDER_HIGH" else "PREVIEW"}, progress)
    raise NotImplementedError(f"{kind}: tipo de trabajo desconocido")


# ---------- E/S por URLs firmadas ----------
def fetch_image(url: str) -> Image.Image:
    with httpx.stream("GET", url, timeout=60) as r:
        r.raise_for_status()
        data = bytearray()
        for chunk in r.iter_bytes():
            data += chunk
            if len(data) > MAX_DOWNLOAD:
                raise ValueError("La foto pesa más de lo permitido")
    return Image.open(io.BytesIO(bytes(data))).convert("RGB")


def put(url: str, data: bytes, content_type: str) -> None:
    httpx.put(url, content=data, headers={"Content-Type": content_type}, timeout=60).raise_for_status()


def png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")  # sin optimize: en 12 MP tarda segundos y casi no reduce
    return buf.getvalue()


def jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def thumb(img: Image.Image) -> Image.Image:
    img = img.copy()
    img.thumbnail((PREVIEW_LONG_SIDE, PREVIEW_LONG_SIDE))
    return img


# ---------- salidas ----------
def normalized(d: np.ndarray) -> np.ndarray:
    lo, hi = float(d.min()), float(d.max())
    return (d - lo) / (hi - lo) if hi > lo else np.zeros_like(d)


def depth_png16(d: np.ndarray) -> Image.Image:
    """Z-buffer en PNG de 16 bits (Plan Fase 2, Sprint 5), normalizado al rango completo."""
    return Image.fromarray((normalized(d) * 65535).astype(np.uint16))


def overlay(image: Image.Image, labels: np.ndarray) -> Image.Image:
    """Vista rápida de todas las clases con su color (A09 dibuja la leyenda y cada clase por separado con el mapa)."""
    base = np.asarray(image, dtype=np.float32)
    tint = base.copy()
    for c in stages.CLASSES.values():
        tint[labels == c["id"]] = c["color"]
    return Image.fromarray((base * 0.45 + tint * 0.55).astype(np.uint8))


def preprocess(payload: dict) -> dict:
    image = fetch_image(payload["source_url"])
    w, h = image.size
    names = stages.zone_classes(payload.get("area_type"), payload.get("disabled_classes"))
    t0 = time.perf_counter()
    d = stages.depth(image)  # paso 1; su modelo se libera antes del paso 2
    t1 = time.perf_counter()
    detections = stages.detect(image, names)
    masks = stages.segment(image, detections)
    labels, classes = stages.compose((h, w), detections, masks, d)
    t2 = time.perf_counter()

    up = payload["uploads"]
    put(up["depth"], png(depth_png16(d)), "image/png")
    put(up["depth_preview"], png(thumb(Image.fromarray((normalized(d) * 255).astype(np.uint8)))), "image/png")
    put(up["segmentation"], png(Image.fromarray(labels)), "image/png")
    small = thumb(image)  # el overlay es solo para ver: se pinta sobre la miniatura
    put(up["overlay"], jpeg(overlay(small, np.asarray(Image.fromarray(labels).resize(small.size, Image.Resampling.NEAREST)))), "image/jpeg")
    t3 = time.perf_counter()
    return {"width": w, "height": h, "zone": payload.get("area_type"), "searched": names,
            "disabled": payload.get("disabled_classes") or [], "detections": detections, "classes": classes,
            "protected": stages.PROTECTED, "vocabulary_version": stages.VOCAB_VERSION,
            "depth_ms": round((t1 - t0) * 1000), "segmentation_ms": round((t2 - t1) * 1000),
            "outputs_ms": round((t3 - t2) * 1000), "gpu": gpu_info().get("gpu")}


def test(payload: dict) -> dict:
    """Prueba de conexión: profundidad sobre una imagen chica sintética."""
    t0 = time.perf_counter()
    out = stages.depth(Image.new("RGB", (256, 256), (128, 110, 90)))
    assert out.shape == (256, 256)
    return {**gpu_info(), "inference_ms": round((time.perf_counter() - t0) * 1000),
            "credentials_version": payload.get("credentials_version")}


def percentile(values: list[int], p: float) -> int:
    """Rango más cercano, igual que core-api (routers/ai_admin.percentile)."""
    s = sorted(values)
    return s[max(0, math.ceil(p / 100 * len(s)) - 1)] if s else 0


def benchmark(payload: dict) -> dict:
    """Plan Fase 2 §3: n renders de vista previa (pasos 3 y 4, SDXL-Lightning) sobre una escena sintética y su p95 contra
    la meta de < 4 s. Mide el render completo en el proveedor, sin descargas (texturas y máscaras ya en memoria)."""
    from app.pipeline import render

    n, target = int(payload.get("n", 50)), int(payload.get("target_ms", 4000))
    image = Image.new("RGB", (768, 1024), (150, 140, 120))
    labels = np.zeros((1024, 768), np.uint8)
    labels[600:900, 100:300] = stages.CLASS_ID["silla"]
    labels[500:650, 250:700] = stages.CLASS_ID["mantel"]
    depth = np.tile(np.linspace(0, 1, 1024, dtype=np.float32)[:, None], (1, 768))
    assignments = [{"item_id": "benchmark-silla", "name": "silla roble", "class": "silla", "class_id": stages.CLASS_ID["silla"],
                    "mode": "REPLACE", "category": "SILLERIA_MOBILIARIO", "color": "#785028", "patch": Image.new("RGB", (512, 512), (120, 80, 40))},
                   {"item_id": "benchmark-mantel", "name": "mantel terracota", "class": "mantel", "class_id": stages.CLASS_ID["mantel"],
                    "mode": "REPLACE", "category": "MANTELERIA_TEXTILES", "color": "#b43c28", "patch": Image.new("RGB", (512, 512), (180, 60, 40))}]
    sils, control, _ = render.regions(labels, depth, assignments)
    times, mode = [], None
    for i in range(n):
        t0 = time.perf_counter()
        _, mode, _ = render.paint(image, depth, assignments, sils, control, "WARM", seed=i)
        times.append(round((time.perf_counter() - t0) * 1000))
    p95 = percentile(times, 95)
    return {"stage": "RENDER_PREVIEW", "render_available": True, "n": n, "times_ms": times, "memory_mode": mode,
            "p50_ms": percentile(times, 50), "p95_ms": p95, "target_ms": target, "meets_target": p95 < target, **gpu_info()}
