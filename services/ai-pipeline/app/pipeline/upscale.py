"""Paso 5 del SRS §2.3 · Upscaling 2K/4K con Real-ESRGAN ×4plus (BSD-3, pesos fijados por sha256 en models.lock.json).

La arquitectura RRDBNet va aquí (son unas líneas) en vez de traer basicsr/realesrgan. Corre por mosaicos en fp32 para
caber en 6 GB y evitar el NaN de fp16 en las GTX 16xx.
"""
import numpy as np
from PIL import Image

from app.pipeline.gpu import device, fake, free_vram

TILE, PAD, SCALE = 256, 16, 4


def _model():
    import torch
    from torch import nn
    from torch.nn import functional as F

    class RDB(nn.Module):
        def __init__(self, nf=64, gc=32):
            super().__init__()
            for i in range(4):
                setattr(self, f"conv{i + 1}", nn.Conv2d(nf + i * gc, gc, 3, 1, 1))
            self.conv5 = nn.Conv2d(nf + 4 * gc, nf, 3, 1, 1)

        def forward(self, x):
            feats = [x]
            for i in range(4):
                feats.append(F.leaky_relu(getattr(self, f"conv{i + 1}")(torch.cat(feats, 1)), 0.2))
            return self.conv5(torch.cat(feats, 1)) * 0.2 + x

    class RRDB(nn.Module):
        def __init__(self):
            super().__init__()
            self.rdb1, self.rdb2, self.rdb3 = RDB(), RDB(), RDB()

        def forward(self, x):
            return self.rdb3(self.rdb2(self.rdb1(x))) * 0.2 + x

    class RRDBNet(nn.Module):
        def __init__(self, nf=64, nb=23):
            super().__init__()
            self.conv_first = nn.Conv2d(3, nf, 3, 1, 1)
            self.body = nn.Sequential(*[RRDB() for _ in range(nb)])
            self.conv_body, self.conv_up1, self.conv_up2, self.conv_hr = (nn.Conv2d(nf, nf, 3, 1, 1) for _ in range(4))
            self.conv_last = nn.Conv2d(nf, 3, 3, 1, 1)

        def forward(self, x):
            feat = self.conv_first(x)
            feat = feat + self.conv_body(self.body(feat))
            feat = F.leaky_relu(self.conv_up1(F.interpolate(feat, scale_factor=2, mode="nearest")), 0.2)
            feat = F.leaky_relu(self.conv_up2(F.interpolate(feat, scale_factor=2, mode="nearest")), 0.2)
            return self.conv_last(F.leaky_relu(self.conv_hr(feat), 0.2))

    from app.pipeline.download import url_file

    net = RRDBNet()
    state = torch.load(url_file("upscaler"), map_location="cpu", weights_only=True)
    net.load_state_dict(state.get("params_ema", state))
    return net.eval().to(device())


def x4(image: Image.Image) -> Image.Image:
    """Imagen ×4 (1024 px → 4096 px de lado largo)."""
    if fake():
        return image.resize((image.width * SCALE, image.height * SCALE), Image.Resampling.LANCZOS)
    import torch

    cudnn = torch.backends.cudnn.enabled
    torch.backends.cudnn.enabled = True  # fp32: sin el problema de fp16 de las GTX 16xx, y sin cuDNN sería muy lento
    net = _model()
    src = np.asarray(image, np.float32) / 255
    h, w, _ = src.shape
    out = np.zeros((h * SCALE, w * SCALE, 3), np.float32)
    try:
        with torch.inference_mode():
            for y in range(0, h, TILE):
                for x in range(0, w, TILE):
                    y0, x0, y1, x1 = max(0, y - PAD), max(0, x - PAD), min(h, y + TILE + PAD), min(w, x + TILE + PAD)
                    t = torch.from_numpy(src[y0:y1, x0:x1]).permute(2, 0, 1)[None].to(device())
                    r = net(t)[0].permute(1, 2, 0).clamp(0, 1).cpu().numpy()
                    ty, tx = (y - y0) * SCALE, (x - x0) * SCALE
                    th, tw = (min(h, y + TILE) - y) * SCALE, (min(w, x + TILE) - x) * SCALE
                    out[y * SCALE:y * SCALE + th, x * SCALE:x * SCALE + tw] = r[ty:ty + th, tx:tx + tw]
        return Image.fromarray((out * 255 + 0.5).astype(np.uint8))
    finally:
        torch.backends.cudnn.enabled = cudnn
        del net
        free_vram()
