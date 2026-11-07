"""Bake-off de motores, todo GRATIS (MrM 07/11/2026, docs/BAKEOFF_MOTORES.md). NO integra nada al producto.

    docker compose run --rm --no-deps -v ./datos:/datos -v ./services/ai-pipeline:/app -e AI_WORKER=0 -e PYTHONPATH=/app \
        ai-pipeline python -m scripts.bakeoff {preparar|sdxl|proteger|tira}

preparar  detecta, limita a la mesa del frente y sus sillas, y deja las entradas (foto, una referencia por elemento,
          instrucción en inglés) en /datos/kaggle-dataset/ para el dataset PRIVADO de Kaggle.
sdxl      motor a: el pipeline del SRS en la GTX 1660 (sillas Sprint 7 + ControlNet Depth, zoom por objeto, IP-Adapter
          Plus, color Lab, Vestir/Reestilizar).
proteger  motores b y c (salidas de Kaggle en /datos/reportes/bakeoff/kaggle/): las mismas protecciones para los tres
          (fuera de lo editable, la foto original con la luz WARM; en Reestilizar lo editable incluye los reflejos en el
          piso bajo lo reemplazado; copas no pedidas con matting, solo Reestilizar) y las mismas medidas calibradas.
tira      Foto | a | b | c por foto.
"""
import io
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from app.pipeline import color, matting, metrics, normalized, place, render, setting, stages, tableware
from app.pipeline import texture as tex
from scripts.fotos_reales import load

DATOS = Path("/datos")
OUT = DATOS / "reportes" / "bakeoff"
ENTRADA = DATOS / "kaggle-dataset"
LIGHT = "WARM"
FOTOS = {"vestir": "salon-base-01-x4.jpg", "reestilizar": "salon-interior-01-x4.jpg"}
# Muestras de docs/CATALOGO_DEMO_FUENTES.md. Recorte fijo (x0, y0, x1, y1 en fracciones) MIRANDO cada foto: el recorte
# automático (tex.material) daba un parche de la tela sin el aro, la taza dorada en vez de los cubiertos y pétalos sueltos.
LOCAL = {"servilleta": ("Servilleta de tela con aro metálico", "MANTELERIA_TEXTILES", "servilleta-aro.jpg", (0.0, 0.36, 1.0, 0.96)),
         "cubierto": ("Cubertería dorada", "VAJILLA_CRISTALERIA", "cuberteria-dorada.jpg", (0.43, 0.28, 0.75, 0.64)),
         "copa": ("Copa de cristal con filo de oro", "VAJILLA_CRISTALERIA", "copa-filo-oro.jpg", None),
         "centro": ("Centro bajo cilíndrico con rosas pastel", "DISENO_FLORAL", "centro-rosas-pastel.jpg", (0.25, 0.0, 0.7, 0.8))}
SHEET = ["mantel", "plato", "servilleta", "cubierto", "copa", "centro"]  # imagen 3: una celda por elemento (3×2)
CELLS = ["top-left", "top-middle", "top-right", "bottom-left", "bottom-middle", "bottom-right"]
# Alcance del pedido ("solo la mesa del frente y sus sillas"), fijado MIRANDO las dos fotos (datos/reportes/bakeoff/
# editable-*.jpg): una silla entra si su centro (x, y normalizados) cumple la regla. Con reglas automáticas por
# profundidad entraban sillas de las mesas de atrás (Vestir) o se perdían las del lado lejano de la mesa (Reestilizar).
SCOPE = {"vestir": lambda x, y: y >= 0.6 or (x >= 0.8 and y >= 0.47),
         "reestilizar": lambda x, y: 0.2 <= x <= 0.82 and y >= 0.395}
LIFT = 0.25  # lo que se para sobre la mesa (copas, centro): hasta 25 % de la altura de la mesa por encima de la cubierta
REFLECTION = 0.4  # el reflejo en el piso: hasta 40 % de la altura del objeto
PROMPT = {
    "vestir": ("Image 1 is a real photo of an event hall. Edit ONLY the large table in the foreground and its chairs. Replace each "
               "of its chairs with the wooden cross-back chair of image 2 (aged oak wood, X-shaped backrest), keeping exactly the "
               "same number of chairs in the same positions, each facing the table. Cover that table with the smooth terracotta "
               "velvet tablecloth shown in image 3 {mantel}, draping to the floor. In front of each chair set one place setting at "
               "realistic scale: the gold-rim charger plate ({plato}), the folded cloth napkin with a metal ring ({servilleta}), "
               "gold cutlery on both sides of the plate ({cubierto}) and one gold-rim crystal wine glass ({copa}) above the plate. "
               "Put one low cylindrical centerpiece with pastel roses ({centro}) in the center of the table. Warm lighting. Do not "
               "change anything else: keep the other tables and chairs, the floor, walls, ceiling, camera angle and framing exactly "
               "as in image 1. Photorealistic photo."),
    "reestilizar": ("Image 1 is a real photo of a decorated event hall. Edit ONLY the table in the foreground and its chairs. Replace "
                    "each of its chairs with the wooden cross-back chair of image 2 (aged oak wood, X-shaped backrest), keeping exactly "
                    "the same number of chairs in the same positions. Replace its tablecloth with the smooth terracotta velvet "
                    "tablecloth shown in image 3 {mantel}. Keep the same place settings in the same positions but replace each plate "
                    "with the gold-rim charger plate ({plato}), each napkin with the folded cloth napkin with a metal ring "
                    "({servilleta}), the cutlery with gold cutlery ({cubierto}) and the glasses with gold-rim crystal wine glasses "
                    "({copa}). Replace the existing centerpiece with one low cylindrical centerpiece with pastel roses ({centro}). Keep "
                    "the reflections on the glossy floor consistent with the new chairs and tablecloth. Warm lighting. Do not change "
                    "anything else: keep the other tables and chairs, the floor, walls, ceiling, camera angle and framing exactly as in "
                    "image 1. Photorealistic photo."),
}


def items() -> dict[str, dict]:
    """El pedido de prueba: silla, mantel y plato del catálogo demo (insumos-prueba.json) y las 4 muestras de Vestir."""
    base = {i["category"]: i for i in json.loads((DATOS / "insumos-prueba.json").read_text(encoding="utf-8"))}
    out = {"silla": base["SILLERIA_MOBILIARIO"], "mantel": base["MANTELERIA_TEXTILES"], "plato": base["VAJILLA_CRISTALERIA"]}
    for k, (name, cat, f, box) in LOCAL.items():
        out[k] = {"id": k, "name": name, "category": cat, "file": str(DATOS / "catalogo-demo" / f), "box": box}
    for k, it in out.items():
        if it.get("box"):
            src = Image.open(it["file"]).convert("RGB")
            x0, y0, x1, y1 = it["box"]
            crop = src.crop((round(x0 * src.width), round(y0 * src.height), round(x1 * src.width), round(y1 * src.height)))
            side = max(crop.size)
            sq = Image.new("RGB", (side, side), (tex.NEUTRAL,) * 3)
            sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
            it["patch"], it["color"] = sq.resize((512, 512), Image.Resampling.LANCZOS), color.dominant(np.asarray(crop))
            continue
        src = Image.open(it["file"]).convert("RGB") if "file" in it else tex.fetch_texture(it["texture_url"])
        it["patch"], it["color"], _ = tex.material(src, it["category"])
    return out


def payload_items(its: dict, mode: str) -> list[dict]:
    """Vestir: la vajilla se COLOCA (SET) sobre la mesa; Reestilizar: REEMPLAZA la que hay. El centro se agrega (ADD; en
    Reestilizar el render borra el existente)."""
    out = []
    for k, it in its.items():
        if k == "silla":
            cand, m = ["silla"], "REPLACE"
        elif k == "mantel":
            cand, m = ["mantel", "mesa"], "REPLACE"
        elif k == "centro":
            cand, m = ["mantel", "mesa"], "ADD"
        else:
            cand, m = (["mantel", "mesa"], "SET") if mode == "vestir" else (["vajilla"], "REPLACE")
        out.append({"id": k, "name": it["name"], "category": it["category"], "candidates": cand, "mode": m,
                    "color": it["color"], "patch_url": f"p-{k}"})
    return out


def front_table(labels: np.ndarray) -> np.ndarray:
    on_table = [stages.CLASS_ID[c] for c in ("mantel", "mesa", "centro")] + list(stages.TABLEWARE_IDS)  # la vajilla tapa la cubierta
    lab, n = ndimage.label(np.isin(labels, on_table))
    return lab == 1 + int(np.argmax(ndimage.sum(lab > 0, lab, range(1, n + 1)))) if n else labels < 0


def scope(image: Image.Image, labels: np.ndarray, mode: str) -> tuple[np.ndarray, list[np.ndarray], np.ndarray]:
    """Solo la mesa del frente y sus sillas: lo demás (otras mesas, sillas, vajilla, caminos) pasa a "fondo" (protegido)."""
    table = front_table(labels)
    h, w = labels.shape
    chairs = [m for m in place.instances(image, "silla", labels)
              if SCOPE[mode](np.nonzero(m)[1].mean() / w, np.nonzero(m)[0].mean() / h)]
    zone = render.dilate(render.table_top(table), 12)
    out = labels.copy()
    fondo = stages.CLASS_ID["fondo"]
    out[(labels == stages.CLASS_ID["silla"]) & ~np.logical_or.reduce(chairs or [table & False])] = fondo
    out[np.isin(labels, [stages.CLASS_ID["mantel"], stages.CLASS_ID["mesa"]]) & ~table] = fondo
    out[np.isin(labels, list(stages.TABLEWARE_IDS) + [stages.CLASS_ID["centro"], stages.CLASS_ID["camino"]]) & ~zone] = fondo
    if mode == "vestir":  # A09: la foto de Vestir es la mesa vacía; lo débil que se detectó sobre ella es mantel (no "Mesa montada")
        out[np.isin(out, list(stages.TABLEWARE_IDS) + [stages.CLASS_ID["centro"], stages.CLASS_ID["camino"]]) & zone] = stages.CLASS_ID["mantel"]
    return out, chairs, table


def mirror(mask: np.ndarray) -> np.ndarray:
    """Reflejo en el piso brillante: la máscara volteada sobre su fila más baja (el contacto con el piso)."""
    rows = np.nonzero(mask.any(1))[0]
    if not len(rows):
        return mask
    bottom, h = rows[-1], mask.shape[0]
    out = np.zeros_like(mask)
    dst = np.arange(bottom + 1, min(h, bottom + 1 + int(REFLECTION * (bottom - rows[0]))))
    out[dst] = mask[2 * bottom - dst]
    return out


def editable(labels: np.ndarray, chairs: list[np.ndarray], table: np.ndarray, mode: str) -> np.ndarray:
    """Lo que el pedido puede cambiar: sillas, mesa con su caída, lo que se para sobre ella (copas, centro) y, en
    Reestilizar, los reflejos en el piso bajo lo reemplazado."""
    top = render.table_top(table)
    ys = np.nonzero(top.any(1))[0]
    up = top.copy()
    for k in range(1, int(LIFT * (ys[-1] - ys[0])) + 1, 2):  # centro de mesa y copas: hacia arriba de la cubierta
        up[:-k] |= top[k:]
    reg = np.logical_or.reduce(chairs + [up])
    if mode == "reestilizar":
        floor = labels == stages.CLASS_ID["piso"]
        reg |= np.logical_or.reduce([mirror(m) for m in chairs + [top]]) & render.dilate(floor, 4)
    return render.dilate(reg, 12)


def sheet(its: dict) -> Image.Image:
    cell = 384
    out = Image.new("RGB", (cell * 3, cell * 2), (255, 255, 255))
    for i, k in enumerate(SHEET):
        out.paste(its[k]["patch"].resize((cell - 8, cell - 8), Image.Resampling.LANCZOS), ((i % 3) * cell + 4, (i // 3) * cell + 4))
    return out


def preparar() -> None:
    its = items()
    if (OUT / "escena-vestir.npz").exists() and "--refs" in sys.argv:  # solo rehacer las referencias
        sheet(its).save(ENTRADA / "ref-hoja.jpg", quality=95)
        its["silla"]["patch"].save(ENTRADA / "ref-silla.jpg", quality=95)
        return
    ENTRADA.mkdir(parents=True, exist_ok=True)
    sheet(its).save(ENTRADA / "ref-hoja.jpg", quality=95)
    its["silla"]["patch"].save(ENTRADA / "ref-silla.jpg", quality=95)
    prompts = {m: PROMPT[m].format(**{k: f"image 3, {c}" for k, c in zip(SHEET, CELLS)}) for m in FOTOS}
    for mode, f in FOTOS.items():
        photo = load(DATOS / "fotos-reales" / "mesas" / f)
        image = photo.resize(render.working_size(*photo.size), Image.Resampling.LANCZOS)
        depth = stages.depth(image)
        dets = stages.detect(image, stages.zone_classes("MESAS"))
        labels, classes = stages.compose((image.height, image.width), dets, stages.segment(image, dets), depth)
        labels, chairs, table = scope(image, labels, mode)
        image.save(ENTRADA / f"foto-{mode}.png")
        np.savez_compressed(OUT / f"escena-{mode}.npz", labels=labels, depth=depth, table=table, chairs=np.array(chairs),
                            editable=editable(labels, chairs, table, mode))
        Image.fromarray(np.where(editable(labels, chairs, table, mode)[..., None], np.asarray(image), np.asarray(image) // 3)).save(OUT / f"editable-{mode}.jpg")
        print(mode, image.size, "sillas en alcance", len(chairs), "clases", sorted(classes))
    (ENTRADA / "instrucciones.json").write_text(json.dumps(prompts, indent=1, ensure_ascii=False), encoding="utf-8")


MATCH_IOU = 0.3  # una silla del resultado "es" la silla de la foto si se traslapan al menos 30 %


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / max((a | b).sum(), 1))


def measure(final: Image.Image, scene: dict, its: dict, mode: str, photo: Image.Image) -> dict:
    """Medidas calibradas por objeto (metrics.THRESHOLDS), solo en la mesa del frente (revisión mle-reviewer 07/11/2026):
    cada silla esperada (las de la foto) se empareja con la detectada que más se le traslapa; las detectadas en el alcance
    sin pareja son sobrantes. Identidad sobre las emparejadas, como pasan/esperadas. Platos sobre esperados. El mantel,
    en su caída visible (sin vajilla ni sillas encima)."""
    h, w = scene["labels"].shape
    det = [m for m in place.instances(final, "silla", None) if (m & scene["editable"]).sum() > 0.8 * m.sum()
           and SCOPE[mode](np.nonzero(m)[1].mean() / w, np.nonzero(m)[0].mean() / h)]
    pairs, used = [], set()
    for c in scene["chairs"]:
        best = max(((i, _iou(c, m)) for i, m in enumerate(det) if i not in used), key=lambda t: t[1], default=(None, 0.0))
        if best[0] is not None and best[1] >= MATCH_IOU:
            used.add(best[0])
            pairs.append(det[best[0]])
    arr = np.asarray(final)
    ok = []
    if pairs:
        ref = its["silla"]["patch"]
        crops = [metrics._neutral_crop(arr, m) for m in pairs]
        d, s_ = metrics.dino(crops + [ref]), tex.embed_images(crops + [ref])
        ok = [bool(ss >= metrics.THRESHOLDS["identity_siglip"] or dd >= metrics.THRESHOLDS["identity_dino"]) for dd, ss in zip(d[:-1] @ d[-1], s_[:-1] @ s_[-1])]
    top = render.table_top(scene["table"])

    def plates(img: Image.Image) -> int:
        return sum(top[int(p["ellipse"]["cy"]), int(p["ellipse"]["cx"])] for p in tableware.plates(tableware.instances(img)))

    face, _ = setting.top_face(top)
    drape = top & ~face & ~render.dilate(np.logical_or.reduce(scene["chairs"] or [top & False]), 6)
    target = color.rgb_to_lab(color.grade(color.hex_rgb(its["mantel"]["color"])[None, None], LIGHT))[0, 0]
    n = len(scene["chairs"])
    return {"sillas_esperadas": n, "emparejadas": len(pairs), "faltantes": n - len(pairs), "sobrantes": len(det) - len(pairs),
            "pasan_identidad": f"{sum(ok)}/{n}",
            "platos": f"{plates(final)}/{n if mode == 'vestir' else plates(photo)}",
            "mantel_caida_delta_lab": round(color.delta(np.median(color.rgb_to_lab(arr)[drape], axis=0), target), 1) if drape.sum() > 200 else None}


def medir() -> None:
    """Vuelve a medir los 6 resultados (y el crudo de b y c) con las medidas corregidas, sin volver a generar."""
    its = items()
    res = _load_results()
    for mode in FOTOS:
        scene = _scene(mode)
        photo = Image.open(ENTRADA / f"foto-{mode}.png").convert("RGB")
        for k in ("a", "qwen", "flux"):
            out = {"final": measure(Image.open(OUT / f"{k}-{mode}.jpg").convert("RGB"), scene, its, mode, photo)}
            raw = OUT / "kaggle" / f"{k}-{mode}.png"
            if raw.exists():
                out["crudo"] = measure(Image.open(raw).convert("RGB").resize(photo.size, Image.Resampling.LANCZOS), scene, its, mode, photo)
            res.setdefault("medidas_v2", {})[f"{k}-{mode}"] = out
            print(f"{k}-{mode}", json.dumps(out, ensure_ascii=False))
    res["medidas_v2"]["foto"] = {m: measure(Image.open(ENTRADA / f"foto-{m}.png").convert("RGB"), _scene(m), its, m,
                                            Image.open(ENTRADA / f"foto-{m}.png").convert("RGB")) for m in FOTOS}
    print("foto", json.dumps(res["medidas_v2"]["foto"], ensure_ascii=False))
    _save_results(res)


def _scene(mode: str) -> dict:
    z = np.load(OUT / f"escena-{mode}.npz")
    return {"labels": z["labels"], "depth": z["depth"], "table": z["table"], "chairs": list(z["chairs"]), "editable": z["editable"]}


def sdxl() -> None:
    its = items()
    res = _load_results()
    render.CHAIR_MODE = "sprint7"
    for mode in FOTOS:
        scene = _scene(mode)
        image = Image.open(ENTRADA / f"foto-{mode}.png").convert("RGB")
        files = {"raw": image, "seg": Image.fromarray(scene["labels"]),
                 "depth": Image.fromarray((normalized(scene["depth"]) * 255).astype(np.uint8))}
        files.update({f"p-{k}": it["patch"] for k, it in its.items()})
        up = {}
        render.fetch_image = lambda url: files[url].convert("RGB")
        render.put = lambda url, data, ct: up.__setitem__(url, data)
        payload = {"render_id": f"bakeoff-{mode}", "seed": 1234, "lighting_preset": LIGHT, "upload_url": "out",
                   "items": payload_items(its, mode),
                   "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth",
                             "class_ids": {n: c for n, c in stages.CLASS_ID.items() if n not in ("fondo", "piso")}}}
        t0 = time.perf_counter()
        out = render.render(payload)
        final = Image.open(io.BytesIO(up["out"])).convert("RGB")
        final.save(OUT / f"a-{mode}.jpg", quality=92)
        res[f"a-{mode}"] = {"segundos": round(time.perf_counter() - t0, 1), "donde": f"local, {out.get('gpu')}", "horas_gpu_kaggle": 0,
                            "avisos": [w["code"] for w in out["warnings"]], "checks_ok": out["checks_ok"],
                            "color": out["color_checks"], "fondo": out["background_check"],
                            "medidas": measure(final, scene, its, mode, image)}
        print(f"a-{mode}", json.dumps(res[f"a-{mode}"], ensure_ascii=False, default=str))
        _save_results(res)


def protect(raw: Image.Image, image: Image.Image, scene: dict, mode: str, replaced: frozenset = frozenset(LOCAL) | {"plato"}) -> Image.Image:
    """Las protecciones del pipeline sobre la salida de otro motor: fuera de lo editable, la foto original con la luz del
    preset; en Reestilizar, las copas que el pedido no cambia van encima con su alfa (aquí el pedido cambia las copas)."""
    graded = color.grade(np.asarray(image), LIGHT).astype(np.float32)
    a = render.feather(scene["editable"], 4)[..., None]
    out = graded * (1 - a) + np.asarray(raw, np.float32) * a
    if mode == "reestilizar" and "copa" not in replaced:
        glasses = [i["mask"] for i in tableware.instances(image) if i["kind"] == "copa"]
        ga, _ = matting.alphas(image, glasses)
        out = out * (1 - ga[..., None]) + graded * ga[..., None]
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))


def proteger() -> None:
    its = items()
    res = _load_results()
    meta = json.loads((OUT / "kaggle" / "tiempos.json").read_text(encoding="utf-8"))
    for f in sorted((OUT / "kaggle").glob("*-*.png")):
        motor, mode = f.stem.rsplit("-", 1)
        scene = _scene(mode)
        image = Image.open(ENTRADA / f"foto-{mode}.png").convert("RGB")
        raw = Image.open(f).convert("RGB").resize(image.size, Image.Resampling.LANCZOS)
        graded = color.grade(np.asarray(image), LIGHT)
        final = protect(raw, image, scene, mode)
        final.save(OUT / f"{motor}-{mode}.jpg", quality=92)
        res[f"{motor}-{mode}"] = {**meta.get(f.stem, {}), "fondo_crudo": metrics.background(raw, graded, scene["editable"]),
                                  "medidas": measure(final, scene, its, mode, image)}
        print(f.stem, json.dumps(res[f"{motor}-{mode}"], ensure_ascii=False, default=str))
    _save_results(res)


def tira() -> None:
    for mode in FOTOS:
        cols = [("Foto", ENTRADA / f"foto-{mode}.png")] + [(n, OUT / f"{k}-{mode}.jpg") for n, k in
                                                          (("a · SDXL GTX 1660", "a"), ("b · Qwen-Image-Edit-2511", "qwen"), ("c · FLUX.2 klein 4B", "flux"))]
        imgs = [(n, Image.open(p).convert("RGB")) for n, p in cols if p.exists()]
        h = 640
        row = [im.resize((round(im.width * h / im.height), h)) for _, im in imgs]
        out = Image.new("RGB", (sum(r.width for r in row), h + 36), "white")
        x = 0
        for (n, _), r in zip(imgs, row):
            out.paste(r, (x, 36))
            ImageDraw.Draw(out).text((x + 8, 10), n, fill="black")
            x += r.width
        out.save(OUT / f"tira-{mode}.jpg", quality=90)


def _load_results() -> dict:
    f = OUT / "resultados.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _save_results(res: dict) -> None:
    (OUT / "resultados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    {"preparar": preparar, "sdxl": sdxl, "proteger": proteger, "medir": medir, "tira": tira}[sys.argv[1]]()
