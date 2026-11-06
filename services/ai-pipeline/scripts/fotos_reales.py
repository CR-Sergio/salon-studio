"""Corre el pre-proceso (SRS §2.3 pasos 1 y 2) sobre las fotos reales de datos/fotos-reales/ y deja un reporte visual.

DEC 06/11/2026. Las fotos son de un cliente: datos/ no se sube a git. Se corre dentro del contenedor con GPU:

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 ai-pipeline \
        python -m scripts.fotos_reales --nombre despues

Estructura (datos/README.md):
    datos/fotos-reales/<zona>/<foto>.jpg                 zona = mesas | pista | entrada | jardin
    datos/fotos-reales/<zona>/etiquetas/<foto>/<clase>.png   opcional: máscara hecha a mano (blanco = la clase)
    datos/reportes/<nombre>/index.html                    foto + profundidad + máscaras + IoU por clase
"""
import argparse
import base64
import html
import io
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from app.pipeline import normalized, overlay, stages
from app.pipeline.gpu import gpu_info

ZONES = {"mesas": "MESAS", "pista": "PISTA", "entrada": "ENTRADA", "jardin": "JARDIN"}
EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_LONG_SIDE = 4096  # igual que core-api (app/images.py)


def load(path: Path) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img.thumbnail((MAX_LONG_SIDE, MAX_LONG_SIDE), Image.Resampling.LANCZOS)
    return img


def iou_by_class(labels: np.ndarray, label_dir: Path) -> dict[str, float]:
    """IoU por clase contra las máscaras hechas a mano (se escalan al tamaño de la foto)."""
    out = {}
    for f in sorted(label_dir.glob("*.png")):
        name = f.stem
        if name not in stages.CLASS_ID:
            continue
        truth = np.asarray(Image.open(f).convert("L").resize(labels.shape[::-1], Image.Resampling.NEAREST)) > 127
        pred = labels == stages.CLASS_ID[name]
        union = (truth | pred).sum()
        out[name] = round(float((truth & pred).sum() / union), 3) if union else 1.0
    return out


def data_uri(img: Image.Image, fmt: str = "JPEG", side: int = 900) -> str:
    img = img.copy()
    img.thumbnail((side, side))
    buf = io.BytesIO()
    img.save(buf, fmt, quality=85)
    return f"data:image/{fmt.lower()};base64,{base64.b64encode(buf.getvalue()).decode()}"


def class_mask_image(image: Image.Image, labels: np.ndarray, name: str) -> Image.Image:
    """La foto apagada con una sola clase encendida en su color (como el interruptor de A09)."""
    base = np.asarray(image, dtype=np.float32) * 0.35
    m = labels == stages.CLASS_ID[name]
    base[m] = np.asarray(image, dtype=np.float32)[m] * 0.45 + np.array(stages.CLASSES[name]["color"]) * 0.55
    return Image.fromarray(base.astype(np.uint8))


def run(root: Path, name: str) -> Path:
    report = root / "reportes" / name
    report.mkdir(parents=True, exist_ok=True)
    rows, results = [], {}
    for zone_dir in sorted((root / "fotos-reales").iterdir()):
        zone = ZONES.get(zone_dir.name)
        if not zone:
            continue
        for path in sorted(p for p in zone_dir.iterdir() if p.suffix.lower() in EXTS):
            image = load(path)
            w, h = image.size
            names = stages.zone_classes(zone)
            t0 = time.perf_counter()
            depth = stages.depth(image)
            t1 = time.perf_counter()
            dets = stages.detect(image, names)
            masks = stages.segment(image, dets)
            labels, classes = stages.compose((h, w), dets, masks, depth)
            t2 = time.perf_counter()
            label_dir = zone_dir / "etiquetas" / path.stem
            ious = iou_by_class(labels, label_dir) if label_dir.is_dir() else {}
            stem = f"{zone_dir.name}-{path.stem}"
            Image.fromarray(labels).save(report / f"{stem}.segmentation.png")
            small = image.copy()
            small.thumbnail((1024, 1024))
            small_labels = np.asarray(Image.fromarray(labels).resize(small.size, Image.Resampling.NEAREST))
            ov = overlay(small, small_labels)
            ov.save(report / f"{stem}.overlay.jpg", quality=88)
            depth_img = Image.fromarray((normalized(depth) * 255).astype(np.uint8))
            results[stem] = {"zone": zone, "size": [w, h], "depth_ms": round((t1 - t0) * 1000), "segmentation_ms": round((t2 - t1) * 1000),
                             "classes": classes, "detections": dets, "iou": ious}
            legend = "".join(
                f'<span class="chip" style="background:rgb{tuple(c["color"])}">{html.escape(n)} · {round(c["max_score"] * 100)}% · '
                f'{c["count"]} · {c["area_pct"]}%{" · protegida" if c["protected"] else ""}</span>' for n, c in classes.items())
            per_class = "".join(f'<figure><img src="{data_uri(class_mask_image(small, small_labels, n), side=360)}"><figcaption>{html.escape(n)}</figcaption></figure>'
                                for n in classes)
            iou_html = ("<table><tr><th>Clase</th><th>IoU</th></tr>" + "".join(f"<tr><td>{n}</td><td>{v:.3f}</td></tr>" for n, v in ious.items())
                        + "</table>") if ious else "<p>Sin máscaras hechas a mano: IoU pendiente.</p>"
            rows.append(f"""<section><h2>{html.escape(stem)} · {zone} · {w}×{h}</h2>
<p>Buscado: {", ".join(names)} · profundidad {results[stem]["depth_ms"]} ms · segmentación {results[stem]["segmentation_ms"]} ms</p>
<div class="row"><figure><img src="{data_uri(image)}"><figcaption>Foto</figcaption></figure>
<figure><img src="{data_uri(depth_img, "PNG")}"><figcaption>Profundidad</figcaption></figure>
<figure><img src="{data_uri(ov)}"><figcaption>Máscaras</figcaption></figure></div>
<p>{legend}</p><div class="row small">{per_class}</div>{iou_html}</section>""")
            print(f"{stem}: {len(dets)} detecciones, {results[stem]['segmentation_ms']} ms, IoU {ious or 'pendiente'}")
    gpu = gpu_info().get("gpu")
    (report / "resultado.json").write_text(json.dumps({"gpu": gpu, "vocabulary_version": stages.VOCAB_VERSION, "fotos": results}, indent=1, ensure_ascii=False))
    (report / "index.html").write_text(f"""<!DOCTYPE html><html lang="es"><meta charset="utf-8"><title>Reporte {html.escape(name)}</title>
<style>body{{font-family:sans-serif;margin:24px;color:#1A1C1B}}.row{{display:flex;gap:12px;flex-wrap:wrap}}figure{{margin:0}}
img{{max-height:520px;border-radius:8px}}.small img{{max-height:240px}}.chip{{display:inline-block;padding:2px 8px;margin:2px;border-radius:12px;color:#fff;font-size:13px}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:4px 8px}}</style>
<h1>Pre-proceso con fotos reales · {html.escape(name)}</h1><p>GPU: {html.escape(str(gpu))} · vocabulario {stages.VOCAB_VERSION}</p>{"".join(rows)}</html>""", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--datos", default="/datos", type=Path)
    parser.add_argument("--nombre", default=time.strftime("%Y%m%d-%H%M"))
    print("Reporte:", run(parser.parse_args().datos, parser.parse_args().nombre) / "index.html")
