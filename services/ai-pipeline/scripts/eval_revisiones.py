"""Paso 1 de docs/INVESTIGACION_METODOS_EDICION.md (MrM 11/11/2026): revisiones automáticas de un render, comparadas con
las etiquetas a mano (eval_fijo/etiquetas_renders.csv). Solo se usan como filtro si coinciden en ≥ 75 %.

    python -m scripts.eval_revisiones     # → datos/dataset-salones/eval_fijo/revisiones.csv y acuerdo.json

Por render:
- iou_mesa: la mesa del render (SAM 2 con la misma caja y clics de la referencia) contra la máscara de referencia;
- sillas: centros de las sillas antes y después emparejados (no conteo); pasa si todas tienen pareja y no hay extra;
- de2000: mediana de ΔE2000 del mantel (los pixeles de tela dentro de la mesa) contra el color pedido bajo la luz WARM;
- ssim_fuera: SSIM fuera de 1.5× la caja de la mesa (lo que nada debe tocar).
"""
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

FIJO = Path("/datos/dataset-salones/eval_fijo")
DIAG = Path("/datos/reportes/diagnostico")
IOU_OK = 0.85
DE_OK = 6.0
SSIM_OK = 0.90
MATCH_FRAC = 0.5  # una silla tiene pareja si su centro cae a menos de media anchura de silla
CONTEXT = 1.5
CLOTH_CHROMA = 12.0  # pixeles de tela: a menos de 12 unidades a*b* de la mediana de la mesa (sin platos ni copas)


def ciede2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """ΔE2000 (Sharma, Wu y Dalal 2005), vectorizado sobre el último eje (L, a, b)."""
    L1, a1, b1 = np.moveaxis(np.asarray(lab1, np.float64), -1, 0)
    L2, a2, b2 = np.moveaxis(np.asarray(lab2, np.float64), -1, 0)
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    cm7 = ((c1 + c2) / 2) ** 7
    g = 0.5 * (1 - np.sqrt(cm7 / (cm7 + 25.0 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dL, dC = L2 - L1, c2p - c1p
    dh = h2p - h1p
    dh = np.where(c1p * c2p == 0, 0, np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh)))
    dH = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh / 2))
    Lm, Cm = (L1 + L2) / 2, (c1p + c2p) / 2
    hs = h1p + h2p
    hm = np.where(c1p * c2p == 0, hs, np.where(np.abs(h1p - h2p) <= 180, hs / 2, np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2)))
    t = (1 - 0.17 * np.cos(np.radians(hm - 30)) + 0.24 * np.cos(np.radians(2 * hm)) + 0.32 * np.cos(np.radians(3 * hm + 6))
         - 0.20 * np.cos(np.radians(4 * hm - 63)))
    sl = 1 + 0.015 * (Lm - 50) ** 2 / np.sqrt(20 + (Lm - 50) ** 2)
    sc, sh = 1 + 0.045 * Cm, 1 + 0.015 * Cm * t
    rt = -2 * np.sqrt(Cm ** 7 / (Cm ** 7 + 25.0 ** 7)) * np.sin(np.radians(60 * np.exp(-(((hm - 275) / 25) ** 2))))
    return np.sqrt((dL / sl) ** 2 + (dC / sc) ** 2 + (dH / sh) ** 2 + rt * (dC / sc) * (dH / sh))


def match_centers(before: list[tuple[float, float, float]], after: list[tuple[float, float, float]]) -> dict:
    """(x, y, ancho) de cada silla antes y después: emparejado voraz por distancia, cada una a lo más con una."""
    pairs, used = 0, set()
    for x, y, w in sorted(before, key=lambda c: -c[2]):
        cand = [(np.hypot(x - a[0], y - a[1]), j) for j, a in enumerate(after) if j not in used]
        cand = [c for c in cand if c[0] <= MATCH_FRAC * w]
        if cand:
            used.add(min(cand)[1])
            pairs += 1
    return {"antes": len(before), "despues": len(after), "emparejadas": pairs,
            "ok": pairs == len(before) and len(after) == len(before)}


def cloth_de(img: np.ndarray, table: np.ndarray, target_lab: np.ndarray) -> float | None:
    """Mediana de ΔE2000 de la tela de la mesa contra el color pedido."""
    from app.pipeline import color

    if table.sum() < 200:
        return None
    lab = color.rgb_to_lab(img)[table]
    med = np.median(lab[:, 1:], axis=0)
    cloth = lab[np.hypot(*(lab[:, 1:] - med).T) <= CLOTH_CHROMA]
    return round(float(np.median(ciede2000(cloth, target_lab[None]))), 2) if len(cloth) >= 100 else None


def outside(mask: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(mask)
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    hw, hh = (xs.max() - xs.min()) * CONTEXT / 2, (ys.max() - ys.min()) * CONTEXT / 2
    out = np.ones_like(mask)
    out[max(0, int(cy - hh)):int(cy + hh) + 1, max(0, int(cx - hw)):int(cx + hw) + 1] = False
    return out


def _renders() -> list[dict]:
    out = []
    for r in csv.DictReader((FIJO / "etiquetas_renders.csv").open(encoding="utf-8")):
        p = DIAG / "flux" / f"{r['id']}.jpg" if r["ronda"] == "r3" else DIAG / "flux4" / "kaggle" / f"{r['id']}_{r['ensayo']}.png"
        out.append({**r, "ruta": str(p)})
    return out


def _chairs(img: Image.Image, region: np.ndarray) -> list[tuple[float, float, float]]:
    from app.pipeline import place

    out = []
    for m in place.instances(img, "silla", None):
        if (m & region).sum() >= 0.5 * m.sum():
            ys, xs = np.nonzero(m)
            out.append((float(xs.mean()), float(ys.max()), float(xs.max() - xs.min() + 1)))
    return out


def acuerdo(rows: list[dict]) -> dict:
    """% de renders donde cada revisión dice lo mismo que la etiqueta a mano del eje que vigila."""
    checks = {"iou_mesa>=0.85 vs preserva": (lambda r: r["iou_mesa"] >= IOU_OK, "preserva"),
              "sillas emparejadas vs preserva": (lambda r: r["sillas_ok"], "preserva"),
              "ssim_fuera>=0.90 vs preserva": (lambda r: r["ssim_fuera"] is not None and r["ssim_fuera"] >= SSIM_OK, "preserva"),
              "de2000<=6 vs instruccion": (lambda r: r["de2000"] is not None and r["de2000"] <= DE_OK, "instruccion"),
              "todas vs aceptable": (lambda r: r["iou_mesa"] >= IOU_OK and r["sillas_ok"] and r["de2000"] is not None and r["de2000"] <= DE_OK,
                                     "veredicto")}
    out = {}
    for name, (fn, axis) in checks.items():
        hits = [fn(r) == ((r[axis] == "bien") if axis != "veredicto" else (r[axis] == "aceptable")) for r in rows]
        out[name] = {"acuerdo": round(sum(hits) / len(hits), 3), "n": len(hits), "sirve_como_filtro": sum(hits) / len(hits) >= 0.75}
    return out


def main() -> None:
    import torch

    from app.pipeline import color, metrics, stages
    from scripts import bakeoff
    from scripts.eval_fijo import sam_mask

    target = color.rgb_to_lab(color.grade(color.hex_rgb(bakeoff.items()["mantel"]["color"])[None, None], "WARM"))[0, 0]
    clicks = json.loads((FIJO / "ref_clics.json").read_text(encoding="utf-8"))
    renders = [r for r in _renders() if Path(r["ruta"]).exists()]
    tables = {}
    with stages.loaded("segmenter") as (processor, model), torch.inference_mode():
        for r in renders:
            img = Image.open(r["ruta"]).convert("RGB")
            tables[r["ronda"] + r["id"] + r["ensayo"]] = sam_mask(processor, model, img, clicks[r["id"]])
    rows, chairs_before = [], {}
    for r in renders:
        ref = np.asarray(Image.open(FIJO / "ref" / f"{r['id']}.png")) > 127
        photo = Image.open(FIJO / "imagenes" / f"{r['id']}.jpg").convert("RGB")
        img = Image.open(r["ruta"]).convert("RGB").resize(photo.size)
        t = tables[r["ronda"] + r["id"] + r["ensayo"]]
        out_mask = outside(ref)
        if r["id"] not in chairs_before:
            chairs_before[r["id"]] = _chairs(photo, ~out_mask)
        m = match_centers(chairs_before[r["id"]], _chairs(img, ~out_mask))
        graded = color.grade(np.asarray(photo), "WARM")
        rows.append({**{k: r[k] for k in ("ronda", "id", "ensayo", "modo", "grupo", "instruccion", "preserva", "real", "veredicto", "falla")},
                     "iou_mesa": round(float((t & ref).sum() / max((t | ref).sum(), 1)), 3),
                     "sillas_antes": m["antes"], "sillas_despues": m["despues"], "sillas_emparejadas": m["emparejadas"], "sillas_ok": m["ok"],
                     "de2000": cloth_de(np.asarray(img), t & ref, target),
                     "ssim_fuera": round(metrics.ssim(graded, np.asarray(img), out_mask), 3) if out_mask.sum() > 1000 else None})
        print(r["ronda"], r["id"][:10], r["ensayo"], rows[-1]["iou_mesa"], m["ok"], rows[-1]["de2000"], rows[-1]["ssim_fuera"], flush=True)
    with (FIJO / "revisiones.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    res = acuerdo(rows)
    (FIJO / "acuerdo.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
