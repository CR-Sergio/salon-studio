"""Render SDXL del producto en Kaggle T4, por lotes (diagnóstico Fase 2-D, MrM 07/11/2026). NO cambia el pipeline.

Entrada (dataset PRIVADO salon-studio-render-lote): app.tar.gz (el código del pipeline tal cual), fotos/, mascaras/
(<id>_<auto|corregidas>_labels.png y <id>_depth.png), parches/ y pedidos.json. El modo de memoria lo elige el pipeline:
en una T4 (16 GB) queda "gpu" (sin offload a CPU). Salida: <MASCARAS>/<id>.jpg y resultados.json (segundos por render).
Sin secretos: los pesos son públicos (models.lock.json del pipeline, con revisiones fijas).
"""
import glob
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time

LOTE = None  # None = todo el lote; una lista de ids para correr solo esas (la prueba de tiempo usó 2)
MASCARAS = "auto"  # "auto" (las del producto) o "corregidas" (las de Label Studio)
T0 = time.time()
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers==0.35.2", "transformers==4.57.1", "huggingface-hub==0.36.0",
                "accelerate==1.10.1", "safetensors==0.6.2", "sentencepiece==0.2.1", "lpips==0.1.4"], check=True)
os.environ.update({"USE_TF": "0", "TRANSFORMERS_NO_TF": "1", "HF_HOME": "/tmp/hf",  # TF de Kaggle choca con protobuf
                   "AI_WORKER": "0", "RENDER_CHAIR_MODE": "sprint7", "RENDER_ZOOM": "1", "RENDER_IP_PLUS": "1"})
SRC = os.path.dirname(glob.glob("/kaggle/input/**/pedidos.json", recursive=True)[0])
if os.path.exists(f"{SRC}/app.tar.gz"):
    with tarfile.open(f"{SRC}/app.tar.gz") as tar:
        tar.extractall("/kaggle/working/src", filter="data")
else:  # Kaggle descomprime los .tar.gz al subir el dataset: el código llega como carpeta
    found = glob.glob(f"{SRC}/**/pipeline/render.py", recursive=True)[0]
    shutil.copytree(os.path.dirname(os.path.dirname(found)), "/kaggle/working/src/app", dirs_exist_ok=True)
sys.path.insert(0, "/kaggle/working/src")

import torch  # noqa: E402
from PIL import Image  # noqa: E402

from app.pipeline import gpu_info, render, tableware  # noqa: E402

sys.path.insert(0, SRC)
import calibracion  # noqa: E402  (correcciones SOLO de calibración: por mesa y vajilla por clase propia)

calibracion.aplicar(render, tableware)

OUT = f"/kaggle/working/{MASCARAS}"
os.makedirs(OUT, exist_ok=True)
pedidos = [p for p in json.load(open(f"{SRC}/pedidos.json", encoding="utf-8")) if p["mascaras"] == MASCARAS and (LOTE is None or p["id"] in LOTE)]
patches = {f"p-{os.path.splitext(f)[0]}": Image.open(f"{SRC}/parches/{f}").convert("RGB") for f in os.listdir(f"{SRC}/parches")}
results = {"gpu": gpu_info(), "torch": torch.__version__, "mascaras": MASCARAS, "calibracion": True}
for p in pedidos:
    files = {"raw": Image.open(f"{SRC}/fotos/{p['id']}.jpg").convert("RGB"),
             "seg": Image.open(f"{SRC}/mascaras/{p['id']}_{MASCARAS}_labels.png"),
             "depth": Image.open(f"{SRC}/mascaras/{p['id']}_depth.png"), **patches}
    up = {}
    render.fetch_image = lambda url: files[url].convert("RGB") if url != "seg" else files[url]
    render.put = lambda url, data, ct: up.__setitem__(url, data)
    payload = {"render_id": p["id"], "seed": 1234, "lighting_preset": p["lighting_preset"], "upload_url": "out", "items": p["items"],
               "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth", "class_ids": p["class_ids"]}}
    t = time.time()
    try:
        out = render.render(payload)
        Image.open(io.BytesIO(up["out"])).convert("RGB").save(f"{OUT}/{p['id']}.jpg", quality=92)
        results[p["id"]] = {"segundos": round(time.time() - t, 1), "modo": p["modo"], "seccion": p["seccion"],
                            **{k: v for k, v in out.items() if k not in ("models_version",)}}
    except Exception as exc:  # una foto que falla no detiene el lote; queda registrada
        results[p["id"]] = {"segundos": round(time.time() - t, 1), "error": f"{type(exc).__name__}: {exc}"[:400]}
    print(p["id"], p["modo"], results[p["id"]]["segundos"], "s", results[p["id"]].get("error", ""), flush=True)
    results["horas_gpu_sesion"] = round((time.time() - T0) / 3600, 3)
    json.dump(results, open(f"{OUT}/resultados.json", "w"), indent=1, ensure_ascii=False, default=str)
print("listo", results["horas_gpu_sesion"], "h", flush=True)
