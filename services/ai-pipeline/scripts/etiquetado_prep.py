"""Fase 2-B del diagnóstico: preanotación para corregir a mano en Label Studio + máscaras automáticas del render D.

    python -m scripts.etiquetado_prep        # en el contenedor (Grounding DINO + SAM 2 + Depth Anything V2)

Fotos: las 24 del render (manifest: render=si) + hasta EXTRA_HARD casos difíciles de mesas. Todas al tamaño de trabajo del
pipeline (render.working_size, lado largo 1024), para que lo corregido sea comparable con lo automático.
Salida en datos/dataset-salones/etiquetado/:
  imagenes/<id>.jpg                      lo que se etiqueta y lo que entra al render
  auto/<id>_labels.png, <id>_depth.png   máscaras automáticas del producto (paso 1 y 2 del SRS §2.3), entrada del render D
  auto/<id>_insts.npz                    instancias por clase (para medir IoU por instancia)
  tareas_labelstudio.json                preanotación (BrushLabels, RLE) de silla, mesa, mantel, vajilla, centro y piso
"""
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline import normalized, render, stages

ROOT = Path("/datos/dataset-salones")
OUT = ROOT / "etiquetado"
EXTRA_HARD = 8
LABELS = {"silla": ["silla"], "mesa": ["mesa"], "mantel": ["mantel", "camino"], "vajilla": ["vajilla", "copa", "cubierteria", "servilleta"],
          "centro": ["centro"], "piso": ["piso"]}  # clase a corregir → clases del vocabulario que la forman


def pick() -> list[dict]:
    rows = [r for r in csv.DictReader((ROOT / "manifest.csv").open(encoding="utf-8")) if r["nivel"] == "eval_curado"]
    chosen = [r for r in rows if r["render"] == "si"]
    hard = [r for r in rows if r["render"] != "si" and r["dificil"] and r["seccion"] in ("mesas_montadas", "mesas_base")]
    seen, extra = set(), []
    for r in sorted(hard, key=lambda r: r["id"]):  # un caso por tipo de dificultad primero, luego el resto
        if r["dificil"] not in seen and len(extra) < EXTRA_HARD:
            extra.append(r)
            seen.add(r["dificil"])
    extra += [r for r in hard if r not in extra][:EXTRA_HARD - len(extra)]
    return chosen + extra


def to_rle(mask: np.ndarray) -> list[int]:
    from label_studio_sdk.converter.brush import mask2rle

    return mask2rle((mask * 255).astype(np.uint8))


def main() -> None:
    for d in ("imagenes", "auto"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    names = stages.zone_classes("MESAS")
    tasks, index = [], []
    for r in pick():
        src = ROOT / "eval_curado" / r["seccion"] / f"{r['id']}.jpg"
        photo = Image.open(src).convert("RGB")
        image = photo.resize(render.working_size(*photo.size), Image.Resampling.LANCZOS)
        image.save(OUT / "imagenes" / f"{r['id']}.jpg", quality=95)
        depth = stages.depth(image)
        dets = stages.detect(image, names)
        masks = stages.segment(image, dets)
        labels, _ = stages.compose((image.height, image.width), dets, masks, depth)
        Image.fromarray(labels).save(OUT / "auto" / f"{r['id']}_labels.png")
        Image.fromarray((normalized(depth) * 255).astype(np.uint8)).save(OUT / "auto" / f"{r['id']}_depth.png")
        result, inst = [], {}
        for name, parts in LABELS.items():
            ids = [stages.CLASS_ID[p] for p in parts]
            visible = np.isin(labels, ids)  # lo que el producto le asignó a la clase (sin traslapes)
            per = [m & visible for d, m in zip(dets, masks) if d["label"] in parts]
            per = [m for m in per if m.sum() >= 30] or ([visible] if visible.any() else [])
            if name in ("piso", "mantel", "mesa"):  # superficies: una sola región por clase
                per = [visible] if visible.any() else []
            inst[name] = np.stack(per) if per else np.zeros((0, *labels.shape), bool)
            for m in per:
                result.append({"from_name": "tag", "to_name": "image", "type": "brushlabels", "original_width": image.width,
                               "original_height": image.height, "image_rotation": 0,
                               "value": {"format": "rle", "rle": to_rle(m), "brushlabels": [name]}})
        np.savez_compressed(OUT / "auto" / f"{r['id']}_insts.npz", **inst)
        tasks.append({"data": {"image": f"/data/local-files/?d=etiquetado/imagenes/{r['id']}.jpg", "id_foto": r["id"],
                               "seccion": r["seccion"], "dificil": r["dificil"], "render": r["render"]},
                      "predictions": [{"model_version": "auto-grounding-dino-sam2", "result": result}]})
        index.append({"id": r["id"], "seccion": r["seccion"], "render": r["render"] == "si", "modo": r["modo_render"], "dificil": r["dificil"],
                      "w": image.width, "h": image.height})
        print(r["id"], r["seccion"], len(result), "regiones", flush=True)
    (OUT / "tareas_labelstudio.json").write_text(json.dumps(tasks), encoding="utf-8")
    (OUT / "indice.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print("fotos:", len(tasks))


if __name__ == "__main__":
    main()
