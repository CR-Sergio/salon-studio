"""Fase 1 del diagnóstico: limpieza de los candidatos de Open Images (MrM 07/11/2026).

    python -m scripts.dataset_limpiar          # reanudable: salta lo ya procesado

Por imagen: rotación de Open Images (se excluyen las rotadas: el sentido no está documentado sin ambigüedad), lado largo
a 1600 px, dHash (duplicado exacto = fuera), escena con Places365 (solo los PESOS, CC BY; sus imágenes no se usan) para
descartar lo que no es un venue, caras con YuNet (OpenCV Zoo, MIT): si la gente es el tema se excluye, si no se
difuminan. Se guarda sin EXIF/GPS (la orientación ya quedó en los píxeles) y se BORRA el original (instrucción de MrM).
Los casi-duplicados (embeddings) se agrupan después, en dataset_secciones.
"""
import csv
import hashlib
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

ROOT = Path("/datos/dataset-salones")
WORK = ROOT / "_trabajo"
RAW, CLEAN = WORK / "raw", WORK / "limpias"
MODELS = WORK / "modelos"
LOG = WORK / "limpieza.csv"
LONG_SIDE = 1600
PLACES = ("http://places2.csail.mit.edu/models_places365/resnet18_places365.pth.tar", "resnet18_places365.pth.tar")
PLACES_CATS = ("https://raw.githubusercontent.com/CSAILVision/places365/master/categories_places365.txt", "categories_places365.txt")
YUNET = ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx", "yunet_2023mar.onnx")
VENUE = {"ballroom", "banquet_hall", "conference_center", "dining_hall", "dining_room", "reception", "restaurant", "atrium/public",
         "lobby", "entrance_hall", "stage/indoor", "stage/outdoor", "discotheque", "auditorium", "beer_hall", "beer_garden",
         "formal_garden", "botanical_garden", "topiary_garden", "roof_garden", "lawn", "patio", "restaurant_patio", "gazebo/exterior",
         "pavilion", "courtyard", "bakery/shop", "candy_store", "hangar/indoor"}
VENUE_TOP = 5  # una categoría de venue entre las 5 primeras
FACE_AREA_MAX = 0.01  # caras que cubren más del 1 % de la foto: la gente es el tema → fuera (con 3 % pasaban parejas y grupos)
FACES_MAX = 3  # más de 3 caras: foto de gente, no del lugar
FACE_SCORE = 0.6  # con 0.8 se escapaban caras de perfil y pequeñas
FIELDS = ["image_id", "estado", "motivo", "places_top3", "venue", "caras", "pii_faces", "dhash", "ancho", "alto"]


def _fetch(url: str, name: str) -> Path:
    MODELS.mkdir(parents=True, exist_ok=True)
    dst = MODELS / name
    if not dst.exists():
        urllib.request.urlretrieve(url, dst)  # URL fija (proyecto Places365 / OpenCV Zoo), no viene de un usuario
        print(name, hashlib.sha256(dst.read_bytes()).hexdigest()[:16], flush=True)
    return dst


def dhash(img: Image.Image, size: int = 8) -> str:
    g = np.asarray(img.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS), np.int16)
    bits = (g[:, 1:] > g[:, :-1]).ravel()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def places_model():
    import torch
    import torchvision

    m = torchvision.models.resnet18(num_classes=365)
    ck = torch.load(_fetch(*PLACES), map_location="cpu", weights_only=True)  # solo tensores: sin deserializar objetos arbitrarios
    m.load_state_dict({k.replace("module.", ""): v for k, v in ck["state_dict"].items()})
    cats = [line.split()[0][3:] for line in _fetch(*PLACES_CATS).read_text().splitlines()]
    return m.eval().to("cuda" if torch.cuda.is_available() else "cpu"), cats


def places_top(model, cats, img: Image.Image) -> list[tuple[str, float]]:
    import torch

    x = np.asarray(img.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR), np.float32) / 255
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    t = torch.from_numpy(x.transpose(2, 0, 1)[None].astype(np.float32)).to(next(model.parameters()).device)
    with torch.inference_mode():
        p = torch.softmax(model(t), 1)[0].cpu().numpy()
    return [(cats[i], float(p[i])) for i in np.argsort(-p)[:VENUE_TOP]]


def faces(detector, img: Image.Image) -> list[tuple[int, int, int, int]]:
    import cv2

    arr = cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2BGR)
    detector.setInputSize((arr.shape[1], arr.shape[0]))
    _, found = detector.detect(arr)
    return [tuple(int(v) for v in f[:4]) for f in (found if found is not None else []) if f[-1] >= FACE_SCORE]


def blur(img: Image.Image, boxes: list) -> Image.Image:
    out = img.copy()
    for x, y, w, h in boxes:
        m = int(0.25 * max(w, h))
        box = (max(0, x - m), max(0, y - m), min(img.width, x + w + m), min(img.height, y + h + m))
        out.paste(out.crop(box).filter(ImageFilter.GaussianBlur(max(6, w // 3))), box[:2])
    return out


def main() -> None:
    import cv2

    CLEAN.mkdir(parents=True, exist_ok=True)
    done = {r["image_id"] for r in csv.DictReader(LOG.open(encoding="utf-8"))} if LOG.exists() else set()
    seen = {r["dhash"] for r in csv.DictReader(LOG.open(encoding="utf-8")) if r["estado"] == "ok"} if LOG.exists() else set()
    rows = [r for name in ("oi_candidatos.csv", "commons_candidatos.csv") if (WORK / name).exists()
            for r in csv.DictReader((WORK / name).open(encoding="utf-8")) if r["image_id"] not in done]
    model, cats = places_model()
    det = cv2.FaceDetectorYN.create(str(_fetch(*YUNET)), "", (320, 320), FACE_SCORE)
    new = not LOG.exists()
    with LOG.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        for k, r in enumerate(rows, 1):
            src = RAW / f"{r['image_id']}.jpg"
            out = {"image_id": r["image_id"], "estado": "fuera"}
            if not src.exists():
                continue
            try:
                img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
            except Exception as exc:  # archivo dañado: se reporta y se borra
                out["motivo"] = f"ilegible {type(exc).__name__}"
                w.writerow(out)
                src.unlink()
                continue
            img.thumbnail((LONG_SIDE, LONG_SIDE), Image.Resampling.LANCZOS)
            h = dhash(img)
            top = places_top(model, cats, img)
            fc = faces(det, img)
            area = sum(b[2] * b[3] for b in fc) / (img.width * img.height)
            out.update(places_top3="|".join(f"{c}:{p:.2f}" for c, p in top[:3]), dhash=h, ancho=img.width, alto=img.height,
                       venue=next((c for c, _ in top if c in VENUE), ""), caras=len(fc))
            if r["rotation"] not in ("0", "0.0", ""):
                out["motivo"] = "rotacion"
            elif h in seen:
                out["motivo"] = "duplicado_exacto"
            elif not out["venue"]:
                out["motivo"] = "no_venue"
            elif area > FACE_AREA_MAX or len(fc) > FACES_MAX:
                out.update(motivo="gente_es_el_tema", pii_faces="excluded")
            else:
                (blur(img, fc) if fc else img).save(CLEAN / f"{r['image_id']}.jpg", quality=92)  # PIL no copia el EXIF
                out.update(estado="ok", pii_faces="blurred" if fc else "none")
                seen.add(h)
            w.writerow(out)
            src.unlink()  # el original de Open Images se borra después de la limpieza
            if k % 1000 == 0:
                f.flush()
                print(k, "/", len(rows), flush=True)


if __name__ == "__main__":
    main()
