"""Fase 2-D del diagnóstico: lote de renders SDXL para Kaggle (MrM 07/11/2026: corre en la T4, sin offload a CPU).

    python -m scripts.diag_render_lote preparar [auto|corregidas]   # → datos/kaggle-render/ (dataset PRIVADO de Kaggle)

Por foto del render (etiquetado/indice.json): la foto al tamaño de trabajo, su mapa de etiquetas (automático del
producto o corregido a mano), su profundidad y el pedido estándar (Crossback roble, Velvet Terracota, vajilla de filo
dorado, centro bajo con rosas pastel, luz WARM) en el modo de su sección: Vestir en mesas_base, Reestilizar en
mesas_montadas. El código del pipeline va en app.tar.gz (el mismo del producto, sin cambios); las correcciones de
calibración (scripts/calibracion.py: por mesa, alcance a la mesa del frente, vajilla por clase propia) van aparte y el
notebook las aplica en memoria.
"""
import json
import shutil
import sys
import tarfile
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline import stages
from scripts import bakeoff, calibracion

ROOT = Path("/datos/dataset-salones/etiquetado")
OUT = Path("/datos/kaggle-render")
APP = Path("/app/app")
LIGHT = "WARM"


def _items(its: dict, mode: str) -> list[dict]:
    """El pedido estándar; en Reestilizar cada pieza de vajilla con su clase propia (corrección de calibración 2)."""
    kinds = {"plato": "plato", "copa": "copa", "cubierto": "cubierto", "servilleta": "servilleta"}
    out = bakeoff.payload_items(its, mode)
    for it in out:
        if mode == "reestilizar" and it["id"] in kinds:
            it["candidates"] = calibracion.candidates(kinds[it["id"]])
    return out


def preparar(masks: str) -> None:
    index = json.loads((ROOT / "indice.json").read_text(encoding="utf-8"))
    its = bakeoff.items()
    for d in ("fotos", "mascaras", "parches"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    with tarfile.open(OUT / "app.tar.gz", "w:gz") as tar:
        tar.add(APP, arcname="app", filter=lambda t: None if "__pycache__" in t.name else t)
    shutil.copy2(Path("/app/scripts/calibracion.py"), OUT / "calibracion.py")
    for k, it in its.items():
        it["patch"].save(OUT / "parches" / f"{k}.png")
    pedidos = []
    for r in index:
        if not r["render"]:
            continue
        mode = "vestir" if r["modo"] == "Vestir" else "reestilizar"
        shutil.copy2(ROOT / "imagenes" / f"{r['id']}.jpg", OUT / "fotos" / f"{r['id']}.jpg")
        src = ROOT / ("auto" if masks == "auto" else "corregidas")
        labels = src / f"{r['id']}_labels.png"
        if not labels.exists():
            continue  # sin máscara corregida todavía
        chairs = list(np.load(ROOT / "auto" / f"{r['id']}_insts.npz")["silla"])  # instancias de silla del producto
        scoped, keep = calibracion.scope(np.asarray(Image.open(labels)), chairs, stages.CLASS_ID)
        Image.fromarray(scoped).save(OUT / "mascaras" / f"{r['id']}_{masks}_labels.png")
        shutil.copy2(ROOT / "auto" / f"{r['id']}_depth.png", OUT / "mascaras" / f"{r['id']}_depth.png")
        pedidos.append({"id": r["id"], "modo": mode, "mascaras": masks, "seccion": r["seccion"],
                        "items": _items(its, mode), "lighting_preset": LIGHT, "sillas_en_alcance": len(keep),
                        "class_ids": {n: c for n, c in stages.CLASS_ID.items() if n not in ("fondo", "piso")}})
    f = OUT / "pedidos.json"
    old = [p for p in json.loads(f.read_text(encoding="utf-8")) if p["mascaras"] != masks] if f.exists() else []
    f.write_text(json.dumps(old + pedidos, indent=1, ensure_ascii=False), encoding="utf-8")
    print("pedidos", masks, len(pedidos), "· total", len(old) + len(pedidos))


if __name__ == "__main__":
    if sys.argv[1] == "preparar":
        preparar(sys.argv[2] if len(sys.argv) > 2 else "auto")
