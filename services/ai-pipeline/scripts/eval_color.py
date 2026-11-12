"""Paso 2 de docs/INVESTIGACION_METODOS_EDICION.md (MrM 11/11/2026): color del mantel sin volver a generar, sobre los
recortes crudos de FLUX de la ronda 4 (Kaggle). Corre en CPU, sin Docker:

    .venv/Scripts/python -m scripts.eval_color <raíz de datos>

Compara, por render: (a) como salió (igualado de color de todo el recorte), (b) sin igualado, (c) sin igualado + a*, b*
del mantel corregidos en LAB dentro de la tela (L intacta). Mide la mediana de ΔE2000 de la tela contra el terracota
pedido bajo luz WARM y el corrimiento de tono (ocre = el tono se va > 15° hacia el amarillo).
Meta: ΔE2000 ≤ 6 en ≥ 90 % y ningún terracota→ocre. Escribe <raíz>/dataset-salones/eval_fijo/color.json y tiras.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.pipeline import color
from scripts import flux_controles as fc
from scripts.eval_revisiones import ciede2000

OCRE_DEG = 15.0
DE_OK = 6.0
TARGET_HEX = "#94492e"  # color del "Mantel Velvet Terracota" del catálogo demo (texture.material, ronda 2)


def hue(lab: np.ndarray) -> float:
    return float(np.degrees(np.arctan2(lab[2], lab[1])))


def measure(img: np.ndarray, table: np.ndarray, target: np.ndarray) -> dict:
    cloth = fc.cloth_pixels(img, table)
    if cloth.sum() < 100:
        return {"de2000": None, "de2000_sin_L": None, "corrimiento_tono": None}
    lab = color.rgb_to_lab(img)[cloth]
    same_l = np.concatenate([lab[:, :1], np.broadcast_to(target[1:], (len(lab), 2))], axis=1)  # el color pedido con la luz medida
    return {"de2000": round(float(np.median(ciede2000(lab, target[None]))), 2),
            "de2000_sin_L": round(float(np.median(ciede2000(lab, same_l))), 2),
            "L_medida": round(float(np.median(lab[:, 0])), 1), "L_pedida": round(float(target[0]), 1),
            "corrimiento_tono": round(hue(np.median(lab, axis=0)) - hue(target), 1)}


def main(root: Path) -> None:
    fijo, k = root / "dataset-salones" / "eval_fijo", root / "reportes" / "diagnostico" / "flux4" / "kaggle"
    lote = {x["id"]: x for x in json.loads((root / "kaggle-flux4" / "lote.json").read_text(encoding="utf-8"))}
    res = json.loads((k / "resultados.json").read_text(encoding="utf-8"))
    target = color.rgb_to_lab(color.grade(color.hex_rgb(TARGET_HEX)[None, None], "WARM"))[0, 0]
    out, tiles = {}, []
    for i, v in res.items():
        if not isinstance(v, dict) or "A" not in v:
            continue
        photo = np.asarray(Image.open(root / "kaggle-flux4" / "fotos" / f"{i}.png").convert("RGB"))
        graded = color.grade(photo, "WARM")
        zone = np.asarray(Image.open(root / "kaggle-flux4" / "zonas" / f"{i}.png")) > 127
        table = (np.asarray(Image.open(fijo / "ref" / f"{i}.png")) > 127) & zone
        it = lote[i]
        x0, y0, x1, y1 = it["caja"]
        for t in ("A", "B"):
            raw = Image.open(k / "crudos" / f"{i}_{t}_{v[t]['semilla']}.png").convert("RGB").resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
            a = np.asarray(Image.open(k / f"{i}_{t}.png").convert("RGB"))
            b = fc.paste(graded, np.asarray(raw), it["caja"], zone)
            c = fc.recolor(b, table, target)
            out[f"{i}_{t}"] = {"con_igualado": measure(a, table, target), "sin_igualado": measure(b, table, target),
                               "sin_igualado_lab": measure(c, table, target)}
            if t == "A":
                crop = [Image.fromarray(im[y0:y1, x0:x1]) for im in (a, b, c)]
                tiles.append((i, [im.resize((round(im.width * 260 / im.height), 260)) for im in crop]))
    summary = {}
    for key in ("con_igualado", "sin_igualado", "sin_igualado_lab"):
        de = [r[key]["de2000"] for r in out.values() if r[key]["de2000"] is not None]
        sh = [r[key]["corrimiento_tono"] for r in out.values() if r[key]["corrimiento_tono"] is not None]
        dl = [r[key]["de2000_sin_L"] for r in out.values() if r[key]["de2000_sin_L"] is not None]
        lm = [r[key]["L_medida"] for r in out.values() if r[key].get("L_medida") is not None]
        summary[key] = {"n": len(de), "de_mediana": round(float(np.median(de)), 2), "de_ok_pct": round(100 * np.mean([d <= DE_OK for d in de]), 1),
                        "de_sin_L_mediana": round(float(np.median(dl)), 2), "de_sin_L_ok_pct": round(100 * np.mean([d <= DE_OK for d in dl]), 1),
                        "L_medida_mediana": round(float(np.median(lm)), 1), "ocres": int(sum(s > OCRE_DEG for s in sh))}
    (fijo / "color.json").write_text(json.dumps({"resumen": summary, "por_render": out}, indent=1), encoding="utf-8")
    for s in range(0, len(tiles), 4):
        rows = tiles[s:s + 4]
        w = max(sum(t.width for t in r) + 16 for _, r in rows)
        sheet = Image.new("RGB", (w, len(rows) * 282), "white")
        d = ImageDraw.Draw(sheet)
        for j, (i, r) in enumerate(rows):
            x = 0
            for lab, t in zip(("Con igualado (ronda 4)", "Sin igualado", "Sin igualado + LAB"), r):
                sheet.paste(t, (x, j * 282 + 20))
                d.text((x + 4, j * 282 + 4), f"{i[:10]} · {lab}", fill="black")
                x += t.width + 8
        sheet.save(fijo / f"color_{s // 4 + 1}.jpg", quality=88)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
