"""Borrado previo (cambio 2 del reporte de fidelidad, DEC 06/11/2026): sub-paso antes del paso 4 del SRS §2.3.

Se borran los objetos que se van a reemplazar (máscara dilatada con su sombra) y Depth Anything V2 vuelve a correr
sobre la foto limpia: así ni la profundidad ni el inpainting "recuerdan" las sillas viejas (fantasmas).

- Modelo: **LaMa** (big-lama, Apache-2.0; TorchScript con sha256 fijo en models.lock.json) en LOCAL y en la nube por
  ahora. RORem es Apache-2.0, pero su variante a 1024 px ("mixed") solo se publica en Google Drive, sin revisión fija
  ni checksum: queda pendiente hasta tener una copia verificada (DEC).
- Caché en disco por foto + máscara (la foto limpia y su profundidad no dependen de la combinación elegida).
"""
import hashlib
import os
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline import normalized
from app.pipeline.gpu import device, fake, free_vram

ERASE_PX = 15  # "máscara dilatada 10–20 px que incluya su sombra"
CACHE = Path(os.environ.get("HF_HOME", "/models")) / "cache" / "limpias"


def lama(image: Image.Image, mask: np.ndarray) -> Image.Image:
    """Rellena la máscara con LaMa; fuera de ella la imagen queda idéntica."""
    if fake():  # modelos falsos: el color promedio de lo que no se borra (determinista)
        arr = np.asarray(image).copy()
        arr[mask] = arr[~mask].mean(axis=0) if (~mask).any() else 128
        return Image.fromarray(arr)
    import torch

    from app.pipeline.download import url_file

    cudnn = torch.backends.cudnn.enabled
    torch.backends.cudnn.enabled = True  # fp32: sin el problema de fp16 de las GTX 16xx
    model = torch.jit.load(str(url_file("eraser")), map_location=device()).eval()
    w, h = image.size
    pw, ph = (8 - w % 8) % 8, (8 - h % 8) % 8
    img = np.pad(np.asarray(image, np.float32) / 255, ((0, ph), (0, pw), (0, 0)), mode="reflect")
    m = np.pad(mask.astype(np.float32), ((0, ph), (0, pw)))
    try:
        with torch.inference_mode():
            out = model(torch.from_numpy(img).permute(2, 0, 1)[None].to(device()), torch.from_numpy(m)[None, None].to(device()))
        filled = np.clip(out[0].permute(1, 2, 0).cpu().numpy() * 255, 0, 255)  # LaMa devuelve 0-1
    finally:
        torch.backends.cudnn.enabled = cudnn
        del model
        free_vram()
    filled = filled[:h, :w].astype(np.uint8)
    return Image.fromarray(np.where(mask[..., None], filled, np.asarray(image)))


def clean(image: Image.Image, mask: np.ndarray) -> tuple[Image.Image, np.ndarray]:
    """(foto limpia, su profundidad 0-1). Sin nada que borrar: (la foto tal cual, None) y se usa la del pre-proceso."""
    from app.pipeline import stages

    if not mask.any():
        return image, None
    key = hashlib.sha256(np.asarray(image).tobytes() + np.packbits(mask).tobytes()).hexdigest()[:24]
    img_path, depth_path = CACHE / f"{key}.png", CACHE / f"{key}-depth.png"
    if not fake() and img_path.exists() and depth_path.exists():
        return Image.open(img_path).convert("RGB"), np.asarray(Image.open(depth_path), np.float32) / 65535
    out = lama(image, mask)
    d = normalized(stages.depth(out)).astype(np.float32)
    if d.shape != mask.shape:
        d = np.asarray(Image.fromarray(d).resize(image.size, Image.Resampling.BILINEAR), np.float32)
    if not fake():
        CACHE.mkdir(parents=True, exist_ok=True)
        out.save(img_path)
        Image.fromarray((d * 65535).astype(np.uint16)).save(depth_path)
    return out, d
