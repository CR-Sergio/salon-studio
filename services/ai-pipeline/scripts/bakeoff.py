"""Bake-off de motores de render (DEC 06/11/2026, docs/BAKEOFF_MOTORES.md). NO integra nada al producto.

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -v ./.env:/app/.env.bakeoff:ro \
        -e AI_WORKER=0 ai-pipeline python -m scripts.bakeoff --motores sdxl-s7,flux2-klein,qwen-2511,nano-banana-pro

Misma foto ("Prueba mesas"), mismo pedido (sillas Crossback de roble, mantel Velvet Terracota, platos de filo
dorado), mismas referencias (los recortes del catálogo) y MISMAS protecciones para todos, aplicadas después del motor:
fondo original fuera de las siluetas (objetos de la foto + sillas que dibujó el motor), platos del catálogo por
homografía sobre los platos reales, copas originales con matting encima, servilletas y cubiertos originales encima.
Mide: fondo que el motor cambió por su cuenta (LPIPS/SSIM del resultado CRUDO fuera de las siluetas), sillas
detectadas, identidad de cada silla contra el catálogo (regla calibrada: SigLIP ≥ 0.743 o DINOv2 ≥ 0.626), tiempo y
costo. Si las sillas miran a la mesa y si tienen sombra se juzga MIRANDO la imagen (no hay métrica confiable).
Llaves en .env: FAL_KEY (fal.ai). Si falta, ese motor se salta y se dice.
"""
import argparse
import base64
import io
import json
import os
import time
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

from app.pipeline import matting, metrics, normalized, place, render, stages, tableware
from app.pipeline import texture as tex
from scripts.fotos_reales import ZONES, load

ENGINES = {  # precios oficiales de fal.ai consultados el 06/11/2026 (páginas de cada modelo)
    "flux2-klein": {"endpoint": "fal-ai/flux-2/klein/4b/edit", "price": ("mp", 0.01), "license": "Apache-2.0 (tarjeta de HF)"},
    "qwen-2511": {"endpoint": "fal-ai/qwen-image-edit-2511", "price": ("mp", 0.03), "license": "Apache-2.0 (tarjeta de HF)"},
    "nano-banana-pro": {"endpoint": "fal-ai/nano-banana-pro/edit", "price": ("img", 0.15), "license": "API de Google vía fal: uso comercial permitido; SynthID"},
}
PROMPT = ("Image 1 is a real photo of an event venue. Replace every gold chiavari chair with the wooden cross-back chair "
          "shown in image 2 (same oak wood, same X-shaped backrest, rattan seat). Keep exactly the same number of chairs, in "
          "the same positions, each chair facing the table, with natural contact shadows on the grass. Replace the white "
          "marble tabletop with a smooth terracotta velvet tablecloth like image 3, draping over the table edges. Keep the "
          "plates, napkins, cutlery and glasses where they are. Do not change the walls, hedge, grass, sky, table legs, "
          "camera angle or framing. Photorealistic photo.")
LIGHT = "NATURAL_DAY"  # luz más neutra del SRS para SDXL; los motores por API no reciben preset


def env_key(name: str) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    f = Path("/app/.env.bakeoff")
    for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
        k, sep, v = line.partition("=")
        if sep and k.strip() == name and v.strip():
            return v.strip()
    return None


def data_uri(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def call_fal(endpoint: str, key: str, refs: list[Image.Image]) -> tuple[Image.Image, float]:
    t0 = time.perf_counter()
    r = httpx.post(f"https://fal.run/{endpoint}", headers={"Authorization": f"Key {key}"}, timeout=600,
                   json={"prompt": PROMPT, "image_urls": [data_uri(i) for i in refs], "num_images": 1})
    r.raise_for_status()
    url = r.json()["images"][0]["url"]
    img = Image.open(io.BytesIO(httpx.get(url, timeout=120).content)).convert("RGB")
    return img, time.perf_counter() - t0


def protect(raw: Image.Image, image: Image.Image, objects: np.ndarray, insts: list[dict], plate_patch: Image.Image) -> Image.Image:
    """Las mismas protecciones del pipeline, sobre el resultado de cualquier motor."""
    chairs = place.instances(raw, "silla", None)
    allowed = render.dilate(objects | np.logical_or.reduce(chairs or [objects & False]), 12)
    a = render.feather(allowed, 3)[..., None]
    orig = np.asarray(image, np.float32)
    out = orig * (1 - a) + np.asarray(raw, np.float32) * a
    src = tableware.sample_ellipse(plate_patch)
    for p in tableware.plates(insts):  # platos del catálogo por homografía, del tamaño y en el lugar de los reales
        rgb, al = tableware.warp(plate_patch, src, p["ellipse"], image.size)
        out = out * (1 - al[..., None]) + rgb.astype(np.float32) * al[..., None]
    keep = np.logical_or.reduce([i["mask"] for i in insts if i["kind"] in ("servilleta", "cubierto")] or [objects & False])
    out = np.where(keep[..., None], orig, out)
    ga, _ = matting.alphas(image, [i["mask"] for i in insts if i["kind"] == "copa"])
    out = out * (1 - ga[..., None]) + orig * ga[..., None]
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))


def measure(final: Image.Image, chair_ref: Image.Image) -> dict:
    sillas = place.instances(final, "silla", None)
    arr = np.asarray(final)
    crops = [metrics._neutral_crop(arr, m) for m in sillas]
    out = {"sillas_detectadas": len(sillas), "identidad": []}
    if crops:
        d, s = metrics.dino(crops + [chair_ref]), tex.embed_images(crops + [chair_ref])
        for dd, ss in zip(d[:-1] @ d[-1], s[:-1] @ s[-1]):
            ok = ss >= metrics.THRESHOLDS["identity_siglip"] or dd >= metrics.THRESHOLDS["identity_dino"]
            out["identidad"].append({"siglip": round(float(ss), 3), "dino": round(float(dd), 3), "ok": bool(ok)})
    out["sillas_que_pasan"] = sum(i["ok"] for i in out["identidad"])
    return out


def main(root: Path, motores: list[str]) -> None:
    out_dir = root / "reportes" / "bakeoff"
    out_dir.mkdir(parents=True, exist_ok=True)
    photo = load(root / "fotos-reales" / "mesas/prueba-mesas.jpg")
    size = render.working_size(*photo.size)
    image = photo.resize(size, Image.Resampling.LANCZOS)
    depth = stages.depth(image)
    dets = stages.detect(image, stages.zone_classes(ZONES["mesas"]))
    labels, classes = stages.compose((image.height, image.width), dets, stages.segment(image, dets), depth)
    objects = np.isin(labels, [stages.CLASS_ID[c] for c in ("silla", "mantel", "mesa", "vajilla")])
    insts = tableware.instances(image)
    items = {i["category"]: i for i in json.loads((root / "insumos-prueba.json").read_text(encoding="utf-8"))}
    refs = {cat: tex.material(tex.fetch_texture(it["texture_url"]), cat)[0] for cat, it in items.items()}
    chair_ref, cloth_ref, plate_ref = refs["SILLERIA_MOBILIARIO"], refs["MANTELERIA_TEXTILES"], refs["VAJILLA_CRISTALERIA"]
    image.save(out_dir / "0-foto.jpg", quality=92)
    resultados = {"foto": {"medidas": measure(image, chair_ref)}}
    key = env_key("FAL_KEY")
    for m in motores:
        r: dict = {}
        if m == "sdxl-s7":  # (a) pipeline del SRS con la generación de sillas del Sprint 7 y todas las protecciones
            render.CHAIR_MODE = "sprint7"
            files = {"raw": photo, "seg": Image.fromarray(labels), "depth": Image.fromarray((normalized(depth) * 255).astype(np.uint8))}
            files.update({f"p-{k}": v for k, v in refs.items()})
            up = {}
            render.fetch_image = lambda url: files[url].convert("RGB")
            render.put = lambda url, data, ct: up.__setitem__(url, data)
            payload = {"render_id": "bakeoff", "seed": 1234, "lighting_preset": LIGHT, "upload_url": "out",
                       "items": [{**{k: v for k, v in it.items() if k != "texture_url"}, "patch_url": f"p-{it['category']}"} for it in items.values()],
                       "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth",
                                 "class_ids": {n: c["id"] for n, c in classes.items() if not c["protected"]}}}
            t0 = time.perf_counter()
            res = render.render(payload)
            final = Image.open(io.BytesIO(up["out"])).convert("RGB")
            r.update(segundos=round(time.perf_counter() - t0, 1), costo_usd="0 (GPU propia; GTX 1660)", fondo_crudo="idéntico por construcción",
                     motor="SDXL-Lightning + ControlNet Union + IP-Adapter (GTX 1660)", avisos=[w["code"] for w in res["warnings"]])
        else:
            e = ENGINES[m]
            if not key:
                print(f"{m}: SALTADO — falta FAL_KEY en .env")
                resultados[m] = {"saltado": "falta FAL_KEY en .env"}
                continue
            try:
                raw, secs = call_fal(e["endpoint"], key, [image, chair_ref, cloth_ref])
            except httpx.HTTPError as exc:
                print(f"{m}: ERROR {type(exc).__name__} {getattr(getattr(exc, 'response', None), 'status_code', '')}")
                resultados[m] = {"error": type(exc).__name__}
                continue
            raw.save(out_dir / f"{m}-crudo.jpg", quality=92)
            mp = raw.width * raw.height / 1e6
            unit, price = e["price"]
            raw_w = raw.resize(size, Image.Resampling.LANCZOS)
            r.update(segundos=round(secs, 1), costo_usd=round(price * (mp if unit == "mp" else 1), 4), salida=f"{raw.width}x{raw.height}",
                     motor=e["endpoint"], licencia=e["license"],
                     fondo_crudo=metrics.background(raw_w, np.asarray(image), render.dilate(objects, 12)))
            final = protect(raw_w, image, objects, insts, plate_ref)
        final.save(out_dir / f"{m}.jpg", quality=92)
        r["medidas"] = measure(final, chair_ref)
        resultados[m] = r
        print(m, json.dumps({k: v for k, v in r.items() if k != "medidas"}, ensure_ascii=False, default=str),
              "· sillas", r["medidas"]["sillas_detectadas"], "· pasan identidad", r["medidas"]["sillas_que_pasan"])
    (out_dir / "resultados.json").write_text(json.dumps(resultados, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--datos", default="/datos", type=Path)
    p.add_argument("--motores", default="sdxl-s7,flux2-klein,qwen-2511,nano-banana-pro")
    a = p.parse_args()
    main(a.datos, a.motores.split(","))
