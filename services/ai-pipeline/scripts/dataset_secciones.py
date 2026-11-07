"""Fase 1 del diagnóstico: sección de cada foto limpia y casi-duplicados (MrM 07/11/2026).

    python -m scripts.dataset_secciones detectar   # Grounding DINO con TODAS las clases del vocabulario → detecciones.jsonl (reanudable)
    python -m scripts.dataset_secciones asignar    # sección + grupos de casi-duplicados → secciones.csv y calibracion_masiva/<sección>/

La sección sale sobre todo de las etiquetas HUMANAS de Open Images y de la escena de Places365; el detector solo separa
mesas montadas de mesas base. Así la etapa A (calidad de la detección) no se mide con las decisiones del propio
detector. Las detecciones se guardan y la etapa A las reutiliza.
"""
import csv
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path("/datos/dataset-salones")
WORK = ROOT / "_trabajo"
CLEAN = WORK / "limpias"
DETS = WORK / "detecciones.jsonl"
OUT_CSV = WORK / "secciones.csv"
MASSIVE = ROOT / "calibracion_masiva"
SECTIONS = ["mesas_montadas", "mesas_base", "entrada", "pista_escenario", "mesa_postres", "jardin", "photobooth_arco", "salon_vacio"]
CUE = 0.35  # confianza mínima de una detección para usarla como pista de sección
NEAR_DUP = 0.95  # coseno SigLIP: la misma toma recortada o recomprimida (se agrupa, no se borra)
GARDEN = {"formal_garden", "botanical_garden", "topiary_garden", "roof_garden", "lawn", "patio", "restaurant_patio",
          "gazebo/exterior", "pavilion", "courtyard", "beer_garden"}
STAGE = {"stage/indoor", "stage/outdoor", "discotheque", "auditorium"}
ENTRANCE = {"lobby", "entrance_hall", "atrium/public"}
HALL = {"ballroom", "banquet_hall", "conference_center", "dining_hall"}
EVENT = {"Wedding", "Wedding reception", "Banquet", "Ballroom", "Function hall"}


def _has(dets: list[dict], *names: str, n: int = 1) -> bool:
    return sum(d["label"] in names and d["score"] >= CUE for d in dets) >= n


def section(labels: set[str], venue: str, dets: list[dict]) -> str:
    """Una sección por foto, en orden de prioridad; "otro" si no encaja (se descarta)."""
    table = _has(dets, "mesa", "mantel")
    if "Photo booth" in labels or ("Arch" in labels and labels & {"Wedding", "Wedding reception", "Garden"}):
        return "photobooth_arco"
    if labels & {"Dessert", "Wedding cake", "Buffet"} and table:
        return "mesa_postres"
    if (venue in STAGE or "Stage" in labels or _has(dets, "pista", "escenario")) and (labels & EVENT or venue in {"discotheque", "ballroom", "banquet_hall"}):
        return "pista_escenario"  # un escenario de concierto o teatro no es la pista de un salón
    if venue in GARDEN or "Garden" in labels:
        return "jardin"
    if table and _has(dets, "silla"):
        return "mesas_montadas" if _has(dets, "vajilla", "copa", "cubierteria") else "mesas_base"
    if venue in ENTRANCE:
        return "entrada"
    if venue in HALL and not table and not _has(dets, "silla", n=2):
        return "salon_vacio"
    return "otro"


def detectar() -> None:
    from app.pipeline import stages

    names = list(stages.CLASSES)
    done = {json.loads(line)["image_id"] for line in DETS.open(encoding="utf-8")} if DETS.exists() else set()
    ids = [r["image_id"] for r in csv.DictReader((WORK / "limpieza.csv").open(encoding="utf-8")) if r["estado"] == "ok" and r["image_id"] not in done]
    with DETS.open("a", encoding="utf-8") as f:
        for k, i in enumerate(ids, 1):
            img = Image.open(CLEAN / f"{i}.jpg").convert("RGB")
            dets = stages.detect(img, names)
            f.write(json.dumps({"image_id": i, "w": img.width, "h": img.height,
                                "dets": [{"label": d["label"], "score": round(float(d["score"]), 3), "box": [round(float(v), 1) for v in d["box"]]}
                                         for d in dets]}) + "\n")
            if k % 200 == 0:
                f.flush()
                print(k, "/", len(ids), flush=True)


def _near_dup_groups(ids: list[str]) -> dict[str, str]:
    from app.pipeline import texture as tex

    embs = []
    for k in range(0, len(ids), 64):
        embs.append(tex.embed_images([Image.open(CLEAN / f"{i}.jpg").convert("RGB") for i in ids[k:k + 64]]))
    e = np.concatenate(embs) if embs else np.zeros((0, 1))
    parent = list(range(len(ids)))

    def root(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a in range(len(ids)):
        sims = e[a + 1:] @ e[a]
        for b in np.nonzero(sims >= NEAR_DUP)[0] + a + 1:
            parent[root(int(b))] = root(a)
    return {i: f"g{root(k):05d}" for k, i in enumerate(ids)}


def asignar() -> None:
    labels = {r["image_id"]: set(r["labels"].split("|")) for r in csv.DictReader((WORK / "oi_candidatos.csv").open(encoding="utf-8"))}
    clean = {r["image_id"]: r for r in csv.DictReader((WORK / "limpieza.csv").open(encoding="utf-8")) if r["estado"] == "ok"}
    dets = {d["image_id"]: d["dets"] for d in map(json.loads, DETS.open(encoding="utf-8"))}
    rows = []
    for i, r in clean.items():
        if i in dets:
            rows.append({"image_id": i, "seccion": section(labels.get(i, set()), r["venue"], dets[i]), "venue": r["venue"],
                         "etiquetas_oi": "|".join(sorted(labels.get(i, set()))), "pii_faces": r["pii_faces"], "ancho": r["ancho"], "alto": r["alto"]})
    keep = [r for r in rows if r["seccion"] != "otro"]
    groups = _near_dup_groups([r["image_id"] for r in keep])
    for r in keep:
        r["near_dup_group"] = groups[r["image_id"]]
        dst = MASSIVE / r["seccion"] / f"{r['image_id']}.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            shutil.copy2(CLEAN / f"{r['image_id']}.jpg", dst)
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["image_id", "seccion", "venue", "etiquetas_oi", "pii_faces", "ancho", "alto", "near_dup_group"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["seccion"], r["image_id"])))
    counts = {s: sum(r["seccion"] == s for r in rows) for s in SECTIONS + ["otro"]}
    print("por sección:", counts, "· grupos de casi-duplicados con más de 1:",
          sum(1 for g in set(groups.values()) if list(groups.values()).count(g) > 1))


if __name__ == "__main__":
    {"detectar": detectar, "asignar": asignar}[sys.argv[1]]()
