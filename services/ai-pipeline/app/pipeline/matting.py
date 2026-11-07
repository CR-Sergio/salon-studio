"""Cambio 6 del reporte de fidelidad (DEC 06/11/2026, decisión 1 de MrM): copas como capas transparentes.

Trimap desde la máscara de SAM 2 (zona segura de copa, zona segura de fondo y franja dudosa) → alfa con **ViTMatte**
(hustvl/vitmatte-small-composition-1k, Apache-2.0) por recortes → la escena nueva (plato y mantel nuevos) debajo →
la copa ORIGINAL encima: I = α·copa + (1 − α)·fondo nuevo. Así el plato nuevo se ve a través del cristal y la copa
no se regenera (sin cortes ni cambios de forma).
Respaldo: si el alfa sale casi binario (el matting no encontró transparencia) se conserva la copa entera y el render
lo avisa ("cristalería original; el plato detrás puede no coincidir").
"""
import numpy as np
from PIL import Image
from scipy import ndimage

from app.pipeline.gpu import device, fake, free_vram
from app.pipeline.stages import LOCK

MARGIN = 12
FG_ERODE, BG_DILATE = 3, 6  # px de la máscara de SAM a la zona segura de copa y de fondo
MIN_SOFT = 0.04  # fracción mínima de alfa intermedio (0.1–0.9) en la franja dudosa para confiar en el matting


def trimap(mask: np.ndarray) -> np.ndarray:
    """255 copa segura, 0 fondo seguro, 128 dudoso."""
    fg = ndimage.binary_erosion(mask, iterations=FG_ERODE)
    unknown = ndimage.binary_dilation(mask, iterations=BG_DILATE) & ~fg
    t = np.zeros(mask.shape, np.uint8)
    t[unknown] = 128
    t[fg] = 255
    return t


def _interior(mask: np.ndarray) -> np.ndarray:
    """Dentro de la copa (lo que no es borde): ahí el cristal deja ver lo de atrás."""
    return ndimage.binary_erosion(mask, iterations=2)


def alphas(image: Image.Image, glasses: list[np.ndarray]) -> tuple[np.ndarray, list[bool]]:
    """Alfa de cada copa (en el tamaño de la foto) y si el matting se pudo usar (si no, la copa se conserva entera)."""
    h, w = glasses[0].shape if glasses else (image.height, image.width)
    out = np.zeros((h, w), np.float32)
    ok = []
    if not glasses:
        return out, ok
    if fake():  # modelos falsos: borde opaco, interior medio transparente (determinista)
        for m in glasses:
            out = np.maximum(out, np.where(_interior(m), 0.35, m.astype(np.float32)))
            ok.append(True)
        return out, ok
    import torch
    from transformers import VitMatteForImageMatting, VitMatteImageProcessor

    m_ = LOCK["matting"]
    processor = VitMatteImageProcessor.from_pretrained(m_["repo"], revision=m_["revision"])
    model = VitMatteForImageMatting.from_pretrained(m_["repo"], revision=m_["revision"]).to(device()).eval()
    arr = np.asarray(image)
    try:
        for m in glasses:
            ys, xs = np.nonzero(m)
            y0, y1 = max(0, ys.min() - MARGIN), min(h, ys.max() + MARGIN + 1)
            x0, x1 = max(0, xs.min() - MARGIN), min(w, xs.max() + MARGIN + 1)
            t = trimap(m)[y0:y1, x0:x1]
            inputs = processor(images=Image.fromarray(arr[y0:y1, x0:x1]), trimaps=Image.fromarray(t), return_tensors="pt").to(device())
            with torch.inference_mode():
                a = model(**inputs).alphas[0, 0, : y1 - y0, : x1 - x0].float().cpu().numpy()
            a = np.where(t == 255, np.maximum(a, 0), np.where(t == 0, 0, a))  # lo seguro no se toca... salvo transparencia interior
            soft = ((a > 0.1) & (a < 0.9))[t == 128].mean() if (t == 128).any() else 0
            usable = soft >= MIN_SOFT
            ok.append(bool(usable))
            region = out[y0:y1, x0:x1]
            out[y0:y1, x0:x1] = np.maximum(region, a if usable else m[y0:y1, x0:x1].astype(np.float32))
    finally:
        del model
        free_vram()
    return np.clip(out, 0, 1), ok
