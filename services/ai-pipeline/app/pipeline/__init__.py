"""Trabajos del pipeline (mismo código en LOCAL y en el worker de RunPod).

- PREPROCESS (Sprint 5, SRS §2.3 pasos 1 y 2): baja la foto por URL firmada, calcula profundidad y máscaras, y sube
  los resultados a las URLs firmadas que manda core-api. El pipeline no conoce el almacenamiento ni la base.
- TEST: inferencia pequeña para el botón "Probar conexión" del panel.
- BENCHMARK: corre n veces lo que ya existe y da p50/p95. Mientras no exista el render (Sprint 6) mide el
  pre-proceso y lo dice: nunca se reporta la meta de render < 4 s como medida sin un render real.
- RENDER_*: Sprint 6.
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
COLORS = {"mesa": (233, 196, 106), "piso": (42, 157, 143), "silla": (231, 111, 81), "pista": (138, 99, 210), "arco": (244, 162, 97)}


def run_job(kind: str, payload: dict) -> dict:
    if kind == "PREPROCESS":
        return preprocess(payload)
    if kind == "TEST":
        return test(payload)
    if kind == "BENCHMARK":
        return benchmark(payload)
    raise NotImplementedError(f"{kind}: el render llega en la Fase 2 · Sprint 6")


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


def label_map(shape: tuple[int, int], detections: list[dict], masks: list[np.ndarray]) -> np.ndarray:
    """Un PNG de 8 bits: cada pixel trae la clase (0 fondo, 1 mesa, 2 piso, 3 silla, 4 pista, 5 arco).
    Las máscaras grandes se pintan primero para que una silla quede encima del piso."""
    out = np.zeros(shape, np.uint8)
    for det, m in sorted(zip(detections, masks), key=lambda p: -int(p[1].sum())):
        out[m] = stages.CLASS_ID[det["label"]]
    return out


def overlay(image: Image.Image, labels: np.ndarray) -> Image.Image:
    base = np.asarray(image, dtype=np.float32)
    tint = base.copy()
    for name, cid in stages.CLASS_ID.items():
        tint[labels == cid] = COLORS[name]
    return Image.fromarray((base * 0.45 + tint * 0.55).astype(np.uint8))


def preprocess(payload: dict) -> dict:
    image = fetch_image(payload["source_url"])
    w, h = image.size
    t0 = time.perf_counter()
    d = stages.depth(image)  # paso 1; su modelo se libera antes del paso 2
    t1 = time.perf_counter()
    detections = stages.detect(image)
    masks = stages.segment(image, detections)
    t2 = time.perf_counter()
    labels = label_map((h, w), detections, masks)
    for det, m in zip(detections, masks):
        det["area_pct"] = round(100 * float(m.mean()), 2)

    up = payload["uploads"]
    put(up["depth"], png(depth_png16(d)), "image/png")
    put(up["depth_preview"], png(thumb(Image.fromarray((normalized(d) * 255).astype(np.uint8)))), "image/png")
    put(up["segmentation"], png(Image.fromarray(labels)), "image/png")
    small = thumb(image)  # el overlay es solo para ver: se pinta sobre la miniatura
    put(up["overlay"], jpeg(overlay(small, np.asarray(Image.fromarray(labels).resize(small.size, Image.Resampling.NEAREST)))), "image/jpeg")
    t3 = time.perf_counter()
    return {"width": w, "height": h, "detections": detections, "classes": stages.CLASS_ID,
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
    n, target = int(payload.get("n", 50)), int(payload.get("target_ms", 4000))
    image = Image.new("RGB", (1024, 768), (140, 120, 100))
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        stages.depth(image)
        stages.segment(image, stages.detect(image))
        times.append(round((time.perf_counter() - t0) * 1000))
    return {"stage": "PREPROCESS", "render_available": False, "n": n, "times_ms": times,
            "p50_ms": percentile(times, 50), "p95_ms": percentile(times, 95), "target_ms": target,
            "meets_target": None,  # la meta < 4 s es del render (Sprint 6): no se marca con otra etapa
            **gpu_info()}
