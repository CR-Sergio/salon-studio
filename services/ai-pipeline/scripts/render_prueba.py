"""Prueba del render de vista previa (Sprint 6) con una foto real de datos/fotos-reales/, sin pasar por core-api.

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 ai-pipeline \
        python -m scripts.render_prueba --foto mesas/prueba-mesas.jpg --insumos insumos.json --veces 2

`insumos.json` (en datos/): [{"id", "name", "candidates": [...], "texture_url"}]. Deja en datos/reportes/renders/ el
render, la comparación antes/después y los tiempos de cada corrida.
"""
import argparse
import io
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline import normalized, render, stages
from scripts.fotos_reales import ZONES, load


def main(root: Path, foto: str, insumos: str, veces: int, luz: str) -> None:
    out_dir = root / "reportes" / "renders"
    out_dir.mkdir(parents=True, exist_ok=True)
    photo = load(root / "fotos-reales" / foto)
    zone = ZONES[foto.split("/")[0]]
    # pasos 1 y 2 igual que el pre-proceso (para tener profundidad y máscaras de esta foto)
    depth = stages.depth(photo)
    names = stages.zone_classes(zone)
    dets = stages.detect(photo, names)
    labels, classes = stages.compose((photo.height, photo.width), dets, stages.segment(photo, dets), depth)
    files = {"raw": photo, "seg": Image.fromarray(labels), "depth": Image.fromarray((normalized(depth) * 255).astype(np.uint8))}
    uploads = {}
    render.fetch_image = lambda url: files[url].convert("RGB")
    render.put = lambda url, data, ct: uploads.__setitem__(url, data)
    items = json.loads((root / insumos).read_text(encoding="utf-8"))
    payload = {"render_id": "prueba", "seed": 1234, "lighting_preset": luz, "upload_url": "out", "items": items,
               "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth",
                         "class_ids": {n: c["id"] for n, c in classes.items() if not c["protected"]}}}
    stem = Path(foto).stem
    runs = []
    for i in range(veces):
        t0 = time.perf_counter()
        result = render.render(payload)
        result["total_ms"] = round((time.perf_counter() - t0) * 1000)
        runs.append(result)
        print(f"corrida {i + 1}: total {result['total_ms']} ms · difusión {result['diffusion_ms']} ms · modo {result['memory_mode']} · "
              f"asignado {[(a['name'], a['class']) for a in result['assignments']]} · avisos {[w['code'] for w in result['warnings']]}")
    final = Image.open(io.BytesIO(uploads["out"]))
    final.save(out_dir / f"{stem}-{luz.lower()}.jpg", quality=92)
    before = photo.resize(final.size)
    pair = Image.new("RGB", (final.width * 2 + 16, final.height), (255, 255, 255))
    pair.paste(before, (0, 0))
    pair.paste(final, (final.width + 16, 0))
    pair.save(out_dir / f"{stem}-{luz.lower()}-antes-despues.jpg", quality=90)
    (out_dir / f"{stem}-{luz.lower()}.json").write_text(json.dumps(runs, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--datos", default="/datos", type=Path)
    p.add_argument("--foto", required=True)
    p.add_argument("--insumos", required=True)
    p.add_argument("--veces", type=int, default=1)
    p.add_argument("--luz", default="WARM")
    a = p.parse_args()
    main(a.datos, a.foto, a.insumos, a.veces, a.luz)
