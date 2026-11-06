"""Revisión visual de la vajilla por instancia (DEC 06/11/2026): piezas por tipo y la elipse de cada plato.

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 ai-pipeline \
        python -m scripts.vajilla_prueba --foto mesas/prueba-mesas.jpg
"""
import argparse
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw

from app.pipeline import render, tableware
from scripts.fotos_reales import load

COLORS = {"plato": (56, 189, 248), "copa": (250, 204, 21), "cubierto": (231, 111, 81), "servilleta": (167, 139, 250)}


def main(root: Path, foto: str) -> None:
    photo = load(root / "fotos-reales" / foto)
    image = photo.resize(render.working_size(*photo.size), Image.Resampling.LANCZOS)
    insts = tableware.instances(image)
    plates = tableware.plates(insts)
    print("piezas:", dict(Counter(i["kind"] for i in insts)), "· platos (uno por lugar):", len(plates))
    out = image.copy()
    d = ImageDraw.Draw(out)
    for i in insts:
        d.rectangle(i["box"], outline=COLORS[i["kind"]], width=2)
    for p in plates:
        e = p["ellipse"]
        d.ellipse([e["cx"] - e["a"], e["cy"] - e["a"], e["cx"] + e["a"], e["cy"] + e["a"]], outline=(255, 255, 255), width=1)
        mask = tableware.ellipse_mask((image.height, image.width), e)
        out.paste((255, 0, 255), mask=Image.fromarray(mask.astype("uint8") * 90))
    path = root / "reportes" / "renders" / f"{Path(foto).stem}-vajilla.jpg"
    out.save(path, quality=90)
    print("→", path)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--datos", default="/datos", type=Path)
    p.add_argument("--foto", required=True)
    a = p.parse_args()
    main(a.datos, a.foto)
