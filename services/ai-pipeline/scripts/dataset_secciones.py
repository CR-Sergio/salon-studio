"""Fase 1 del diagnóstico: sección de cada foto limpia y casi-duplicados (MrM 07/11/2026).

    python -m scripts.dataset_secciones detectar     # vajilla/copa/cubiertos, solo en fotos con mesa y silla → detecciones.jsonl
    python -m scripts.dataset_secciones asignar      # sección + casi-duplicados → secciones.csv y calibracion_masiva/<sección>/
    python -m scripts.dataset_secciones detectar_a   # etapa A: detección COMPLETA del producto en una muestra estratificada

La sección sale de las etiquetas HUMANAS de Open Images (incluidas las clases presentes de mesa, silla, plato, copa y
cubiertos) y de la escena de Places365; el detector solo separa montadas de base cuando no hay etiqueta humana de
vajilla. Así la etapa A no se mide con decisiones del propio detector. La detección completa (~12 s por foto en la
GTX 1660) no cabe en las 18 mil fotos: va en una muestra de hasta SAMPLE_A por sección (±5 puntos al 95 %).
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
DETS_A = WORK / "detecciones_completas.jsonl"
SAMPLE_A = 300
TABLEWARE = ("vajilla", "copa", "cubierteria")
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


def evidence(labels: set[str], present: set[str]) -> tuple[bool, bool]:
    """(hay mesa, hay silla) según las etiquetas humanas de la foto."""
    return bool("mesa" in present or labels & {"Table", "Tablecloth", "Banquet", "Centrepiece"}), bool("silla" in present or "Chair" in labels)


def section(labels: set[str], venue: str, present: set[str], dets: list[dict]) -> str:
    """Una sección por foto, en orden de prioridad; "otro" si no encaja (se descarta)."""
    table, chair = evidence(labels, present)
    if "Photo booth" in labels or ("Arch" in labels and labels & {"Wedding", "Wedding reception", "Garden"}):
        return "photobooth_arco"
    if labels & {"Dessert", "Wedding cake", "Buffet"} and table:
        return "mesa_postres"
    if "Dance floor" in labels:
        return "pista_escenario"
    if (venue in STAGE or "Stage" in labels) and (labels & EVENT or venue in {"discotheque", "ballroom", "banquet_hall"}):
        return "pista_escenario"  # un escenario de concierto o teatro no es la pista de un salón
    if venue in GARDEN or "Garden" in labels:
        return "jardin"
    if table and chair:
        return "mesas_montadas" if present & set(TABLEWARE) or _has(dets, *TABLEWARE) else "mesas_base"
    if venue in ENTRANCE:
        return "entrada"
    if venue in HALL and not table and not chair:
        return "salon_vacio"
    return "otro"


def _context() -> tuple[dict, dict, dict]:
    labels = {r["image_id"]: set(r["labels"].split("|")) for name in ("oi_candidatos.csv", "commons_candidatos.csv")
              if (WORK / name).exists() for r in csv.DictReader((WORK / name).open(encoding="utf-8"))}
    present = {g["image_id"]: set(g["presentes"]) for g in map(json.loads, (WORK / "oi_gt.jsonl").open(encoding="utf-8"))}
    clean = {r["image_id"]: r for r in csv.DictReader((WORK / "limpieza.csv").open(encoding="utf-8")) if r["estado"] == "ok"}
    return labels, present, clean


def _run(ids: list[str], names: list[str] | None, out: Path) -> None:
    from app.pipeline import stages

    names = names or [n for n in stages.CLASSES if n not in ("piso", "fondo")]  # superficies: no las usa la etapa A
    done = {json.loads(line)["image_id"] for line in out.open(encoding="utf-8")} if out.exists() else set()
    todo = [i for i in ids if i not in done]
    with out.open("a", encoding="utf-8") as f:
        for k, i in enumerate(todo, 1):
            img = Image.open(CLEAN / f"{i}.jpg").convert("RGB")
            dets = stages.detect(img, names)
            f.write(json.dumps({"image_id": i, "w": img.width, "h": img.height,
                                "dets": [{"label": d["label"], "score": round(float(d["score"]), 3), "box": [round(float(v), 1) for v in d["box"]]}
                                         for d in dets]}) + chr(10))
            if k % 100 == 0:
                f.flush()
                print(k, "/", len(todo), flush=True)


def detectar() -> None:
    labels, present, clean = _context()
    ids = [i for i in clean if all(evidence(labels.get(i, set()), present.get(i, set()))) and not present.get(i, set()) & set(TABLEWARE)]
    print("fotos con mesa y silla sin etiqueta humana de vajilla:", len(ids), flush=True)
    _run(ids, list(TABLEWARE), DETS)


def detectar_a() -> None:
    import random

    by: dict[str, list[str]] = {}
    for r in csv.DictReader(OUT_CSV.open(encoding="utf-8")):
        if r["seccion"] != "otro":
            by.setdefault(r["seccion"], []).append(r["image_id"])
    rng = random.Random(7)
    ids = [i for sec in sorted(by) for i in rng.sample(sorted(by[sec]), min(SAMPLE_A, len(by[sec])))]
    print("muestra de la etapa A:", {s_: min(SAMPLE_A, len(v)) for s_, v in by.items()}, flush=True)
    _run(ids, None, DETS_A)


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
    labels, present, clean = _context()
    dets = {d["image_id"]: d["dets"] for d in map(json.loads, DETS.open(encoding="utf-8"))} if DETS.exists() else {}
    rows = []
    for i, r in clean.items():
        rows.append({"image_id": i, "seccion": section(labels.get(i, set()), r["venue"], present.get(i, set()), dets.get(i, [])), "venue": r["venue"],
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
    {"detectar": detectar, "asignar": asignar, "detectar_a": detectar_a}[sys.argv[1]]()
