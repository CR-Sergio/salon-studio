"""Fase 1 del diagnóstico: eval_curado/, manifest.csv y ATRIBUCIONES.md (MrM 07/11/2026).

    python -m scripts.dataset_manifest

- eval_curado/<sección>/: las fotos elegidas MIRANDO hojas de contacto (`_trabajo/curado.json`, con la hoja y el número
  de cada una, la marca de render y el caso difícil) + las 3 fotos reales de MrM, sin EXIF.
- manifest.csv (se versiona): una fila por foto de los dos niveles, con fuente, URL, autor, licencia, atribución,
  tamaño, ejes de variedad automáticos (resolución, interior/exterior) y los marcados a mano (caso difícil), privacidad.
- ATRIBUCIONES.md (se versiona): el crédito de cada foto, por nivel y sección.
"""
import csv
import json
import shutil
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[3] / "datos" / "dataset-salones"
WORK = ROOT / "_trabajo"
REAL = ROOT.parent / "fotos-reales" / "mesas"
REAL_PHOTOS = {  # fotos de MrM: licencia de cliente (no se publican); modo de render según el tipo de foto
    "mrm-prueba-mesas": ("prueba-mesas.jpg", "mesas_montadas"), "mrm-salon-base-01": ("salon-base-01-x4.jpg", "mesas_base"),
    "mrm-salon-interior-01": ("salon-interior-01-x4.jpg", "mesas_montadas"),
}
REAL_VARIETY = {"mrm-prueba-mesas": "mesa:imperial;silla:chiavari;piso:pasto;luz:dia;exterior",
                "mrm-salon-base-01": "mesa:cuadrada;silla:chiavari;piso:mate;luz:calida;camara:ojo",
                "mrm-salon-interior-01": "mesa:imperial;silla:chiavari;piso:brillante;luz:calida;reflejos"}
OUTDOOR = {"formal_garden", "botanical_garden", "topiary_garden", "roof_garden", "lawn", "patio", "restaurant_patio",
           "gazebo/exterior", "pavilion", "courtyard", "beer_garden", "stage/outdoor"}
FIELDS = ["id", "nivel", "seccion", "fuente", "url_origen", "pagina_origen", "autor", "licencia", "atribucion", "ancho", "alto",
          "resolucion", "interior_exterior", "dificil", "variedad", "render", "modo_render", "near_dup_group", "pii_faces", "etiquetas_oi", "escena_places365"]


def short_license(lic: str) -> str:
    if "creativecommons.org/licenses/by/" in lic:
        return "CC BY " + lic.rstrip("/").rsplit("/", 1)[-1]
    return lic.split(" http")[0]


def resolution(w: int, h: int) -> str:
    mp = w * h / 1e6
    return "<1 MP" if mp < 1 else "1-4 MP" if mp <= 4 else ">4 MP"


def main() -> None:
    cand = {r["image_id"]: r for name in ("oi_candidatos.csv", "commons_candidatos.csv") if (WORK / name).exists()
            for r in csv.DictReader((WORK / name).open(encoding="utf-8"))}
    secs = {r["image_id"]: r for r in csv.DictReader((WORK / "secciones.csv").open(encoding="utf-8")) if r["seccion"] != "otro"}
    curated = json.loads((WORK / "curado.json").read_text(encoding="utf-8"))
    blurred_file = WORK / "caras_difuminadas_eval.txt"  # segundo barrido (YuNet 0.5 y x2) + revisión a ojo de las del render
    blurred = set(blurred_file.read_text().split()) if blurred_file.exists() else set()
    rows = []

    def row(i: str, nivel: str, sec: str, extra: dict) -> dict:
        c, s = cand[i], secs[i]
        fuente = "Wikimedia Commons" if c["subset"] == "commons" else "Open Images V7"
        lic = short_license(c["license"])
        w, h = int(s["ancho"]), int(s["alto"])
        return {"id": i, "nivel": nivel, "seccion": sec, "fuente": fuente, "url_origen": c["source_url"], "pagina_origen": c["landing_url"],
                "autor": c["author"], "licencia": lic, "atribucion": f'"{c["title"]}" de {c["author"] or "autor desconocido"}, {lic}, vía {fuente} ({c["landing_url"]})',
                "ancho": w, "alto": h, "resolucion": resolution(w, h),
                "interior_exterior": "exterior" if s["venue"] in OUTDOOR or sec == "jardin" else "interior",
                "near_dup_group": s.get("near_dup_group", ""), "pii_faces": s["pii_faces"], "etiquetas_oi": s["etiquetas_oi"],
                "escena_places365": s["venue"], "dificil": "", "variedad": "", "render": "", "modo_render": "", **extra}

    for i, s in secs.items():
        rows.append(row(i, "calibracion_masiva", s["seccion"], {}))
    for sec, items in curated.items():
        for i, meta in items.items():
            dst = ROOT / "eval_curado" / sec / f"{i}.jpg"
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists():
                shutil.copy2(ROOT / "calibracion_masiva" / secs[i]["seccion"] / f"{i}.jpg", dst)
            render = bool(meta.get("render"))
            rows.append(row(i, "eval_curado", sec, {"dificil": meta.get("dificil", ""), "variedad": meta.get("variedad", ""), "render": "si" if render else "",
                                                    "pii_faces": "blurred" if i in blurred else secs[i]["pii_faces"],
                                                    "modo_render": ("Vestir" if sec == "mesas_base" else "Reestilizar") if render else ""}))
    for i, (name, sec) in REAL_PHOTOS.items():
        dst = ROOT / "eval_curado" / sec / f"{i}.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        img = ImageOps.exif_transpose(Image.open(REAL / name)).convert("RGB")
        img.save(dst, quality=95)  # sin EXIF ni GPS
        rows.append({"id": i, "nivel": "eval_curado", "seccion": sec, "fuente": "MrM (salón cliente)", "url_origen": "", "pagina_origen": "",
                     "autor": "MrM", "licencia": "client-consent", "atribucion": "Foto del cliente; uso interno, no se publica",
                     "ancho": img.width, "alto": img.height, "resolucion": resolution(img.width, img.height), "interior_exterior":
                     "exterior" if i == "mrm-prueba-mesas" else "interior", "dificil": "piso_brillante" if i == "mrm-salon-interior-01" else
                     "sillas_delgadas", "variedad": REAL_VARIETY[i], "render": "si", "modo_render": "Vestir" if sec == "mesas_base" else "Reestilizar",
                     "near_dup_group": "", "pii_faces": "none", "etiquetas_oi": "", "escena_places365": ""})
    with (ROOT / "manifest.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["nivel"] != "eval_curado", r["seccion"], r["id"])))
    lines = ["# Atribuciones del dataset de salones", "",
             "Fotos con licencia CC BY, CC0 o dominio público, usadas solo para evaluar el pipeline (no se distribuyen). "
             "Las fotos de MrM son del salón cliente y no se publican. Detalle por foto en `manifest.csv`.", ""]
    for nivel in ("eval_curado", "calibracion_masiva"):
        lines.append(f"## {nivel}")
        for sec in sorted({r["seccion"] for r in rows if r["nivel"] == nivel}):
            group = [r for r in rows if r["nivel"] == nivel and r["seccion"] == sec]
            lines += ["", f"### {sec} ({len(group)})", ""] + [f"- `{r['id']}`: {r['atribucion']}" for r in sorted(group, key=lambda r: r["id"])]
        lines.append("")
    (ROOT / "ATRIBUCIONES.md").write_text("\n".join(lines), encoding="utf-8")
    counts: dict = {}
    for r in rows:
        counts.setdefault(r["nivel"], {}).setdefault(r["seccion"], 0)
        counts[r["nivel"]][r["seccion"]] += 1
    print(json.dumps(counts, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
