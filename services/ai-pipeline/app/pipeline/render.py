"""Paso 4 del SRS §2.3 · Inpainting condicional (ControlNet Depth + IP-Adapter) — vista previa, Sprint 6.

- SDXL con el UNet de **SDXL-Lightning de 4 pasos** (P-23; no SDXL-Turbo) + ControlNet Depth (mapa del paso 1) +
  IP-Adapter con **una máscara por insumo** (cada región toma la textura de su insumo, sin mezclarse).
- Solo se repinta la silueta completa de lo que se reemplaza, ampliada unos pixeles (DEC 06/11/2026); lo demás de la
  foto queda idéntico (composición final con la foto original). "fondo" nunca se repinta fuera de esas siluetas.
- GTX 1660 (6 GB): se carga por fases — textos → imagen de referencia → UNet — liberando VRAM entre fases, VAE fp16-fix y
  CPU offload del UNet (DEC 06/11/2026). Con más VRAM (RunPod) el mismo código deja todo en la GPU.
"""
import hashlib
import json
import logging
import os
import time

import numpy as np
from PIL import Image, ImageFilter

from app.pipeline import fetch_image, jpeg, put
from app.pipeline import texture as tex
from app.pipeline.gpu import device, fake, free_vram, gpu_info
from app.pipeline.stages import LOCK

WORKING_LONG_SIDE = 1024
STEPS = 4  # SDXL-Lightning 4-step
CONTROLNET_SCALE = 0.55
IP_ADAPTER_SCALE = 0.9
DILATE_PX = 6  # "silueta ampliada unos pixeles" (DEC 06/11/2026)
FEATHER_PX = 3
LIGHTING = {  # SRS §5 lighting_preset → descripción de la escena
    "WARM": "warm golden evening lighting, soft ambient glow",
    "AMBER": "amber candlelight, intimate romantic atmosphere",
    "RGB_PARTY": "colorful RGB party lighting, vibrant celebration",
    "NATURAL_DAY": "bright natural daylight, soft shadows",
}
CLASS_NOUN = {"mesa": "banquet table", "mantel": "tablecloth", "silla": "chairs", "vajilla": "tableware and glassware",
              "pista": "dance floor", "escenario": "stage", "arco": "decorative arch", "entrada": "entrance", "carpa": "tent", "piso": "floor"}
RENDER_KEYS = ("sdxl_base", "render_unet", "vae", "controlnet_depth", "ip_adapter", "embedder")
log = logging.getLogger("ai-pipeline.render")
MODELS_VERSION = hashlib.sha256(json.dumps({k: LOCK[k]["revision"] for k in RENDER_KEYS}, sort_keys=True).encode()
                                + f"{STEPS}{CONTROLNET_SCALE}{IP_ADAPTER_SCALE}{DILATE_PX}".encode()).hexdigest()[:12]


def working_size(w: int, h: int) -> tuple[int, int]:
    """Lado largo 1024 y ambos lados múltiplos de 64 (lo que pide el UNet de SDXL)."""
    s = WORKING_LONG_SIDE / max(w, h)
    return max(64, round(w * s / 64) * 64), max(64, round(h * s / 64) * 64)


def dilate(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0 or not mask.any():
        return mask
    return np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(px * 2 + 1))) > 127


def composite(original: Image.Image, generated: Image.Image, region: np.ndarray) -> Image.Image:
    """Mezcla suave en el borde, pero solo DENTRO de la región: fuera de ella cada pixel es el de la foto original."""
    alpha = np.asarray(Image.fromarray(region.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(FEATHER_PX)), np.float32) / 255
    alpha = np.where(region, np.maximum(alpha, 0.5), 0.0)[..., None]  # dentro: al menos 50 %, afuera: 0
    out = np.asarray(original, np.float32) * (1 - alpha) + np.asarray(generated, np.float32) * alpha
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def plan(payload: dict, labels: np.ndarray) -> tuple[list[dict], list[dict]]:
    """Embedding Match: qué insumo va en qué clase de la foto. Devuelve (asignaciones, avisos)."""
    present = {name: cid for name, cid in payload["photo"]["class_ids"].items() if (labels == cid).any()}
    assignments, warnings, taken = [], [], {}
    for item in payload["items"]:
        candidates = [c for c in item["candidates"] if c in present]
        if not candidates:
            warnings.append({"item_id": item["id"], "code": "NO_TARGET",
                             "message": f"En esta foto no hay dónde poner «{item['name']}»."})
            continue
        try:
            img = fetch_image(item["patch_url"]) if item.get("patch_url") else tex.patch(tex.fetch_texture(item["texture_url"]))
        except Exception as exc:  # cualquier falla de la textura se reporta (nunca se inventa una)
            reason = str(exc) if isinstance(exc, tex.TextureError) else "la imagen no se pudo descargar"  # mensajes fijos
            if not isinstance(exc, tex.TextureError):
                status_code = getattr(getattr(exc, "response", None), "status_code", "")
                log.warning("Textura de %s: %s %s", item["id"], type(exc).__name__, status_code)  # sin URL: puede traer una firma
            warnings.append({"item_id": item["id"], "code": "TEXTURE_ERROR", "message": f"No se pudo leer la textura de «{item['name']}»: {reason}."})
            continue
        emb = np.asarray(item["embedding"], np.float32) if item.get("embedding") else tex.embed_images([img])[0]
        target, scores = tex.match(emb, candidates)
        if target in taken:
            warnings.append({"item_id": item["id"], "code": "DUPLICATE_TARGET",
                             "message": f"«{item['name']}» y «{taken[target]}» van en el mismo lugar ({target}); se usó «{taken[target]}»."})
            continue
        taken[target] = item["name"]
        assignments.append({"item_id": item["id"], "name": item["name"], "class": target, "class_id": present[target],
                            "scores": scores, "patch": img})
    return assignments, warnings


# ---------- difusión (por fases, para caber en 6 GB) ----------
def _prompt_embeds(prompt: str):
    import torch
    from diffusers import StableDiffusionXLPipeline
    from transformers import CLIPTextModel, CLIPTextModelWithProjection, CLIPTokenizer

    m = LOCK["sdxl_base"]
    kw = dict(revision=m["revision"], torch_dtype=torch.float16, variant="fp16")
    te1 = CLIPTextModel.from_pretrained(m["repo"], subfolder="text_encoder", **kw).to(device())
    te2 = CLIPTextModelWithProjection.from_pretrained(m["repo"], subfolder="text_encoder_2", **kw).to(device())
    pipe = StableDiffusionXLPipeline(vae=None, text_encoder=te1, text_encoder_2=te2, unet=None, scheduler=None,
                                     tokenizer=CLIPTokenizer.from_pretrained(m["repo"], subfolder="tokenizer", revision=m["revision"]),
                                     tokenizer_2=CLIPTokenizer.from_pretrained(m["repo"], subfolder="tokenizer_2", revision=m["revision"]))
    try:
        with torch.inference_mode():
            embeds, _, pooled, _ = pipe.encode_prompt(prompt, device=device(), num_images_per_prompt=1, do_classifier_free_guidance=False)
        return embeds, pooled
    finally:
        del pipe, te1, te2
        free_vram()


def _image_embeds(patches: list[Image.Image]):
    """Embeddings del IP-Adapter (CLIP ViT-H) de cada textura: forma (1, n_insumos, 1024)."""
    import torch
    from transformers import CLIPImageProcessor, CLIPVisionModelWithProjection

    m = LOCK["ip_adapter"]
    enc = CLIPVisionModelWithProjection.from_pretrained(m["repo"], subfolder="models/image_encoder", revision=m["revision"],
                                                        torch_dtype=torch.float16).to(device())
    try:
        with torch.inference_mode():
            pixels = CLIPImageProcessor()(images=patches, return_tensors="pt").pixel_values.to(device(), torch.float16)
            return enc(pixels).image_embeds.unsqueeze(0)
    finally:
        del enc
        free_vram()


def _inpaint(image, mask, control, prompt_embeds, pooled, ip_embeds, ip_masks, seed: int):
    import torch
    from accelerate import init_empty_weights
    from diffusers import AutoencoderKL, ControlNetModel, EulerDiscreteScheduler, StableDiffusionXLControlNetInpaintPipeline, UNet2DConditionModel
    from diffusers.image_processor import IPAdapterMaskProcessor
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file

    base, light = LOCK["sdxl_base"], LOCK["render_unet"]
    with init_empty_weights():
        unet = UNet2DConditionModel.from_config(UNet2DConditionModel.load_config(base["repo"], subfolder="unet", revision=base["revision"]))
    unet.load_state_dict(load_file(hf_hub_download(light["repo"], light["files"][0], revision=light["revision"])), assign=True)
    unet = unet.to(torch.float16)
    cn = LOCK["controlnet_depth"]
    controlnet = ControlNetModel.from_pretrained(cn["repo"], revision=cn["revision"], variant="fp16", torch_dtype=torch.float16)
    vae = AutoencoderKL.from_pretrained(LOCK["vae"]["repo"], revision=LOCK["vae"]["revision"], torch_dtype=torch.float16)
    scheduler = EulerDiscreteScheduler.from_pretrained(base["repo"], subfolder="scheduler", revision=base["revision"], timestep_spacing="trailing")
    pipe = StableDiffusionXLControlNetInpaintPipeline(vae=vae, text_encoder=None, text_encoder_2=None, tokenizer=None, tokenizer_2=None,
                                                      unet=unet, controlnet=controlnet, scheduler=scheduler)
    ipa = LOCK["ip_adapter"]
    pipe.load_ip_adapter(ipa["repo"], subfolder="sdxl_models", weight_name="ip-adapter_sdxl_vit-h.safetensors",
                         image_encoder_folder=None, revision=ipa["revision"])
    pipe.set_ip_adapter_scale(IP_ADAPTER_SCALE)
    gpu = gpu_info()
    if "GTX 16" in (gpu.get("gpu") or ""):
        # GTX 16xx: los kernels optimizados de atención dan NaN en fp16 (imagen negra); el kernel "math" no
        torch.backends.cuda.enable_flash_sdp(False)
        torch.backends.cuda.enable_mem_efficient_sdp(False)
        torch.backends.cuda.enable_math_sdp(True)
        if os.environ.get("RENDER_GTX16_CUDNN", "off") == "off":
            torch.backends.cudnn.enabled = False  # convoluciones fp16 de cuDNN dan NaN en TU116
    free = gpu.get("vram_free_mb", 0)
    mode = "gpu" if free > 14000 else "model_offload" if free > 9000 else "sequential_offload"
    if mode == "gpu":
        pipe.to(device())
    elif mode == "model_offload":
        pipe.enable_model_cpu_offload()
    else:
        pipe.enable_sequential_cpu_offload()  # 6 GB: el UNet (4.9 GB) no cabe entero; se pasa por partes
    masks = IPAdapterMaskProcessor().preprocess(ip_masks, height=image.height, width=image.width)
    masks = [masks.reshape(1, masks.shape[0], masks.shape[2], masks.shape[3])]
    try:
        with torch.inference_mode():
            out = pipe(prompt_embeds=prompt_embeds, pooled_prompt_embeds=pooled, image=image, mask_image=mask, control_image=control,
                       ip_adapter_image_embeds=[ip_embeds], cross_attention_kwargs={"ip_adapter_masks": masks},
                       num_inference_steps=STEPS, guidance_scale=0.0, strength=1.0, controlnet_conditioning_scale=CONTROLNET_SCALE,
                       height=image.height, width=image.width, generator=torch.Generator("cpu").manual_seed(seed)).images[0]
        return out, mode
    finally:
        del pipe, unet, controlnet, vae
        free_vram()


def _fake_inpaint(image: Image.Image, assignments: list[dict], regions: list[np.ndarray]) -> Image.Image:
    """Modelos falsos: cada región se llena con el color promedio de su textura (determinista, para las pruebas)."""
    out = np.asarray(image).copy()
    for a, r in zip(assignments, regions):
        out[r] = np.asarray(a["patch"].resize((8, 8))).reshape(-1, 3).mean(axis=0)
    return Image.fromarray(out)


def paint(image: Image.Image, depth: Image.Image, assignments: list[dict], regions: list[np.ndarray], lighting: str,
          seed: int) -> tuple[Image.Image, str]:
    """Paso 4: pinta cada región con la textura de su insumo y compone sobre la foto. Devuelve (imagen, modo de memoria)."""
    union = np.logical_or.reduce(regions)
    if fake():
        return composite(image, _fake_inpaint(image, assignments, regions), union), "fake"
    prompt = ", ".join(["professional photograph of an elegant event venue"]
                       + [f"{CLASS_NOUN.get(a['class'], a['class'])} ({a['name']})" for a in assignments]
                       + [LIGHTING[lighting], "photorealistic, sharp focus, high detail"])
    prompt_embeds, pooled = _prompt_embeds(prompt)
    ip_embeds = _image_embeds([a["patch"] for a in assignments])
    d = np.asarray(depth.resize(image.size, Image.Resampling.BILINEAR))
    control = Image.fromarray(np.stack([d] * 3, axis=-1))
    mask = Image.fromarray(union.astype(np.uint8) * 255)
    ip_masks = [Image.fromarray(r.astype(np.uint8) * 255) for r in regions]
    generated, mode = _inpaint(image, mask, control, prompt_embeds, pooled, ip_embeds, ip_masks, seed)
    return composite(image, generated.resize(image.size), union), mode


def render(payload: dict) -> dict:
    t0 = time.perf_counter()
    photo = fetch_image(payload["photo"]["source_url"])
    size = working_size(*photo.size)
    image = photo.resize(size, Image.Resampling.LANCZOS)
    labels = np.asarray(fetch_image(payload["photo"]["segmentation_url"]).convert("L").resize(size, Image.Resampling.NEAREST))
    assignments, warnings = plan(payload, labels)
    if not assignments:
        raise ValueError("Ningún insumo se pudo representar: " + " ".join(w["message"] for w in warnings))
    regions = [dilate(labels == a["class_id"], DILATE_PX) for a in assignments]
    union = np.logical_or.reduce(regions)
    t1 = time.perf_counter()
    depth = fetch_image(payload["photo"]["depth_url"]).convert("L")
    final, mode = paint(image, depth, assignments, regions, payload["lighting_preset"], int(payload["seed"]))
    t2 = time.perf_counter()
    put(payload["upload_url"], jpeg(final), "image/jpeg")
    return {"width": size[0], "height": size[1], "memory_mode": mode, "models_version": MODELS_VERSION,
            "assignments": [{k: v for k, v in a.items() if k != "patch"} for a in assignments], "warnings": warnings,
            "repainted_pct": round(100 * float(union.mean()), 2),
            "prepare_ms": round((t1 - t0) * 1000), "diffusion_ms": round((t2 - t1) * 1000), "gpu": gpu_info().get("gpu")}


def embed_item(payload: dict) -> dict:
    """EMBED_ITEM (P-27): al dar de alta una textura en el catálogo → parche guardado + embedding SigLIP."""
    img = tex.patch(tex.fetch_texture(payload["texture_url"]))
    put(payload["patch_upload_url"], jpeg(img), "image/jpeg")
    return {"embedding": [round(float(v), 6) for v in tex.embed_images([img])[0]], "texture_url": payload["texture_url"]}
