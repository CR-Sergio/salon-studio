"""Bake-off Salón Studio en Kaggle (GPU T4 gratis; MrM 07/11/2026, docs/BAKEOFF_MOTORES.md). NO integra nada al producto.

Motores (licencias confirmadas en sus tarjetas oficiales de Hugging Face, 07/11/2026):
  b) Qwen-Image-Edit-2511 (Apache-2.0): transformer GGUF Q4_0 (unsloth, Apache-2.0) + LoRA Lightning 8 pasos
     (lightx2v, Apache-2.0); el codificador de texto (Qwen2.5-VL 7B) en 4 bits NF4. Primero se codifican las
     instrucciones y se libera el codificador; luego el transformer: así cabe en una T4 de 16 GB.
  c) FLUX.2 [klein] 4B (Apache-2.0), bf16 con offload a CPU, en la segunda T4 (Kaggle da 2): no comparte memoria con b.
Entrada (dataset PRIVADO): foto-<modo>.png, ref-silla.jpg (imagen 2), ref-hoja.jpg (imagen 3: una celda por elemento),
instrucciones.json (inglés). Salida: <motor>-<modo>.png y tiempos.json (segundos por imagen y GPU usada).
Sin secretos: todos los modelos son públicos y sin restricción de acceso.
"""
import gc
import glob
import json
import os
import subprocess
import sys
import time

T0 = time.time()
DIFFUSERS = "f7fc4389e508cad81bec8e7354aeacf8ddbcdcc0"  # main del 06/11/2026: trae Flux2KleinPipeline y QwenImageEditPlusPipeline
subprocess.run([sys.executable, "-m", "pip", "install", "-q", f"git+https://github.com/huggingface/diffusers.git@{DIFFUSERS}",
                "transformers>=4.57", "accelerate", "gguf>=0.10", "bitsandbytes>=0.45", "peft>=0.17"], check=True)
os.environ.setdefault("HF_HOME", "/tmp/hf")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "-q", "torchao"], check=False)  # peft rechaza el torchao 0.10 de Kaggle

import torch  # noqa: E402
from PIL import Image  # noqa: E402

# La T4 no tiene atención eficiente en bf16: con ~16 mil tokens de imagen la matriz completa pide 5-11 GB. Por bloques de
# consultas da el mismo resultado (softmax por fila) con ~0.8 GB por bloque.
_SDPA = torch.nn.functional.scaled_dot_product_attention
Q_CHUNK = 512


def _chunked_sdpa(query, key, value, attn_mask=None, dropout_p=0.0, is_causal=False, scale=None, **kw):
    if is_causal or query.shape[-2] <= 4 * Q_CHUNK:
        return _SDPA(query, key, value, attn_mask=attn_mask, dropout_p=dropout_p, is_causal=is_causal, scale=scale, **kw)
    rows = attn_mask is not None and attn_mask.dim() >= 2 and attn_mask.shape[-2] == query.shape[-2]
    return torch.cat([_SDPA(query[..., i:i + Q_CHUNK, :], key, value, attn_mask=attn_mask[..., i:i + Q_CHUNK, :] if rows else attn_mask,
                            dropout_p=dropout_p, scale=scale, **kw) for i in range(0, query.shape[-2], Q_CHUNK)], dim=-2)


torch.nn.functional.scaled_dot_product_attention = _chunked_sdpa

QWEN = ("Qwen/Qwen-Image-Edit-2511", "6f3ccc0b56e431dc6a0c2b2039706d7d26f22cb9")
QWEN_GGUF = ("unsloth/Qwen-Image-Edit-2511-GGUF", "52838251db242ddd8e8d0118de36c71006d7c397", "qwen-image-edit-2511-Q4_0.gguf")  # 11.0 GiB: Q4_K_M (12.0) + LoRA no cabía en 14.6 GB
LIGHTNING = ("lightx2v/Qwen-Image-Edit-2511-Lightning", "107d238d68b8387e32843d0b4a2e24ceb0d3ad86",
             "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors")
KLEIN = ("black-forest-labs/FLUX.2-klein-4B", "e7b7dc27f91deacad38e78976d1f2b499d76a294")
DT = torch.bfloat16  # la T4 no tiene bf16 nativo (más lento), pero en fp16 Qwen-Image se desborda (NaN)
SEED = 1234
OUT = "/kaggle/working"

src = os.path.dirname(glob.glob("/kaggle/input/**/instrucciones.json", recursive=True)[0])
prompts = json.load(open(f"{src}/instrucciones.json", encoding="utf-8"))
refs = [Image.open(f"{src}/ref-silla.jpg").convert("RGB"), Image.open(f"{src}/ref-hoja.jpg").convert("RGB")]
LOTE = glob.glob("/kaggle/input/**/lote.json", recursive=True)  # validación a escala (MrM 08/11/2026): solo FLUX, foto por foto
if LOTE:
    lsrc = os.path.dirname(LOTE[0])
    lote = json.load(open(LOTE[0], encoding="utf-8"))
    photos = {it["id"]: Image.open(f"{lsrc}/fotos/{it['id']}.jpg").convert("RGB") for it in lote}
    prompt_of = {it["id"]: prompts[it["modo"]] for it in lote}
else:
    photos = {m: Image.open(f"{src}/foto-{m}.png").convert("RGB") for m in prompts}
    prompt_of = dict(prompts)
times = {"gpu": torch.cuda.get_device_name(0), "gpus": torch.cuda.device_count(), "diffusers": DIFFUSERS}


def free() -> None:
    gc.collect()
    torch.cuda.empty_cache()


def save(name: str, img: Image.Image, secs: float, **extra) -> None:
    img.save(f"{OUT}/{name}.png")
    times[name] = {"segundos": round(secs, 1), "salida": f"{img.width}x{img.height}", "donde": f"Kaggle, {times['gpu']}", **extra}
    print(name, times[name], flush=True)
    json.dump(times, open(f"{OUT}/tiempos.json", "w"), indent=1)


def run_qwen() -> None:
    from diffusers import GGUFQuantizationConfig, QwenImageEditPlusPipeline, QwenImageTransformer2DModel
    from diffusers.pipelines.qwenimage.pipeline_qwenimage_edit_plus import CONDITION_IMAGE_SIZE, calculate_dimensions
    from huggingface_hub import hf_hub_download
    from transformers import BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration
    import diffusers.pipelines.qwenimage.pipeline_qwenimage_edit_plus as qep

    qep.VAE_IMAGE_SIZE = 768 * 768  # entradas a ~0.6 MP (no 1 MP): con 3 imágenes no cabía en la T4 junto a los 11 GB de pesos

    # 1) instrucciones → embeddings con el codificador en 4 bits (las imágenes de referencia entran al VL)
    te = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        QWEN[0], subfolder="text_encoder", revision=QWEN[1], torch_dtype=DT, device_map={"": 0},
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=DT))
    pipe = QwenImageEditPlusPipeline.from_pretrained(QWEN[0], revision=QWEN[1], transformer=None, vae=None, text_encoder=te, torch_dtype=DT)
    embeds = {}
    for mode, prompt in prompts.items():
        imgs = [photos[mode]] + refs
        cond = [pipe.image_processor.resize(i, *calculate_dimensions(CONDITION_IMAGE_SIZE, i.width / i.height)[::-1]) for i in imgs]
        with torch.inference_mode():
            pe, pm = pipe.encode_prompt(image=cond, prompt=prompt, device="cuda")
        embeds[mode] = (pe.cpu(), None if pm is None else pm.cpu())  # sin relleno, la máscara viene en None
    del pipe, te
    free()
    # 2) transformer GGUF Q4_0 + Lightning 8 pasos
    gguf = hf_hub_download(QWEN_GGUF[0], QWEN_GGUF[2], revision=QWEN_GGUF[1])
    tr = QwenImageTransformer2DModel.from_single_file(gguf, quantization_config=GGUFQuantizationConfig(compute_dtype=DT), torch_dtype=DT,
                                                      config=QWEN[0], subfolder="transformer", revision=QWEN[1])
    pipe = QwenImageEditPlusPipeline.from_pretrained(QWEN[0], revision=QWEN[1], transformer=tr, text_encoder=None, torch_dtype=DT)
    steps, lightning = 8, True
    try:
        pipe.load_lora_weights(LIGHTNING[0], weight_name=LIGHTNING[2], revision=LIGHTNING[1])
    except Exception as exc:  # LoRA sobre GGUF no soportada en esta versión: sin Lightning, más pasos (se registra)
        print("Lightning no cargó:", type(exc).__name__, exc, flush=True)
        steps, lightning = 20, False
    pipe.enable_model_cpu_offload(gpu_id=0)  # el VAE sale de la GPU mientras corre el transformer
    for mode, (pe, pm) in embeds.items():
        w, h = photos[mode].size
        t = time.time()
        with torch.inference_mode():
            img = pipe(image=[photos[mode]] + refs, prompt_embeds=pe.to("cuda"), prompt_embeds_mask=None if pm is None else pm.to("cuda"), height=h, width=w,
                       num_inference_steps=steps, true_cfg_scale=1.0, guidance_scale=1.0,
                       generator=torch.Generator("cpu").manual_seed(SEED)).images[0]
        save(f"qwen-{mode}", img, time.time() - t, pasos=steps, lightning=lightning, cuantizacion="GGUF Q4_0 + texto NF4", entradas_vae="768x768 por imagen")
    del pipe, tr
    free()


def run_flux() -> None:
    from diffusers import Flux2KleinPipeline

    mode_mem = "offload a CPU"
    try:  # sin offload: codificador de texto y transformer en T4 distintas (más cerca del tiempo real en una GPU de nube)
        pipe = Flux2KleinPipeline.from_pretrained(KLEIN[0], revision=KLEIN[1], torch_dtype=DT, device_map="balanced")
        mode_mem = "2 T4 sin offload (device_map balanced)"
    except Exception as exc:
        print("sin device_map balanced:", type(exc).__name__, exc, flush=True)
        pipe = Flux2KleinPipeline.from_pretrained(KLEIN[0], revision=KLEIN[1], torch_dtype=DT)
        pipe.enable_model_cpu_offload(gpu_id=1 if torch.cuda.device_count() > 1 else 0)
    for mode, prompt in prompt_of.items():
        w, h = photos[mode].size
        t = time.time()
        with torch.inference_mode():
            img = pipe(image=[photos[mode]] + refs, prompt=prompt, height=h, width=w, num_inference_steps=4, guidance_scale=1.0,
                       generator=torch.Generator("cpu").manual_seed(SEED)).images[0]
        save(f"flux-{mode}", img, time.time() - t, pasos=4, cuantizacion=f"bf16, {mode_mem}")
    del pipe
    free()


for name, fn in ((("flux", run_flux),) if LOTE else (("qwen", run_qwen), ("flux", run_flux))):
    try:
        fn()
    except Exception as exc:  # un motor que falla no tumba al otro; el error queda en tiempos.json
        import traceback

        traceback.print_exc()
        times[f"{name}-error"] = f"{type(exc).__name__}: {exc}"[:500]
    free()  # fuera del except: el traceback ya no retiene los pesos del motor que falló
    subprocess.run(["rm", "-rf", "/tmp/hf/hub"], check=False)  # disco: los pesos de un motor antes del siguiente
times["horas_gpu_sesion"] = round((time.time() - T0) / 3600, 3)
json.dump(times, open(f"{OUT}/tiempos.json", "w"), indent=1)
print("listo", times["horas_gpu_sesion"], "h", flush=True)
