"""Paso 3 del SRS §2.3 · Recuperación de texturas del catálogo (Embedding Match), DEC P-27.

- `texture_sample_url` la escribe el salón en su catálogo: es una URL externa. Se baja con protección contra SSRF
  (solo http/https, solo IPs públicas, sin seguir redirecciones a otro lado, tope de tamaño).
- Parche: recorte cuadrado de 512 px (lo que ve el IP-Adapter). Embedding: SigLIP base (768, normalizado) → pgvector.
- Match: si un insumo puede ir en varias clases de la foto (p. ej. mobiliario: silla o mesa), gana la clase cuyo texto
  se parece más a la textura en el espacio de SigLIP.
"""
import io
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx
import numpy as np
from PIL import Image

from app.pipeline.gpu import device, fake, free_vram

MAX_TEXTURE = 10 * 2**20
PATCH_SIDE = 512
CLASS_TEXT = {"mesa": "a banquet table", "mantel": "a tablecloth", "silla": "a chair", "vajilla": "tableware, plates and glasses",
              "pista": "a dance floor", "escenario": "a stage", "arco": "a decorative arch", "entrada": "an entrance door",
              "carpa": "a tent", "piso": "a floor"}


class TextureError(Exception):
    pass


def _public_host(url: str) -> str:
    """Resuelve el host una vez y devuelve una IP pública; cualquier IP interna en la resolución la rechaza."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise TextureError("La URL de la textura debe ser http o https")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise TextureError("No se encontró el servidor de la textura")
    ips = [ipaddress.ip_address(info[4][0]) for info in infos]
    if not ips or any(not ip.is_global for ip in ips):
        raise TextureError("La URL de la textura apunta a una red interna")
    return str(ips[0])


def _pinned(url: str, ip: str) -> tuple[str, dict, dict]:
    """La petición va a la IP ya validada (sin volver a resolver: evita el DNS rebinding); el nombre original viaja en
    el encabezado Host y en el SNI de TLS, así el certificado se sigue verificando contra ese nombre."""
    u = urlparse(url)
    host = f"[{ip}]" if ":" in ip else ip
    netloc = f"{host}:{u.port}" if u.port else host
    return u._replace(netloc=netloc).geturl(), {"Host": u.netloc}, {"sni_hostname": u.hostname}


def fetch_texture(url: str) -> Image.Image:
    """Baja una imagen de una URL que escribió el usuario (protegida contra SSRF)."""
    for _ in range(4):  # hasta 3 redirecciones, cada una validada y fijada a su IP
        target, headers, ext = _pinned(url, _public_host(url))
        with httpx.Client(timeout=15, follow_redirects=False) as client:
            with client.stream("GET", target, headers=headers, extensions=ext) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                if r.status_code != 200:
                    raise TextureError(f"La URL de la textura respondió con el código {r.status_code}")
                data = bytearray()
                for chunk in r.iter_bytes():
                    data += chunk
                    if len(data) > MAX_TEXTURE:
                        raise TextureError("La textura pesa más de 10 MB")
        try:
            return Image.open(io.BytesIO(bytes(data))).convert("RGB")
        except Exception:
            raise TextureError("La URL de la textura no es una imagen")
    raise TextureError("Demasiadas redirecciones en la URL de la textura")


def patch(img: Image.Image) -> Image.Image:
    """Recorte cuadrado central a 512 px: el IP-Adapter ve el material, no el encuadre."""
    side = min(img.size)
    left, top = (img.width - side) // 2, (img.height - side) // 2
    return img.crop((left, top, left + side, top + side)).resize((PATCH_SIDE, PATCH_SIDE), Image.Resampling.LANCZOS)


def _siglip():
    from transformers import AutoModel, AutoProcessor

    from app.pipeline.stages import LOCK

    m = LOCK["embedder"]
    processor = AutoProcessor.from_pretrained(m["repo"], revision=m["revision"])
    model = AutoModel.from_pretrained(m["repo"], revision=m["revision"]).to(device()).eval()
    return processor, model


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8)


def embed_images(images: list[Image.Image]) -> np.ndarray:
    """Embedding SigLIP (n, 768) normalizado."""
    if fake():
        return _unit(np.stack([np.resize(np.asarray(i.resize((16, 16)), dtype=np.float32).ravel(), 768) + 1 for i in images]))
    import torch

    processor, model = _siglip()
    try:
        with torch.inference_mode():
            feats = model.get_image_features(**processor(images=images, return_tensors="pt").to(model.device))
        return _unit(feats.float().cpu().numpy())
    finally:
        del model
        free_vram()


def embed_texts(texts: list[str]) -> np.ndarray:
    if fake():
        return _unit(np.stack([np.resize(np.frombuffer(t.encode().ljust(64, b"."), dtype=np.uint8).astype(np.float32), 768) for t in texts]))
    import torch

    processor, model = _siglip()
    try:
        with torch.inference_mode():
            feats = model.get_text_features(**processor(text=texts, padding="max_length", return_tensors="pt").to(model.device))
        return _unit(feats.float().cpu().numpy())
    finally:
        del model
        free_vram()


MATCH_MARGIN = 0.05  # SigLIP da similitudes bajas y cercanas: otra clase gana solo si supera claramente a la principal


def match(embedding: np.ndarray, candidates: list[str]) -> tuple[str, dict[str, float]]:
    """Embedding Match: la clase de la foto que corresponde a la textura del insumo. `candidates` viene en orden de
    preferencia de su categoría (sillería: silla, luego mesa); otra clase gana solo si la textura se le parece
    claramente más (p. ej. una mesa dada de alta como mobiliario)."""
    if len(candidates) == 1:
        return candidates[0], {candidates[0]: 1.0}
    sims = embed_texts([f"a photo of {CLASS_TEXT.get(c, c)}" for c in candidates]) @ _unit(embedding)
    scores = {c: round(float(s), 4) for c, s in zip(candidates, sims)}
    best = max(scores, key=scores.get)
    return (best if scores[best] - scores[candidates[0]] > MATCH_MARGIN else candidates[0]), scores
