"""Cuánto frena el bot al render (MrM 14/11/2026): el MISMO render en vista previa (misma foto, insumos, luz y semilla)
1 vez de calentamiento + 3 sin carga + 3 con 5 conversaciones simultáneas del bot en CPU. Un solo proceso: los modelos
se cargan una vez y no cuentan.

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 ai-pipeline \
        python -m scripts.medir_bot_render --foto mesas/prueba-mesas.jpg --insumos insumos-prueba.json

Coordinación con la carga (que corre en el host): antes del render 4 escribe "cargar" en /datos/reportes/carga/estado y
espera a que exista /datos/reportes/carga/lista; al terminar el render 6 escribe "parar". Resultado en
/datos/reportes/carga/render_con_bot.json.
"""
import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline import normalized, render, stages
from app.pipeline import texture as tex
from scripts.fotos_reales import ZONES, load

SEED, LIGHT = 1234, "WARM"


def setup(root: Path, foto: str, insumos: str) -> dict:
    photo = load(root / "fotos-reales" / foto)
    depth = stages.depth(photo)
    dets = stages.detect(photo, stages.zone_classes(ZONES[foto.split("/")[0]]))
    labels, classes = stages.compose((photo.height, photo.width), dets, stages.segment(photo, dets), depth)
    files = {"raw": photo, "seg": Image.fromarray(labels), "depth": Image.fromarray((normalized(depth) * 255).astype(np.uint8))}
    items = json.loads((root / insumos).read_text(encoding="utf-8"))
    for it in items:
        p, hex_color, _ = tex.material(tex.fetch_texture(it.pop("texture_url")), it["category"])
        files[f"patch-{it['id']}"] = p
        it.update(patch_url=f"patch-{it['id']}", color=hex_color)
    render.fetch_image = lambda url: files[url].convert("RGB")
    render.put = lambda url, data, ct: None
    return {"render_id": "medicion", "seed": SEED, "lighting_preset": LIGHT, "level": "PREVIEW", "upload_url": "out",
            "upload_4k_url": "out4k", "items": items,
            "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth",
                      "class_ids": {n: c["id"] for n, c in classes.items() if not c["protected"]}}}


def one(payload: dict) -> dict:
    t0 = time.perf_counter()
    result = render.render(payload)
    return {"total_s": round(time.perf_counter() - t0, 1), "difusion_s": round(result["diffusion_ms"] / 1000, 1)}


def main(root: Path, foto: str, insumos: str) -> None:
    out = root / "reportes" / "carga"
    out.mkdir(parents=True, exist_ok=True)
    for f in ("estado", "lista"):
        (out / f).unlink(missing_ok=True)
    payload = setup(root, foto, insumos)
    print("calentamiento", one(payload), flush=True)
    base = []
    for i in range(3):
        base.append(one(payload))
        print("sin carga", i + 1, base[-1], flush=True)
    (out / "estado").write_text("cargar")
    while not (out / "lista").exists():  # el host arranca las 5 conversaciones y avisa
        time.sleep(1)
    loaded = []
    for i in range(3):
        loaded.append(one(payload))
        print("con carga", i + 1, loaded[-1], flush=True)
    (out / "estado").write_text("parar")
    med = lambda rows, k: statistics.median(r[k] for r in rows)  # noqa: E731
    report = {"sin_carga": base, "con_carga": loaded,
              "mediana_total_s": {"sin": med(base, "total_s"), "con": med(loaded, "total_s")},
              "mediana_difusion_s": {"sin": med(base, "difusion_s"), "con": med(loaded, "difusion_s")}}
    report["frenado_pct"] = round(100 * (report["mediana_total_s"]["con"] / report["mediana_total_s"]["sin"] - 1), 1)
    (out / "render_con_bot.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--datos", default="/datos", type=Path)
    p.add_argument("--foto", required=True)
    p.add_argument("--insumos", required=True)
    a = p.parse_args()
    main(a.datos, a.foto, a.insumos)
