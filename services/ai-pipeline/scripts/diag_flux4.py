"""Ronda 4 de FLUX.2 [klein] 4B con los controles de scripts/flux_controles.py (MrM 08/11/2026).

    python -m scripts.diag_flux4 mesas      # hoja con las mesas candidatas numeradas y la sugerencia por profundidad
    python -m scripts.diag_flux4 preparar   # con _trabajo/clics.json: zona, recorte y lote para Kaggle (datos/kaggle-flux4/)
    python -m scripts.diag_flux4 tiras      # salidas de Kaggle → tiras Foto | ronda 3 | ronda 4 semilla A | semilla B

clics.json simula lo que hará el vendedor en A05 (P-37): {id: {"punto": [x, y] del clic, "forma": "round"|"rectangular"}}.
La forma la pone quien hace clic (el vendedor la ve); en el producto saldrá del detector o se le preguntará.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.pipeline import stages
from scripts import flux_controles as fc

ETQ = Path("/datos/dataset-salones/etiquetado")
REP = Path("/datos/reportes/diagnostico/flux4")
OUT = Path("/datos/kaggle-flux4")
CLICS = REP / "clics.json"
BAKEOFF_IN = Path("/datos/kaggle-dataset")


def _photos() -> list[dict]:
    idx = json.loads((ETQ / "indice.json").read_text(encoding="utf-8"))
    return [{"id": r["id"], "modo": "vestir" if r["modo"] == "Vestir" else "reestilizar"} for r in idx if r["render"]]


def _scene(i: str) -> tuple[Image.Image, np.ndarray, np.ndarray, list[np.ndarray]]:
    image = Image.open(ETQ / "imagenes" / f"{i}.jpg").convert("RGB")
    labels = np.asarray(Image.open(ETQ / "auto" / f"{i}_labels.png"))
    depth = np.asarray(Image.open(ETQ / "auto" / f"{i}_depth.png"), np.float32) / 255
    chairs = list(np.load(ETQ / "auto" / f"{i}_insts.npz")["silla"])
    return image, labels, depth, chairs


def mesas() -> None:
    REP.mkdir(parents=True, exist_ok=True)
    tiles, sug = [], {}
    for p in _photos():
        image, labels, depth, _ = _scene(p["id"])
        cands = fc.tables(labels, stages.CLASS_ID)
        s = fc.suggest(cands, depth)
        sug[p["id"]] = {"candidatas": len(cands), "sugerida": s}
        vis = image.copy()
        d = ImageDraw.Draw(vis)
        for k, c in enumerate(cands):
            edge = c & ~np.pad(c, 2)[4:, 4:][: c.shape[0], : c.shape[1]]
            ys, xs = np.nonzero(c)
            col = (255, 220, 0) if k == s else (0, 200, 255)
            for y, x in zip(*np.nonzero(edge)):
                vis.putpixel((int(x), int(y)), col)
            d.rectangle([xs.mean() - 14, ys.mean() - 12, xs.mean() + 14, ys.mean() + 12], fill=(0, 0, 0))
            d.text((xs.mean() - 8, ys.mean() - 8), str(k), fill=col)
        d.rectangle([0, 0, 520, 18], fill=(0, 0, 0))
        d.text((4, 3), f"{p['id']} · {p['modo']} · sugerida (amarillo): {s}", fill=(255, 255, 0))
        vis.thumbnail((640, 480))
        tiles.append(vis)
    for s in range(0, len(tiles), 6):
        sheet = Image.new("RGB", (3 * 644, 2 * 484), "white")
        for k, t in enumerate(tiles[s:s + 6]):
            sheet.paste(t, ((k % 3) * 644, (k // 3) * 484))
        sheet.save(REP / f"mesas_{s // 6 + 1}.jpg", quality=88)
    (REP / "sugerencias.json").write_text(json.dumps(sug, indent=1), encoding="utf-8")
    print(json.dumps(sug))


def preparar() -> None:
    clics = json.loads(CLICS.read_text(encoding="utf-8"))
    (OUT / "fotos").mkdir(parents=True, exist_ok=True)
    (OUT / "zonas").mkdir(parents=True, exist_ok=True)
    for f in ("ref-silla.jpg", "ref-hoja.jpg"):
        shutil.copy2(BAKEOFF_IN / f, OUT / f)
    shutil.copy2(Path("/app/scripts/flux_controles.py"), OUT / "flux_controles.py")
    lote = []
    for p in _photos():
        image, labels, depth, chairs = _scene(p["id"])
        cands = fc.tables(labels, stages.CLASS_ID)
        c = clics[p["id"]]
        k = fc.pick(cands, tuple(c["punto"]))
        table = fc.with_fragments(cands, k, depth)
        s = fc.suggest(cands, depth)
        acierta = bool(s >= 0 and fc.with_fragments(cands, s, depth)[c["punto"][1], c["punto"][0]])  # ¿la sugerencia era la del clic?
        mine = fc.chairs_of(table, chairs, depth)
        z = fc.zone(table, mine, labels == stages.CLASS_ID["piso"])
        box = fc.crop_box(z)
        image.save(OUT / "fotos" / f"{p['id']}.png")
        Image.fromarray(z.astype(np.uint8) * 255).save(OUT / "zonas" / f"{p['id']}.png")
        lote.append({**p, "forma": c["forma"], "caja": list(map(int, box)), "trabajo": list(fc.work_size(box)), "sugerencia_acierta": acierta,
                     "sillas_asociadas": len(mine), "zona_pct": round(100 * float(z.mean()), 1)})
    (OUT / "lote.json").write_text(json.dumps(lote, indent=1), encoding="utf-8")
    print(json.dumps([(x["id"][:8], x["sillas_asociadas"], x["zona_pct"], x["trabajo"]) for x in lote]))


def tiras() -> None:
    h = 300
    res = json.loads((REP / "kaggle" / "resultados.json").read_text(encoding="utf-8"))
    for modo in ("vestir", "reestilizar"):
        rows = [p for p in _photos() if p["modo"] == modo]
        for s in range(0, len(rows), 4):
            tiles = []
            for p in rows[s:s + 4]:
                paths = [ETQ / "imagenes" / f"{p['id']}.jpg", REP.parent / "flux" / f"{p['id']}.jpg",
                         REP / "kaggle" / f"{p['id']}_A.png", REP / "kaggle" / f"{p['id']}_B.png"]
                ims = [Image.open(x).convert("RGB") if x.exists() else Image.new("RGB", (400, 300), "gray") for x in paths]
                tiles.append([im.resize((round(im.width * h / im.height), h)) for im in ims])
            width = max(sum(t.width for t in row) + 24 for row in tiles)
            sheet = Image.new("RGB", (width, len(tiles) * (h + 22)), "white")
            d = ImageDraw.Draw(sheet)
            for k, (p, row) in enumerate(zip(rows[s:s + 4], tiles)):
                y, x = k * (h + 22), 0
                info = res.get(p["id"], {})
                d.text((4, y + 4), f"{s + k + 1}. {p['id']} · {modo} · sillas orig {info.get('sillas_orig')} · "
                       f"A {info.get('A', {}).get('sillas')} ({len(info.get('A', {}).get('intentos', []))} int.) · "
                       f"B {info.get('B', {}).get('sillas')} ({len(info.get('B', {}).get('intentos', []))} int.)", fill="black")
                for label, t in zip(("Foto", "Ronda 3", "Ronda 4 · A", "Ronda 4 · B"), row):
                    sheet.paste(t, (x, y + 20))
                    d.rectangle([x, y + 20, x + 92, y + 34], fill="black")
                    d.text((x + 3, y + 21), label, fill="yellow")
                    x += t.width + 8
            sheet.save(REP / f"R4_{modo}_{s // 4 + 1}.jpg", quality=88)


if __name__ == "__main__":
    {"mesas": mesas, "preparar": preparar, "tiras": tiras}[sys.argv[1]]()
