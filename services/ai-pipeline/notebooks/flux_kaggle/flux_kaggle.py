"""Ronda 4 de FLUX.2 [klein] 4B con controles (P-36/P-37, MrM 08/11/2026), en Kaggle (2 T4, gratis). NO integra nada.

Por foto (dataset PRIVADO salon-studio-flux4-lote: fotos/, zonas/, lote.json, referencias, flux_controles.py y el código
del pipeline): recorte alrededor de la mesa elegida → FLUX → zona editable estricta con el color igualado (lo de afuera
es la foto con la luz WARM) → sin reintentos (paso 3, MrM 11/11/2026: el conteo con el detector era inestable). Dos
ensayos por foto (A y B) con semillas distintas; la elección entre ellos la hace el filtro del paso 1, después. Salida: <id>_A.png, <id>_B.png, recortes crudos y resultados.json. Sin secretos: modelos públicos.
"""
import gc
import glob
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time

T0 = time.time()
DIFFUSERS = "f7fc4389e508cad81bec8e7354aeacf8ddbcdcc0"  # el mismo commit de las rondas 2 y 3
subprocess.run([sys.executable, "-m", "pip", "install", "-q", f"git+https://github.com/huggingface/diffusers.git@{DIFFUSERS}",
                "transformers>=4.57", "accelerate"], check=True)  # la línea que funcionó en las rondas 2 y 3 (con pins, pip no resolvía)
subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "-q", "torchao"], check=False)
os.environ.update({"HF_HOME": "/tmp/hf", "USE_TF": "0", "TRANSFORMERS_NO_TF": "1", "AI_WORKER": "0",
                   "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"})

import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402

_SDPA = torch.nn.functional.scaled_dot_product_attention
Q_CHUNK = 512  # la T4 no tiene atención eficiente en bf16: por bloques de consultas (mismo resultado, verificado en CPU)


def _chunked_sdpa(query, key, value, attn_mask=None, dropout_p=0.0, is_causal=False, scale=None, **kw):
    if is_causal or query.shape[-2] <= 4 * Q_CHUNK:
        return _SDPA(query, key, value, attn_mask=attn_mask, dropout_p=dropout_p, is_causal=is_causal, scale=scale, **kw)
    rows = attn_mask is not None and attn_mask.dim() >= 2 and attn_mask.shape[-2] == query.shape[-2]
    return torch.cat([_SDPA(query[..., i:i + Q_CHUNK, :], key, value, attn_mask=attn_mask[..., i:i + Q_CHUNK, :] if rows else attn_mask,
                            dropout_p=dropout_p, scale=scale, **kw) for i in range(0, query.shape[-2], Q_CHUNK)], dim=-2)


torch.nn.functional.scaled_dot_product_attention = _chunked_sdpa

SRC = os.path.dirname(glob.glob("/kaggle/input/**/lote.json", recursive=True)[0])
if os.path.exists(f"{SRC}/app.tar.gz"):
    with tarfile.open(f"{SRC}/app.tar.gz") as tar:
        tar.extractall("/kaggle/working/src", filter="data")
else:  # Kaggle descomprime los .tar.gz al subir el dataset
    found = glob.glob(f"{SRC}/**/pipeline/render.py", recursive=True)[0]
    shutil.copytree(os.path.dirname(os.path.dirname(found)), "/kaggle/working/src/app", dirs_exist_ok=True)
sys.path[:0] = ["/kaggle/working/src", SRC]

from app.pipeline import color  # noqa: E402
import flux_controles as fc  # noqa: E402


KLEIN = ("black-forest-labs/FLUX.2-klein-4B", "e7b7dc27f91deacad38e78976d1f2b499d76a294")
DT = torch.bfloat16
SEEDS = {"A": 1001, "B": 2001}  # paso 3 (MrM 11/11/2026): sin reintentos por conteo; las 2 semillas se eligen después con el filtro
MAX_HOURS = 9.0  # tope de esta sesión (cuota semanal: 20 h; MrM 08/11/2026)
LIGHT = "WARM"
OUT = "/kaggle/working"
os.makedirs(f"{OUT}/crudos", exist_ok=True)

from diffusers import Flux2KleinPipeline  # noqa: E402

pipe = Flux2KleinPipeline.from_pretrained(KLEIN[0], revision=KLEIN[1], torch_dtype=DT, device_map="balanced")
refs = [Image.open(f"{SRC}/ref-silla.jpg").convert("RGB"), Image.open(f"{SRC}/ref-hoja.jpg").convert("RGB")]
lote = json.load(open(f"{SRC}/lote.json", encoding="utf-8"))
res = {"gpu": torch.cuda.get_device_name(0), "gpus": torch.cuda.device_count(), "diffusers": DIFFUSERS}


for it in lote:
    if (time.time() - T0) / 3600 > MAX_HOURS:
        res[it["id"]] = {"saltada": "tope de horas de la sesión"}
        continue
    photo = np.asarray(Image.open(f"{SRC}/fotos/{it['id']}.png").convert("RGB"))
    graded = color.grade(photo, LIGHT)
    zone = np.asarray(Image.open(f"{SRC}/zonas/{it['id']}.png")) > 127
    x0, y0, x1, y1 = it["caja"]
    zc = zone[y0:y1, x0:x1]
    crop = Image.fromarray(photo[y0:y1, x0:x1])
    info = {"modo": it["modo"], "forma": it["forma"], "instruccion": fc.prompt(it["modo"], it.get("sillas", 0), it["forma"], it.get("hex", ""))}
    for trial, seed in SEEDS.items():
        t = time.time()
        with torch.inference_mode():
            gen = pipe(image=[crop.resize(tuple(it["trabajo"]), Image.Resampling.LANCZOS)] + refs, prompt=info["instruccion"],
                       height=it["trabajo"][1], width=it["trabajo"][0], num_inference_steps=4, guidance_scale=1.0,
                       generator=torch.Generator("cpu").manual_seed(seed)).images[0]
        gen.save(f"{OUT}/crudos/{it['id']}_{trial}_{seed}.png")
        Image.fromarray(fc.paste(graded, np.asarray(gen.resize(crop.size, Image.Resampling.LANCZOS)), it["caja"], zone)).save(f"{OUT}/{it['id']}_{trial}.png")
        info[trial] = {"semilla": seed, "segundos_flux": round(time.time() - t, 1)}
        print(it["id"], trial, seed, info[trial]["segundos_flux"], "s", flush=True)
    res[it["id"]] = info
    res["horas_gpu_sesion"] = round((time.time() - T0) / 3600, 3)
    json.dump(res, open(f"{OUT}/resultados.json", "w"), indent=1, ensure_ascii=False)
res["horas_gpu_sesion"] = round((time.time() - T0) / 3600, 3)
json.dump(res, open(f"{OUT}/resultados.json", "w"), indent=1, ensure_ascii=False)
print("listo", res["horas_gpu_sesion"], "h", flush=True)
