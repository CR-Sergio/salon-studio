"""Validación a escala de FLUX.2 [klein] 4B (MrM 08/11/2026): las 24 fotos del render de calibración, mismo pedido.

    python -m scripts.diag_flux_lote preparar   # → datos/kaggle-flux/ (dataset PRIVADO) y escenas con la zona editable
    python -m scripts.diag_flux_lote proteger   # salidas de Kaggle → protecciones → tiras Foto | SDXL | FLUX crudo | FLUX protegido

Zona editable = la misma del bake-off (bakeoff.editable) sobre el alcance de la calibración (calibracion.scope: la mesa
del frente y sus sillas). Fuera de ella se restaura la foto con la luz WARM (bakeoff.protect). Entradas de FLUX: la foto,
la silla del catálogo y la hoja de referencias + la instrucción en inglés de su modo (las del bake-off).
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.pipeline import color, metrics, stages
from scripts import bakeoff, calibracion

ETQ = Path("/datos/dataset-salones/etiquetado")
OUT_DS = Path("/datos/kaggle-flux")
REP = Path("/datos/reportes/diagnostico/flux")
BAKEOFF_IN = Path("/datos/kaggle-dataset")


def _lote() -> list[dict]:
    idx = json.loads((ETQ / "indice.json").read_text(encoding="utf-8"))
    return [{"id": r["id"], "modo": "vestir" if r["modo"] == "Vestir" else "reestilizar"} for r in idx if r["render"]]


def preparar() -> None:
    (OUT_DS / "fotos").mkdir(parents=True, exist_ok=True)
    (REP / "escenas").mkdir(parents=True, exist_ok=True)
    for f in ("ref-silla.jpg", "ref-hoja.jpg", "instrucciones.json"):
        shutil.copy2(BAKEOFF_IN / f, OUT_DS / f)
    lote = _lote()
    for it in lote:
        shutil.copy2(ETQ / "imagenes" / f"{it['id']}.jpg", OUT_DS / "fotos" / f"{it['id']}.jpg")
        labels = np.asarray(Image.open(ETQ / "auto" / f"{it['id']}_labels.png"))
        chairs = list(np.load(ETQ / "auto" / f"{it['id']}_insts.npz")["silla"])
        scoped, keep = calibracion.scope(labels, chairs, stages.CLASS_ID)
        table = calibracion.front_table(scoped, stages.CLASS_ID)
        editable = bakeoff.editable(scoped, keep, table, it["modo"]) if table.any() else np.zeros_like(table)
        np.savez_compressed(REP / "escenas" / f"{it['id']}.npz", labels=scoped, table=table, editable=editable,
                            chairs=np.array(keep) if keep else np.zeros((0, *labels.shape), bool))
    (OUT_DS / "lote.json").write_text(json.dumps(lote, indent=1), encoding="utf-8")
    print("lote", len(lote))


def proteger() -> None:
    lote = _lote()
    tiempos = json.loads((REP / "kaggle" / "tiempos.json").read_text(encoding="utf-8"))
    res = {}
    for it in lote:
        raw_path = REP / "kaggle" / f"flux-{it['id']}.png"
        if not raw_path.exists():
            res[it["id"]] = {"error": tiempos.get("flux-error", "sin salida")}
            continue
        image = Image.open(ETQ / "imagenes" / f"{it['id']}.jpg").convert("RGB")
        z = np.load(REP / "escenas" / f"{it['id']}.npz")
        scene = {"editable": z["editable"]}
        raw = Image.open(raw_path).convert("RGB").resize(image.size, Image.Resampling.LANCZOS)
        final = bakeoff.protect(raw, image, scene, it["modo"])
        final.save(REP / f"{it['id']}.jpg", quality=92)
        graded = color.grade(np.asarray(image), bakeoff.LIGHT)
        res[it["id"]] = {**tiempos.get(f"flux-{it['id']}", {}), "modo": it["modo"], "editable_pct": round(100 * float(z["editable"].mean()), 1),
                         "fuera_de_lo_editable_crudo": metrics.background(raw, graded, z["editable"])}
    (REP / "resultados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    _tiras(lote)
    print(json.dumps({k: (v.get("segundos"), v.get("error")) for k, v in res.items()}, ensure_ascii=False))


def _tiras(lote: list[dict]) -> None:
    h = 300
    for modo in ("vestir", "reestilizar"):
        rows = [it for it in lote if it["modo"] == modo]
        for s in range(0, len(rows), 4):
            tiles = []
            for it in rows[s:s + 4]:
                paths = [ETQ / "imagenes" / f"{it['id']}.jpg", REP.parent / "render_auto" / "auto" / f"{it['id']}.jpg",
                         REP / "kaggle" / f"flux-{it['id']}.png", REP / f"{it['id']}.jpg"]
                ims = [Image.open(p).convert("RGB") if p.exists() else Image.new("RGB", (400, 300), "gray") for p in paths]
                tiles.append([im.resize((round(im.width * h / im.height), h)) for im in ims])
            width = max(sum(t.width for t in row) + 24 for row in tiles)
            sheet = Image.new("RGB", (width, len(tiles) * (h + 22)), "white")
            d = ImageDraw.Draw(sheet)
            for k, (it, row) in enumerate(zip(rows[s:s + 4], tiles)):
                y, x = k * (h + 22), 0
                d.text((4, y + 4), f"{s + k + 1}. {it['id']} · {modo}", fill="black")
                for label, t in zip(("Foto", "SDXL", "FLUX crudo", "FLUX protegido"), row):
                    sheet.paste(t, (x, y + 20))
                    d.rectangle([x, y + 20, x + 92, y + 34], fill="black")
                    d.text((x + 3, y + 21), label, fill="yellow")
                    x += t.width + 8
            sheet.save(REP / f"F_{modo}_{s // 4 + 1}.jpg", quality=88)


if __name__ == "__main__":
    {"preparar": preparar, "proteger": proteger}[sys.argv[1]]()
