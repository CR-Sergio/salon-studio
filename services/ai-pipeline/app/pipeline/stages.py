"""Pasos 1 y 2 del SRS §2.3 con los modelos de P-31.

Cada paso carga su modelo, lo usa y lo suelta (`with loaded(...)`) antes del siguiente: en 6 GB de VRAM no caben
juntos y así los tiempos medidos son los de una GPU modesta real. Con AI_FAKE_MODELS=1 se usan salidas sintéticas.
"""
import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline.gpu import device, fake, free_vram

LOCK = json.loads((Path(__file__).parent / "models.lock.json").read_text())

# Plan Fase 2 · Sprint 5: Grounding DINO detecta "mesa", "piso", "silla", "pista" y "arco" (el modelo entiende inglés).
CLASSES = [("mesa", "table"), ("piso", "floor"), ("silla", "chair"), ("pista", "dance floor"), ("arco", "arch")]
CLASS_ID = {es: i + 1 for i, (es, _) in enumerate(CLASSES)}  # 0 = fondo en el mapa de etiquetas
PROMPT = " ".join(f"{en}." for _, en in CLASSES)
BOX_THRESHOLD, TEXT_THRESHOLD = 0.30, 0.25


def _pretrained(cls, key: str, **kw):
    m = LOCK[key]
    return cls.from_pretrained(m["repo"], revision=m["revision"], **kw)


@contextmanager
def loaded(key: str):
    """Carga (procesador, modelo) en la GPU y los libera al salir."""
    from transformers import (AutoImageProcessor, AutoModelForDepthEstimation, AutoModelForZeroShotObjectDetection,
                              AutoProcessor, Sam2Model, Sam2Processor)

    classes = {"depth": (AutoImageProcessor, AutoModelForDepthEstimation),
               "detector": (AutoProcessor, AutoModelForZeroShotObjectDetection),
               "segmenter": (Sam2Processor, Sam2Model)}[key]
    processor = _pretrained(classes[0], key)
    model = _pretrained(classes[1], key).to(device()).eval()  # fp32: las GTX 16xx dan resultados negros en fp16
    try:
        yield processor, model
    finally:
        del model, processor
        free_vram()


def depth(image: Image.Image) -> np.ndarray:
    """Paso 1 · Depth-Map (Depth Anything V2 Small): profundidad relativa float32 del tamaño de la foto (cerca = mayor)."""
    w, h = image.size
    if fake():
        return np.tile(np.linspace(0, 1, h, dtype=np.float32)[:, None], (1, w))
    import torch

    with loaded("depth") as (processor, model), torch.inference_mode():
        inputs = processor(images=image, return_tensors="pt").to(model.device)
        out = processor.post_process_depth_estimation(model(**inputs), target_sizes=[(h, w)])
        return out[0]["predicted_depth"].float().cpu().numpy()


def detect(image: Image.Image) -> list[dict]:
    """Paso 2a · Grounding DINO: cajas de mesa, piso, silla, pista y arco."""
    w, h = image.size
    if fake():
        return [{"label": "piso", "score": 0.9, "box": [0, h * 0.6, w, h]},
                {"label": "mesa", "score": 0.8, "box": [w * 0.2, h * 0.5, w * 0.4, h * 0.7]}]
    import torch

    english = {en: es for es, en in CLASSES}
    with loaded("detector") as (processor, model), torch.inference_mode():
        inputs = processor(images=image, text=PROMPT, return_tensors="pt").to(model.device)
        r = processor.post_process_grounded_object_detection(model(**inputs), inputs.input_ids, threshold=BOX_THRESHOLD,
                                                             text_threshold=TEXT_THRESHOLD, target_sizes=[(h, w)])[0]
    found = []
    texts = r["text_labels"] if "text_labels" in r else r["labels"]  # sin tocar "labels": avisa que cambiará a ids
    for box, score, text in zip(r["boxes"].tolist(), r["scores"].tolist(), texts):
        label = english.get(text.strip()) or next((es for en, es in english.items() if en in text), None)
        if label:  # frases parciales del modelo ("dance") que no son ninguna clase se descartan
            found.append({"label": label, "score": round(score, 3), "box": [round(v, 1) for v in box]})
    return found


def segment(image: Image.Image, detections: list[dict]) -> list[np.ndarray]:
    """Paso 2b · SAM 2: una máscara booleana por caja detectada."""
    w, h = image.size
    if fake() or not detections:
        out = []
        for d in detections:
            m = np.zeros((h, w), bool)
            x0, y0, x1, y1 = (int(v) for v in d["box"])
            m[y0:y1, x0:x1] = True
            out.append(m)
        return out
    import torch

    with loaded("segmenter") as (processor, model), torch.inference_mode():
        inputs = processor(images=image, input_boxes=[[d["box"] for d in detections]], return_tensors="pt").to(model.device)
        outputs = model(**inputs, multimask_output=False)
        masks = processor.post_process_masks(outputs.pred_masks.cpu(), inputs["original_sizes"])[0]
    return [m.squeeze().numpy().astype(bool) for m in masks]
