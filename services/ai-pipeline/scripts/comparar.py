"""Tira de comparación para revisar renders a ojo (regla de revisión de MrM: mirar cada render, no solo las métricas).

    python scripts/comparar.py salida.jpg foto.jpg render1.jpg [render2.jpg …] [--zoom x0,y0,x1,y1] [--etiquetas "A,B,…"]

Las coordenadas del zoom van en la escala del primer render (lado largo 1024). Corre fuera de Docker (solo Pillow).
"""
import argparse

from PIL import Image, ImageDraw


def main(out: str, images: list[str], zoom: str | None, labels: list[str] | None) -> None:
    ims = [Image.open(p).convert("RGB") for p in images]
    size = ims[1].size if len(ims) > 1 else ims[0].size
    ims = [im.resize(size) for im in ims]
    if zoom:
        box = tuple(int(v) for v in zoom.split(","))
        ims = [im.crop(box) for im in ims]
        scale = min(3.0, 900 / ims[0].height)
        ims = [im.resize((int(im.width * scale), int(im.height * scale))) for im in ims]
    w, h = ims[0].size
    strip = Image.new("RGB", (len(ims) * (w + 12) - 12, h + 40), "white")
    d = ImageDraw.Draw(strip)
    for i, im in enumerate(ims):
        strip.paste(im, (i * (w + 12), 40))
        d.text((i * (w + 12) + 6, 8), (labels[i] if labels and i < len(labels) else images[i].split("/")[-1]), fill="black", font_size=24)
    strip.save(out, quality=90)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("images", nargs="+")
    p.add_argument("--zoom")
    p.add_argument("--etiquetas")
    a = p.parse_args()
    main(a.out, a.images, a.zoom, a.etiquetas.split(",") if a.etiquetas else None)
