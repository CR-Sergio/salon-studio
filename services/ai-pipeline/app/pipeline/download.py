"""Descarga los pesos de models.lock.json a HF_HOME (la imagen de RunPod los trae horneados; LOCAL los guarda en un volumen).

Uso: python -m app.pipeline.download
"""
from huggingface_hub import snapshot_download

from app.pipeline.stages import LOCK

if __name__ == "__main__":
    for key, m in LOCK.items():
        if key.startswith("_"):
            continue
        path = snapshot_download(m["repo"], revision=m["revision"], allow_patterns=m.get("files") or ["*.json", "*.safetensors", "*.txt"])
        print(f"{key}: {m['repo']}@{m['revision'][:8]} → {path}")
