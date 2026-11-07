"""Fase 2-C del diagnóstico: coherencia de la profundidad (Depth Anything V2 del pipeline), sin depender del render.

    python -m scripts.diag_profundidad      # → datos/reportes/diagnostico/C_profundidad.{json,csv} y hojas C_*.jpg

Para cada foto con 4+ sillas o mesas detectadas (muestra de la etapa A y las 32 fotos etiquetadas):
- plano del piso: los puntos donde sillas y mesas tocan el piso (centro del borde inferior de su caja) deberían caer en
  un plano de disparidad d = a·x + b·y + c (la profundidad relativa de Depth Anything es disparidad afín: un plano sigue
  siendo un plano). Medida: residuo RMS del ajuste / rango de disparidad de la foto ("incoherencia del plano");
- tamaño relativo: una silla más cerca (mayor disparidad en su base) debe verse más alta: Spearman entre altura de la
  caja y disparidad de su base (ρ < 0.3 = incoherente);
- pisos brillantes (eval: dificil=piso_brillante o variedad piso:brillante) contra el resto.
"""
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.pipeline import normalized, stages

ROOT = Path("/datos/dataset-salones")
OUT = Path("/datos/reportes/diagnostico")
CONTACT = ("silla", "mesa", "mantel")
MIN_CONTACTS = 4
PLANE_BAD = 0.15  # residuo > 15 % del rango de disparidad
RHO_BAD = 0.3
SHEET_PER_SECTION = 2


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1]) if len(a) > 2 and ra.std() and rb.std() else float("nan")


def measure(depth: np.ndarray, boxes: list[tuple[str, list[float]]]) -> dict:
    """Cajas en pixeles de la imagen de `depth`."""
    h, w = depth.shape
    pts = []
    for label, (x0, y0, x1, y1) in boxes:
        cx, by = int(np.clip((x0 + x1) / 2, 0, w - 1)), int(np.clip(y1 - 2, 0, h - 1))
        win = depth[max(0, by - 3):by + 1, max(0, cx - 3):cx + 4]
        pts.append((label, cx / w, by / h, float(np.median(win)), (y1 - y0) / h))
    out = {"contactos": len(pts)}
    if len(pts) < MIN_CONTACTS:
        return out
    a = np.array([[x, y, 1.0] for _, x, y, _, _ in pts])
    d = np.array([p[3] for p in pts])
    coef, *_ = np.linalg.lstsq(a, d, rcond=None)
    rng = float(np.percentile(depth, 95) - np.percentile(depth, 5)) or 1.0
    out["incoherencia_plano"] = round(float(np.sqrt(np.mean((a @ coef - d) ** 2)) / rng), 3)
    out["plano_cerca_abajo"] = bool(coef[1] > 0)  # en una foto normal el piso se acerca hacia abajo
    chairs = [p for p in pts if p[0] == "silla"]
    if len(chairs) >= MIN_CONTACTS:
        out["rho_tamano"] = round(spearman(np.array([p[4] for p in chairs]), np.array([p[3] for p in chairs])), 3)
    return out


def _boxes_from_masks(npz: Path) -> list[tuple[str, list[float]]]:
    z = np.load(npz)
    out = []
    for label in ("silla", "mesa", "mantel"):
        for m in z[label] if label in z.files else []:
            ys, xs = np.nonzero(m)
            if len(xs):
                out.append((label, [xs.min(), ys.min(), xs.max(), ys.max()]))
    return out


def main() -> None:
    secs = {r["image_id"]: r["seccion"] for r in csv.DictReader((ROOT / "_trabajo/secciones.csv").open(encoding="utf-8"))}
    man = {r["id"]: r for r in csv.DictReader((ROOT / "manifest.csv").open(encoding="utf-8")) if r["nivel"] == "eval_curado"}
    jobs = []
    for d in map(json.loads, (ROOT / "_trabajo/detecciones_completas.jsonl").open(encoding="utf-8")):
        boxes = [(x["label"], x["box"]) for x in d["dets"] if x["label"] in CONTACT and x["score"] >= 0.3]
        if len(boxes) >= MIN_CONTACTS and d["image_id"] in secs:
            jobs.append((d["image_id"], "masiva", secs[d["image_id"]], ROOT / "_trabajo/limpias" / f"{d['image_id']}.jpg", boxes))
    for idx in json.loads((ROOT / "etiquetado/indice.json").read_text(encoding="utf-8")):
        npz = ROOT / "etiquetado/auto" / f"{idx['id']}_insts.npz"
        jobs.append((idx["id"], "eval", idx["seccion"], ROOT / "etiquetado/imagenes" / f"{idx['id']}.jpg", _boxes_from_masks(npz)))
    rows, sheet = [], {}
    for k, (i, nivel, sec, path, boxes) in enumerate(jobs):
        img = Image.open(path).convert("RGB")
        depth = normalized(stages.depth(img))
        m = man.get(i, {})
        glossy = "brillante" in (m.get("dificil", "") + m.get("variedad", ""))
        rows.append({"id": i, "nivel": nivel, "seccion": sec, "piso_brillante": glossy, **measure(depth, boxes)})
        if len(sheet.setdefault(sec, [])) < SHEET_PER_SECTION or (glossy and len(sheet[sec]) < SHEET_PER_SECTION + 2):
            vis = Image.fromarray((np.stack([depth] * 3, -1) * 255).astype(np.uint8))
            dr = ImageDraw.Draw(vis)
            for _, (x0, y0, x1, y1) in boxes:
                dr.ellipse([(x0 + x1) / 2 - 5, y1 - 5, (x0 + x1) / 2 + 5, y1 + 5], outline=(255, 0, 0), width=2)
            sheet[sec].append((img, vis, rows[-1]))
        if (k + 1) % 50 == 0:
            print(k + 1, "/", len(jobs), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    keys = sorted({k for r in rows for k in r})
    with (OUT / "C_profundidad.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)

    def summary(group: list[dict]) -> dict:
        planes = [r["incoherencia_plano"] for r in group if "incoherencia_plano" in r]
        rhos = [r["rho_tamano"] for r in group if "rho_tamano" in r and r["rho_tamano"] == r["rho_tamano"]]
        return {"fotos": len(group), "con_plano": len(planes),
                "plano_incoherente": round(np.mean([p > PLANE_BAD for p in planes]), 3) if planes else None,
                "plano_mediana": round(float(np.median(planes)), 3) if planes else None,
                "con_rho": len(rhos), "tamano_incoherente": round(np.mean([r < RHO_BAD for r in rhos]), 3) if rhos else None,
                "rho_mediana": round(float(np.median(rhos)), 3) if rhos else None,
                "piso_al_reves": round(np.mean([not r.get("plano_cerca_abajo", True) for r in group if "incoherencia_plano" in r]), 3) if planes else None}

    res = {"total": summary(rows), "por_seccion": {s: summary([r for r in rows if r["seccion"] == s]) for s in sorted({r["seccion"] for r in rows})},
           "eval_piso_brillante": summary([r for r in rows if r["piso_brillante"]]),
           "eval_otro_piso": summary([r for r in rows if r["nivel"] == "eval" and not r["piso_brillante"]])}
    (OUT / "C_profundidad.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for sec, items in sheet.items():
        tw, th = 360, 270
        s = Image.new("RGB", (2 * tw, len(items) * th), "white")
        for j, (img, vis, r) in enumerate(items):
            for col, im in enumerate((img, vis)):
                im = im.copy()
                im.thumbnail((tw - 4, th - 4))
                s.paste(im, (col * tw + 2, j * th + 2))
            ImageDraw.Draw(s).text((tw + 6, j * th + 6), f"plano {r.get('incoherencia_plano')} rho {r.get('rho_tamano')} brillante {r['piso_brillante']}", fill=(255, 255, 0))
        s.save(OUT / f"C_{sec}.jpg", quality=85)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
