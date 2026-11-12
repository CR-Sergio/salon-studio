"""Set de evaluación FIJO (paso 0 de docs/INVESTIGACION_METODOS_EDICION.md; MrM 11/11/2026).

    python -m scripts.eval_fijo preparar    # imágenes de trabajo + máscaras automáticas de las fotos nuevas del set
    python -m scripts.eval_fijo referencia  # máscara de referencia de la mesa elegida: caja y clics (ref_clics.json) + SAM 2

datos/dataset-salones/eval_fijo/: set.json (id, modo, grupo salon | fuera_de_alcance), imagenes/, auto/, ref/<id>.png y
ref_hoja_*.jpg para que MrM las revise a ojo. Las oficinas y salas de juntas quedan en "fuera_de_alcance".
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path("/datos/dataset-salones")
FIJO = ROOT / "eval_fijo"
ETQ = ROOT / "etiquetado"


def _set() -> list[dict]:
    return json.loads((FIJO / "set.json").read_text(encoding="utf-8"))


def preparar() -> None:
    from scripts import etiquetado_prep as ep

    for d in ("imagenes", "auto"):
        (FIJO / d).mkdir(parents=True, exist_ok=True)
    for r in _set():
        if not r.get("nueva"):
            for f in (f"imagenes/{r['id']}.jpg", f"auto/{r['id']}_labels.png", f"auto/{r['id']}_depth.png", f"auto/{r['id']}_insts.npz"):
                if not (FIJO / f).exists():
                    shutil.copy2(ETQ / f, FIJO / f)
    new = [{"id": r["id"], "seccion": r["seccion"], "render": "si", "modo_render": r["modo"], "dificil": ""} for r in _set()
           if r.get("nueva") and not (FIJO / "auto" / f"{r['id']}_insts.npz").exists()]
    ep.OUT, ep.pick = FIJO, lambda: new  # mismo proceso que el etiquetado (detección + SAM 2 + profundidad del producto)
    if new:
        ep.main()


def sam_mask(processor, model, image: Image.Image, c: dict) -> np.ndarray:
    """SAM 2 con caja + clics positivos y negativos; la máscara de mayor puntaje."""
    pts = [c["mas"] + c.get("menos", [])]
    lab = [[1] * len(c["mas"]) + [0] * len(c.get("menos", []))]
    inputs = processor(images=image, input_boxes=[[c["caja"]]], input_points=[pts], input_labels=[lab], return_tensors="pt").to(model.device)
    out = model(**inputs, multimask_output=True)
    masks = processor.post_process_masks(out.pred_masks.cpu(), inputs["original_sizes"])[0][0].numpy().astype(bool)
    return masks[int(np.argmax(out.iou_scores.cpu()[0, 0].numpy()))]


def referencia() -> None:
    """Caja y clics puestos a mano (mirando la foto con cuadrícula) → SAM 2 → máscara de referencia de la mesa elegida."""
    import torch

    from app.pipeline import stages

    clicks = json.loads((FIJO / "ref_clics.json").read_text(encoding="utf-8"))
    (FIJO / "ref").mkdir(exist_ok=True)
    with stages.loaded("segmenter") as (processor, model), torch.inference_mode():
        for i, c in clicks.items():
            image = Image.open(FIJO / "imagenes" / f"{i}.jpg").convert("RGB")
            best = sam_mask(processor, model, image, c)
            Image.fromarray(best.astype(np.uint8) * 255).save(FIJO / "ref" / f"{i}.png")
            print(i, round(100 * float(best.mean()), 1), "%", flush=True)


def hoja() -> None:
    """Hojas para que MrM revise a ojo cada máscara de referencia (verde), su caja y sus clics (+ amarillo, − rojo)."""
    from PIL import ImageDraw

    clicks = json.loads((FIJO / "ref_clics.json").read_text(encoding="utf-8"))
    tiles = []
    for r in _set():
        im = np.asarray(Image.open(FIJO / "imagenes" / f"{r['id']}.jpg").convert("RGB")).astype(np.float32)
        m = np.asarray(Image.open(FIJO / "ref" / f"{r['id']}.png")) > 127
        im[m] = im[m] * 0.45 + np.array([0, 255, 0]) * 0.55
        v = Image.fromarray(im.astype(np.uint8))
        d = ImageDraw.Draw(v)
        c = clicks[r["id"]]
        d.rectangle(c["caja"], outline=(255, 255, 255), width=2)
        for pts, col in ((c["mas"], (255, 255, 0)), (c.get("menos", []), (255, 0, 0))):
            for x, y in pts:
                d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=col, outline=(0, 0, 0))
        d.rectangle([0, 0, 420, 18], fill=(0, 0, 0))
        d.text((4, 3), f"{r['id']} · {r['modo']} · {r['grupo']}", fill=(255, 255, 255))
        v.thumbnail((640, 640))
        tiles.append(v)
    for s in range(0, len(tiles), 6):
        sheet = Image.new("RGB", (3 * 644, 2 * 644), "white")
        for k, t in enumerate(tiles[s:s + 6]):
            sheet.paste(t, ((k % 3) * 644, (k // 3) * 644))
        sheet.save(FIJO / f"ref_hoja_{s // 6 + 1}.jpg", quality=88)


if __name__ == "__main__":
    {"preparar": preparar, "referencia": referencia, "hoja": hoja}[sys.argv[1]]()
