"""Descarga los pesos de models.lock.json a HF_HOME (la imagen de RunPod los trae horneados; LOCAL los guarda en un volumen).

Uso: python -m app.pipeline.download
Las entradas con `url` (Real-ESRGAN, publicado en GitHub por su autor) se bajan a HF_HOME/urls/ y se verifica su sha256.
"""
import hashlib
import os
import urllib.request
from pathlib import Path

from app.pipeline.stages import LOCK


def url_file(key: str) -> Path:
    """Ruta local de una entrada con `url`; la baja (y verifica su sha256) si no está."""
    m = LOCK[key]
    path = Path(os.environ.get("HF_HOME", "/models")) / "urls" / f"{key}-{m['sha256'][:12]}{Path(m['url']).suffix}"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(m["url"], tmp)  # URL fija del lock, no viene de un usuario
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != m["sha256"]:
            tmp.unlink()
            raise RuntimeError(f"{key}: el sha256 no coincide con models.lock.json")
        tmp.rename(path)
    return path


if __name__ == "__main__":
    from huggingface_hub import snapshot_download

    for key, m in LOCK.items():
        if key.startswith("_"):
            continue
        if "url" in m:
            print(f"{key}: {m['url']} → {url_file(key)}")
            continue
        path = snapshot_download(m["repo"], revision=m["revision"], allow_patterns=m.get("files") or ["*.json", "*.safetensors", "*.txt"])
        print(f"{key}: {m['repo']}@{m['revision'][:8]} → {path}")
