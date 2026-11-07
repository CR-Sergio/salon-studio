"""Prueba del render con una foto real de datos/fotos-reales/, sin pasar por core-api.

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 ai-pipeline \
        python -m scripts.render_prueba --foto mesas/prueba-mesas.jpg --insumos insumos-prueba.json --luces WARM,AMBER,RGB_PARTY,NATURAL_DAY

`insumos.json` (en datos/): [{"id", "name", "category", "candidates": [...], "texture_url", "mode"?}]. Deja en
datos/reportes/renders/: el parche de cada insumo (lo que ve el IP-Adapter), un render por luz, la tira antes/después
con todas las luces y un JSON con tiempos, verificaciones de color y el cambio fuera de las máscaras.
"""
import argparse
import io
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.pipeline import color, normalized, render, stages
from app.pipeline import texture as tex
from scripts.fotos_reales import ZONES, load


def main(root: Path, foto: str, insumos: str, luces: list[str], level: str, tag: str) -> None:
    out_dir = root / "reportes" / "renders"
    out_dir.mkdir(parents=True, exist_ok=True)
    photo = load(root / "fotos-reales" / foto)
    zone = ZONES[foto.split("/")[0]]
    # pasos 1 y 2 igual que el pre-proceso (profundidad y máscaras de esta foto)
    depth = stages.depth(photo)
    dets = stages.detect(photo, stages.zone_classes(zone))
    labels, classes = stages.compose((photo.height, photo.width), dets, stages.segment(photo, dets), depth)
    files = {"raw": photo, "seg": Image.fromarray(labels), "depth": Image.fromarray((normalized(depth) * 255).astype(np.uint8))}
    items = json.loads((root / insumos).read_text(encoding="utf-8"))
    for it in items:  # paso 3 una sola vez (como EMBED_ITEM al dar de alta el insumo)
        p, hex_color, how = tex.material(tex.fetch_texture(it.pop("texture_url")), it["category"])
        files[f"patch-{it['id']}"] = p
        p.save(out_dir / f"parche-{it['name'].split()[0].lower()}.jpg", quality=90)
        it.update(patch_url=f"patch-{it['id']}", color=hex_color)
        print(f"parche {it['name']}: {how} · color {hex_color} ({color.color_name(hex_color)})")
    uploads = {}
    render.fetch_image = lambda url: files[url].convert("RGB")
    render.put = lambda url, data, ct: uploads.__setitem__(url, data)
    stem = Path(foto).stem
    runs, finals = [], []
    for luz in luces:
        payload = {"render_id": "prueba", "seed": 1234, "lighting_preset": luz, "level": level, "upload_url": "out", "upload_4k_url": "out4k",
                   "items": items, "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth",
                                             "class_ids": {n: c["id"] for n, c in classes.items() if not c["protected"]}}}
        t0 = time.perf_counter()
        result = render.render(payload)
        result["total_ms"] = round((time.perf_counter() - t0) * 1000)
        final = Image.open(io.BytesIO(uploads["out"])).convert("RGB")
        # verificación: fuera de lo repintado (con 16 px de margen por el JPEG) la imagen es la foto con la luz del preset
        size = final.size
        lab = np.asarray(Image.fromarray(labels).resize(size, Image.Resampling.NEAREST))
        touched = np.zeros(lab.shape, bool)
        for a in result["assignments"]:
            touched |= lab == a["class_id"]
        fuera = ~render.dilate(touched, 60)  # la caída y el centro de mesa salen de la clase: margen amplio
        graded = color.grade(np.asarray(photo.resize(size, Image.Resampling.LANCZOS)), luz).astype(np.int16)
        result["fuera_mae"] = round(float(np.abs(np.asarray(final, np.int16)[fuera] - graded[fuera]).mean()), 2)
        runs.append(result)
        finals.append((luz, final))
        final.save(out_dir / f"{stem}-{tag}-{luz.lower()}.jpg", quality=92)
        print(f"{luz}: total {result['total_ms']} ms · difusión {result['diffusion_ms']} ms · escalado {result['upscale_ms']} ms · "
              f"modo {result['memory_mode']} · color {[(c['class'], c['delta_before'], c['delta']) for c in result['color_checks']]} · "
              f"objetos {[(o.get('identity_siglip'), o.get('top_shift'), o['ok']) for r in result.get('object_checks', {}).values() for o in r]} · "
              f"fondo {result.get('background_check')} · textura {result.get('texture_check')} · checks_ok {result.get('checks_ok')} · "
              f"vajilla {result['tableware_check']} · fuera MAE {result['fuera_mae']} · avisos {[w['code'] for w in result['warnings']]}")
    limpias = sorted((p for p in render.erase.CACHE.glob("*.png") if not p.stem.endswith("-depth")), key=lambda p: p.stat().st_mtime)
    if limpias:  # cambio 2: la foto limpia (sin lo que se reemplaza) que usó el render
        Image.open(limpias[-1]).convert("RGB").save(out_dir / f"{stem}-{tag}-limpia.jpg", quality=90)
    before = photo.resize(finals[0][1].size)
    tiles = [("Foto real", before)] + finals
    w, h = before.size
    strip = Image.new("RGB", (len(tiles) * (w + 16) - 16, h + 48), (255, 255, 255))
    draw = ImageDraw.Draw(strip)
    for i, (name, im) in enumerate(tiles):
        strip.paste(im, (i * (w + 16), 48))
        draw.text((i * (w + 16) + 8, 12), name, fill=(0, 0, 0), font_size=28)
    strip.save(out_dir / f"{stem}-{tag}-luces.jpg", quality=88)
    (out_dir / f"{stem}-{tag}.json").write_text(json.dumps(runs, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--datos", default="/datos", type=Path)
    p.add_argument("--foto", required=True)
    p.add_argument("--insumos", required=True)
    p.add_argument("--luces", default="WARM")
    p.add_argument("--nivel", default="PREVIEW")
    p.add_argument("--tag", default="calidad")
    a = p.parse_args()
    main(a.datos, a.foto, a.insumos, a.luces.split(","), a.nivel, a.tag)
