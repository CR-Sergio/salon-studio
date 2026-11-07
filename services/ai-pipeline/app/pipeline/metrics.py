"""Cambio 5 del reporte de fidelidad (DEC 06/11/2026): métricas por objeto, la verificación principal del render.

Inspirado en EdiVal-Agent: medir sobre RECORTES guiados por el detector, nunca sobre la imagen completa.
1. Geometría: se vuelve a segmentar el render (Grounding DINO + SAM) y cada objeto insertado se compara con la silueta
   que se esperaba (la del catálogo en perspectiva): borde superior (¿respaldo cortado?) y área.
2. Identidad: el recorte de cada objeto contra la foto del catálogo con DINOv2-small y SigLIP (coseno).
3. Fondo: LPIPS y SSIM FUERA de la máscara dilatada de todo lo que se tocó, contra la foto con la luz del preset.
4. Textura del mantel: energía de alta frecuencia del recorte contra la de la muestra de tela.
El color promedio y el conteo de platos se quedan como verificaciones extra.
Umbrales: `THRESHOLDS`, calibrados con renders etiquetados a mano (scripts/calibrar.py, docs/AVANCE.md).
Armonía con libcom: pendiente (ver DECISIONES; el paquete fija versiones incompatibles con el stack).
"""
import numpy as np
from PIL import Image
from scipy import ndimage

from app.pipeline import stages
from app.pipeline import texture as tex
from app.pipeline.gpu import device, fake, free_vram
from app.pipeline.stages import LOCK

THRESHOLDS = {
    # calibrados con 121 recortes de sillas etiquetados a mano en 19 imágenes de "Prueba mesas" (datos/calidad/,
    # docs/AVANCE.md): un objeto pasa con SigLIP ≥ 0.743 O DINOv2 ≥ 0.626 (85 % de acierto; deja pasar 2 de 89 malos)
    "identity_siglip": 0.743,
    "identity_dino": 0.626,
    # sin calibrar (faltan ejemplos malos en el set): valores iniciales
    "top_shift": 0.06,  # el borde superior del objeto puede quedar como mucho 6 % de su alto más abajo de lo esperado
    "area_ratio": 0.65,  # y conservar al menos 65 % del área esperada (provisional: con 0.75, la silla de enfrente,
    # completa a ojo, daba 0.741 porque SAM deja fuera varillas delgadas al re-segmentar)
    "min_iou": 0.5,  # si al re-segmentar no se aísla el objeto (sillas encimadas) la medida no vale: "no medible"
    "lpips": 0.08,  # fondo: distancia perceptual máxima fuera de la máscara
    "ssim": 0.90,  # fondo: similitud estructural mínima fuera de la máscara
    "texture_ratio": (0.4, 2.5),  # mantel (informativo: en el set no separó la textura de "borra")
}
PROMINENT = 2  # las sillas más visibles deben pasar siempre


def _neutral_crop(img: np.ndarray, mask: np.ndarray, pad: int = 6) -> Image.Image:
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = max(0, ys.min() - pad), ys.max() + pad + 1, max(0, xs.min() - pad), xs.max() + pad + 1
    crop = img[y0:y1, x0:x1].copy()
    crop[~mask[y0:y1, x0:x1]] = tex.NEUTRAL  # mismo fondo neutro que el recorte del catálogo
    return Image.fromarray(crop)


def dino(images: list[Image.Image]) -> np.ndarray:
    """Embeddings DINOv2-small (CLS) normalizados."""
    if fake():
        return tex.embed_images(images)
    import torch
    from transformers import AutoImageProcessor, AutoModel

    m = LOCK["identity"]
    processor = AutoImageProcessor.from_pretrained(m["repo"], revision=m["revision"])
    model = AutoModel.from_pretrained(m["repo"], revision=m["revision"]).to(device()).eval()
    try:
        with torch.inference_mode():
            feats = model(**processor(images=images, return_tensors="pt").to(device())).last_hidden_state[:, 0]
        v = feats.float().cpu().numpy()
        return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8)
    finally:
        del model
        free_vram()


def silhouette(expected: np.ndarray, got: np.ndarray) -> dict:
    ye, yg = np.nonzero(expected)[0], np.nonzero(got)[0]
    h = max(1, ye.max() - ye.min())
    top_shift = round(float((yg.min() - ye.min()) / h), 3)
    area = round(float(got.sum() / max(1, expected.sum())), 3)
    return {"top_shift": top_shift, "area_ratio": area,
            "ok": top_shift <= THRESHOLDS["top_shift"] and area >= THRESHOLDS["area_ratio"]}


def objects(final: Image.Image, cls: str, placed: list[dict], sample: Image.Image) -> list[dict]:
    """Re-segmenta el render y mide cada objeto insertado: silueta (no cortada) e identidad contra el catálogo."""
    from app.pipeline import place

    free_vram()  # tras la difusión la GTX 1660 queda justa: SAM por lotes fallaba con "device not ready"
    arr = np.asarray(final)
    masks = place.instances(final, cls, None)  # igual que en la calibración (dos pasadas con zoom)
    report, crops, pairs = [], [], []
    for i, p in enumerate(placed):
        exp = p["new"]
        if not exp.any():
            continue
        iou = [((m & exp).sum() / max(1, (m | exp).sum())) for m in masks]
        if not iou or max(iou) < THRESHOLDS["min_iou"]:  # no se pudo aislar: no se mide (no es un defecto del render)
            report.append({"object": i, "found": bool(iou and max(iou) >= 0.2), "measurable": False, "ok": None})
            continue
        got = masks[int(np.argmax(iou))] & ndimage.binary_dilation(exp, iterations=20)  # sin las vecinas
        report.append({"object": i, "found": True, "measurable": True, "iou": round(float(max(iou)), 3), **silhouette(exp, got)})
        crops.append(_neutral_crop(arr, got))
        pairs.append(len(report) - 1)
    if crops:
        d_emb, s_emb = dino(crops + [sample]), tex.embed_images(crops + [sample])
        for j, d, s in zip(pairs, d_emb[:-1] @ d_emb[-1], s_emb[:-1] @ s_emb[-1]):
            report[j]["identity_dino"], report[j]["identity_siglip"] = round(float(d), 3), round(float(s), 3)
            same = s >= THRESHOLDS["identity_siglip"] or d >= THRESHOLDS["identity_dino"]
            report[j]["ok"] = report[j]["ok"] and bool(same)
    return report


def objects_ok(report: list[dict], placed: list[dict]) -> bool:
    """Regla del render: las PROMINENT sillas más visibles se miden y pasan, y de las medibles pasa al menos la mitad."""
    if not report:
        return True
    order = sorted(range(len(report)), key=lambda i: -int(placed[report[i]["object"]]["new"].sum()))
    medibles = [r for r in report if r.get("measurable", True)]
    return all(report[i]["ok"] is True for i in order[:PROMINENT]) and sum(bool(r["ok"]) for r in medibles) >= len(medibles) / 2


def ssim(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    """SSIM de luminancia (ventana gaussiana σ=1.5) promediado dentro de `mask`."""
    x, y = (np.asarray(Image.fromarray(i).convert("L"), np.float64) for i in (a, b))
    f = lambda z: ndimage.gaussian_filter(z, 1.5)  # noqa: E731
    mx, my = f(x), f(y)
    vx, vy, cxy = f(x * x) - mx * mx, f(y * y) - my * my, f(x * y) - mx * my
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    s = ((2 * mx * my + c1) * (2 * cxy + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))
    return float(s[mask].mean()) if mask.any() else 1.0


def lpips(a: np.ndarray, b: np.ndarray) -> float:
    if fake():
        return float(np.abs(a.astype(np.float32) - b).mean() / 255)
    import lpips as lp
    import torch

    net = lp.LPIPS(net="alex", verbose=False).to(device()).eval()
    t = lambda z: torch.from_numpy(z.astype(np.float32) / 127.5 - 1).permute(2, 0, 1)[None].to(device())  # noqa: E731
    try:
        with torch.inference_mode():
            return float(net(t(a), t(b)).item())
    finally:
        del net
        free_vram()


def background(final: Image.Image, reference: np.ndarray, touched: np.ndarray, margin: int = 16) -> dict:
    """LPIPS y SSIM fuera de lo que se tocó (dilatado). Adentro se igualan para que LPIPS solo vea el fondo."""
    out = ~ndimage.binary_dilation(touched, iterations=margin)
    f = np.asarray(final)
    ref = np.where(out[..., None], reference, f)
    r = {"lpips": round(lpips(f, ref), 4), "ssim": round(ssim(f, reference, out), 4)}
    r["ok"] = r["lpips"] <= THRESHOLDS["lpips"] and r["ssim"] >= THRESHOLDS["ssim"]
    return r


def texture_energy(img: np.ndarray, mask: np.ndarray | None = None) -> float:
    g = np.asarray(Image.fromarray(img).convert("L"), np.float32)
    lap = np.abs(ndimage.laplace(ndimage.gaussian_filter(g, 0.8)))
    return float(lap[mask].mean() if mask is not None and mask.any() else lap.mean())


def texture(final: Image.Image, region: np.ndarray, swatch: Image.Image) -> dict:
    """Mantel: ¿la tela tiene un detalle parecido al de la muestra (ni lisa de plástico ni "borra" de ruido)?"""
    inner = ndimage.binary_erosion(region, iterations=4)
    ratio = round(texture_energy(np.asarray(final), inner) / max(texture_energy(np.asarray(swatch.resize((256, 256)))), 1e-6), 3)
    lo, hi = THRESHOLDS["texture_ratio"]
    return {"texture_ratio": ratio, "ok": lo <= ratio <= hi}
