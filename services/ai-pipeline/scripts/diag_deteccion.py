"""Fase 2-A del diagnóstico: calidad de la detección (Grounding DINO) en calibracion_masiva, contra la verdad HUMANA de
Open Images (MrM 07/11/2026). No depende de las etapas siguientes.

    python -m scripts.diag_deteccion     # → datos/reportes/diagnostico/A_deteccion.json

Por sección y clase:
- clases encontradas y confianza promedio;
- recall con IoU ≥ 0.5 contra las cajas humanas individuales (sin las de grupo);
- "falsos obvios": fotos donde un humano marcó la clase AUSENTE y el detector la encontró;
- sillas: cajas del detector que cubren 2+ sillas humanas (fusionadas) y cajas por silla real.
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path("/datos/dataset-salones")
WORK = ROOT / "_trabajo"
OUT = Path("/datos/reportes/diagnostico/A_deteccion.json")
IOU = 0.5
GT_CLASSES = ("silla", "mesa", "vajilla", "copa", "cubierteria", "centro", "carpa", "entrada")


def iou(a: list[float], b: list[float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / max((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter, 1e-9)


def inside(point: tuple[float, float], box: list[float]) -> bool:
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def chair_fusion(dets: list[list[float]], gts: list[list[float]]) -> tuple[int, int]:
    """(cajas del detector que contienen el centro de 2+ sillas humanas sin otra caja propia, cajas de silla)."""
    fused = 0
    for d in dets:
        centers = [((g[0] + g[2]) / 2, (g[1] + g[3]) / 2) for g in gts]
        covered = [g for g, c in zip(gts, centers) if inside(c, d) and not any(iou(o, g) >= IOU for o in dets if o is not d)]
        fused += len(covered) >= 2
    return fused, len(dets)


def evaluate(dets_by_img: dict, gt_by_img: dict, section_of: dict) -> dict:
    """Agrega por sección (y "total") todas las medidas. Cajas normalizadas 0-1."""
    acc: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    for img, dets in dets_by_img.items():
        sec = section_of.get(img)
        if sec is None:
            continue
        g = gt_by_img.get(img, {"presentes": [], "ausentes": [], "cajas": []})
        for s in (sec, "total"):
            acc[s]["_"]["fotos"] += 1
            for d in dets:
                acc[s][d["label"]]["detecciones"] += 1
                acc[s][d["label"]]["suma_conf"] += d["score"]
            for c in GT_CLASSES:
                pred = [d["box"] for d in dets if d["label"] == c]
                if c in g["ausentes"]:
                    acc[s][c]["fotos_ausente"] += 1
                    acc[s][c]["falso_obvio"] += bool(pred)
                singles = [b["box"] for b in g["cajas"] if b["clase"] == c and not b["grupo"]]
                if singles and not any(b["grupo"] for b in g["cajas"] if b["clase"] == c):
                    acc[s][c]["gt_cajas"] += len(singles)
                    acc[s][c]["gt_encontradas"] += sum(any(iou(p, t) >= IOU for p in pred) for t in singles)
                    if c == "silla" and len(singles) >= 2:
                        f, n = chair_fusion(pred, singles)
                        acc[s][c]["cajas_fusionadas"] += f
                        acc[s][c]["cajas_en_fotos_2mas"] += n
                        acc[s][c]["sillas_reales_2mas"] += len(singles)
    out = {}
    for s, classes in acc.items():
        fotos = classes["_"]["fotos"]
        out[s] = {"fotos": int(fotos), "clases": {}}
        for c, v in classes.items():
            if c == "_":
                continue
            r = {"fotos_con_la_clase_por_foto": round(v["detecciones"] / max(fotos, 1), 2),
                 "conf_media": round(v["suma_conf"] / v["detecciones"], 3) if v["detecciones"] else None}
            if v["gt_cajas"]:
                r["recall_iou50"] = round(v["gt_encontradas"] / v["gt_cajas"], 3)
                r["n_gt"] = int(v["gt_cajas"])
            if v["fotos_ausente"]:
                r["falsos_obvios"] = round(v["falso_obvio"] / v["fotos_ausente"], 3)
                r["n_ausente"] = int(v["fotos_ausente"])
            if v["cajas_en_fotos_2mas"]:
                r["sillas_fusionadas"] = round(v["cajas_fusionadas"] / v["cajas_en_fotos_2mas"], 3)
                r["cajas_por_silla_real"] = round(v["cajas_en_fotos_2mas"] / v["sillas_reales_2mas"], 2)
            out[s]["clases"][c] = r
    return out


def main() -> None:
    section_of = {r["image_id"]: r["seccion"] for r in csv.DictReader((WORK / "secciones.csv").open(encoding="utf-8")) if r["seccion"] != "otro"}
    gt = {g["image_id"]: g for g in map(json.loads, (WORK / "oi_gt.jsonl").open(encoding="utf-8"))}
    dets = {}
    for d in map(json.loads, (WORK / "detecciones_completas.jsonl").open(encoding="utf-8")):
        w, h = d["w"], d["h"]
        dets[d["image_id"]] = [{**x, "box": [x["box"][0] / w, x["box"][1] / h, x["box"][2] / w, x["box"][3] / h]} for x in d["dets"]]
    res = evaluate(dets, gt, section_of)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for s, r in sorted(res.items()):
        print(s, r["fotos"], json.dumps({c: v for c, v in r["clases"].items() if c in GT_CLASSES}, ensure_ascii=False))


if __name__ == "__main__":
    main()
