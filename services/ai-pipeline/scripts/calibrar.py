"""Calibración de las métricas por objeto (cambio 5 del reporte de fidelidad) con renders etiquetados a mano.

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 ai-pipeline \
        python -m scripts.calibrar --foto mesas/prueba-mesas.jpg --insumos insumos-prueba.json --renders "reportes/renders/*.jpg"

1. `medir`: para cada render, re-segmenta las sillas (Grounding DINO con zoom + SAM), recorta cada una sobre gris
   neutro y la compara con la foto del catálogo (DINOv2 y SigLIP); mide el fondo (LPIPS, SSIM fuera de lo que se
   tocó) y la textura del mantel contra la muestra. Deja `datos/calidad/medidas.json` y hojas de recortes numerados
   (`datos/calidad/hoja-*.jpg`) para etiquetar a ojo.
2. Las etiquetas van en `datos/calidad/etiquetas.json`: {render: {"fondo": "bien|mal", "mantel": "bien|mal",
   "sillas": {"3": "bien|mal|no"}}} ("no" = el recorte no es una silla).
3. `umbrales`: con medidas + etiquetas, el umbral de cada métrica que mejor separa bien de mal (exactitud).
"""
import argparse
import glob
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from app.pipeline import color, metrics, place, render, stages
from app.pipeline import texture as tex
from scripts.fotos_reales import ZONES, load

OUT = "calidad"


def medir(root: Path, foto: str, insumos: str, patron: str) -> None:
    out = root / OUT
    out.mkdir(parents=True, exist_ok=True)
    photo = load(root / "fotos-reales" / foto)
    size = render.working_size(*photo.size)
    image = photo.resize(size, Image.Resampling.LANCZOS)
    d = stages.depth(image)
    dets = stages.detect(image, stages.zone_classes(ZONES[foto.split("/")[0]]))
    labels, _ = stages.compose((image.height, image.width), dets, stages.segment(image, dets), d)
    items = {i["category"]: i for i in json.loads((root / insumos).read_text(encoding="utf-8"))}
    silla, _, _ = tex.material(tex.fetch_texture(items["SILLERIA_MOBILIARIO"]["texture_url"]), "SILLERIA_MOBILIARIO")
    tela, _, _ = tex.material(tex.fetch_texture(items["MANTELERIA_TEXTILES"]["texture_url"]), "MANTELERIA_TEXTILES")
    objetos = np.isin(labels, [stages.CLASS_ID[c] for c in ("silla", "mantel", "mesa", "vajilla")])
    mantel = ndimage.binary_erosion(labels == stages.CLASS_ID["mantel"], iterations=6)
    files = [root / "fotos-reales" / foto] + sorted(Path(p) for p in glob.glob(str(root / patron)))
    medidas, recortes = {}, []
    for f in files:
        img = Image.open(f).convert("RGB").resize(size, Image.Resampling.LANCZOS)
        arr = np.asarray(img)
        sillas = place.instances(img, "silla", None)
        crops = [metrics._neutral_crop(arr, m) for m in sillas]
        ident = metrics.dino(crops + [silla]) if crops else np.zeros((1, 1))
        sig = tex.embed_images(crops + [silla]) if crops else np.zeros((1, 1))
        luz = next((k for k in color.GRADES if k.lower() in f.stem.lower()), "WARM")
        ref = color.grade(np.asarray(image), luz) if f.stem != Path(foto).stem else np.asarray(image)
        touched = objetos | np.logical_or.reduce(sillas or [objetos & False])
        fila = {"fondo": metrics.background(img, ref, touched), "mantel": metrics.texture(img, mantel, tela), "sillas": {}}
        for k, (m, c) in enumerate(zip(sillas, crops)):
            n = len(recortes)
            ys, xs = np.nonzero(m)
            fila["sillas"][str(n)] = {"dino": round(float(ident[k] @ ident[-1]), 3), "siglip": round(float(sig[k] @ sig[-1]), 3),
                                      "box": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]}
            recortes.append((n, f.stem, c))
        medidas[f.stem] = fila
        print(f.stem, len(sillas), "sillas", fila["fondo"], fila["mantel"])
    (out / "medidas.json").write_text(json.dumps(medidas, indent=1, ensure_ascii=False), encoding="utf-8")
    por_hoja = 40
    for h in range(0, len(recortes), por_hoja):
        hoja = Image.new("RGB", (8 * 170, 5 * 210), "white")
        dr = ImageDraw.Draw(hoja)
        for j, (n, stem, c) in enumerate(recortes[h:h + por_hoja]):
            c = c.copy()
            c.thumbnail((160, 180))
            x, y = (j % 8) * 170, (j // 8) * 210
            hoja.paste(c, (x + 5, y + 22))
            dr.text((x + 5, y + 2), f"{n} {stem.replace('prueba-mesas-', '')[:16]}", fill="black", font_size=13)
        hoja.save(out / f"hoja-{h // por_hoja + 1}.jpg", quality=88)


def umbrales(root: Path) -> None:
    medidas = json.loads((root / OUT / "medidas.json").read_text(encoding="utf-8"))
    etiquetas = json.loads((root / OUT / "etiquetas.json").read_text(encoding="utf-8"))

    def mejor(valores: list[tuple[float, bool]], mayor_es_bueno: bool) -> dict:
        if not valores or len({b for _, b in valores}) < 2:
            return {"n": len(valores), "nota": "faltan ejemplos buenos y malos"}
        cands = sorted({v for v, _ in valores})
        res = max(((sum((v >= t) == b if mayor_es_bueno else (v <= t) == b for v, b in valores) / len(valores), t) for t in cands))
        return {"umbral": res[1], "exactitud": round(res[0], 3), "n": len(valores), "buenos": sum(b for _, b in valores)}

    sillas = [(medidas[r]["sillas"][k], et["sillas"][k] == "bien") for r, et in etiquetas.items() for k in et.get("sillas", {})
              if et["sillas"][k] != "no" and k in medidas[r]["sillas"]]
    fondo = [(medidas[r]["fondo"], et["fondo"] == "bien") for r, et in etiquetas.items() if "fondo" in et]
    mantel = [(medidas[r]["mantel"]["texture_ratio"], et["mantel"] == "bien") for r, et in etiquetas.items() if "mantel" in et]
    out = {"identity_dino": mejor([(s["dino"], b) for s, b in sillas], True),
           "identity_siglip": mejor([(s["siglip"], b) for s, b in sillas], True),
           "lpips": mejor([(f["lpips"], b) for f, b in fondo], False), "ssim": mejor([(f["ssim"], b) for f, b in fondo], True),
           "texture_ratio": mejor(mantel, False)}
    (root / OUT / "umbrales.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("accion", choices=["medir", "umbrales"])
    p.add_argument("--datos", default="/datos", type=Path)
    p.add_argument("--foto", default="mesas/prueba-mesas.jpg")
    p.add_argument("--insumos", default="insumos-prueba.json")
    p.add_argument("--renders", default="reportes/renders/*-warm.jpg")
    a = p.parse_args()
    medir(a.datos, a.foto, a.insumos, a.renders) if a.accion == "medir" else umbrales(a.datos)
