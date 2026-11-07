"""Fase 1 del diagnóstico (MrM 07/11/2026; docs/INVESTIGACION_DATASET_SALONES.md): candidatos de Open Images V7.

    python -m scripts.dataset_oi listar      # etiquetas humanas (Confidence 1) + licencia/autor por imagen → candidatos CSV
    python -m scripts.dataset_oi descargar   # imágenes del bucket público oficial (open-images-dataset, S3)

Fuente única de verdad: cada imagen entra al disco con su fila (URL de origen, autor, licencia, etiquetas, rotación).
Los CSV oficiales (2.7 GB cada uno) se leen por streaming, sin guardarlos. Solo se conservan licencias CC BY.
Todo queda en datos/dataset-salones/_trabajo/ (fuera de git).
"""
import csv
import hashlib
import io
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "datos" / "dataset-salones"
WORK = ROOT / "_trabajo"
CANDIDATES = WORK / "oi_candidatos.csv"
SOURCES = [CANDIDATES, WORK / "commons_candidatos.csv"]  # Open Images + complemento de Commons (dataset_commons)
RAW = WORK / "raw"
GCS = "https://storage.googleapis.com/openimages"
LABELS = [f"{GCS}/v7/oidv7-{s}-annotations-human-imagelabels.csv" for s in ("train", "val", "test")]
IMAGES = [f"{GCS}/v6/oidv6-train-images-with-labels-with-rotation.csv",
          f"{GCS}/2018_04/validation/validation-images-with-rotation.csv",
          f"{GCS}/2018_04/test/test-images-with-rotation.csv"]
S3 = "https://open-images-dataset.s3.amazonaws.com/{subset}/{image_id}.jpg"
TARGET = {  # MID confirmados en oidv7-class-descriptions.csv (07/11/2026)
    "/m/03ft6m": "Banquet", "/m/04bvzm": "Ballroom", "/m/08svdv": "Function hall", "/m/09qd1": "Wedding reception",
    "/m/081hv": "Wedding", "/m/05677z": "Tablecloth", "/m/047rwq3": "Centrepiece", "/m/04_5hy": "Stage",
    "/m/08gjgc": "Photo booth", "/m/022p83": "Wedding cake", "/m/0270h": "Dessert", "/m/03vc65": "Buffet",
    "/m/0dpvm": "Arch", "/m/0bl0l": "Garden",
}
PAIR = {"/m/04bcr3": "Table", "/m/01mzpv": "Chair"}  # solo cuando aparecen juntas
PAIR_CAP = 5000
ALLOWED_LICENSE = "creativecommons.org/licenses/by/"  # CC BY (2.0 en Open Images); nada SA/NC/ND
USER_AGENT = "SalonStudio-dataset/1.0 (diagnostico interno)"


def _stream(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r:  # URL fija de la lista oficial, no viene de un usuario
        yield from csv.DictReader(io.TextIOWrapper(r, encoding="utf-8", newline=""))


def _pair_pick(image_id: str) -> str:
    return hashlib.sha256(image_id.encode()).hexdigest()  # orden estable y sin sesgo para el tope de Table+Chair


def listar() -> None:
    labels: dict[str, set[str]] = {}
    pair: dict[str, set[str]] = {}
    for url in LABELS:
        for row in _stream(url):
            mid = row["LabelName"]
            if float(row["Confidence"]) != 1.0:  # V7 trae "1" y "1.0" (crowdsource vs verification)
                continue
            if mid in TARGET:
                labels.setdefault(row["ImageID"], set()).add(TARGET[mid])
            elif mid in PAIR:
                pair.setdefault(row["ImageID"], set()).add(PAIR[mid])
        print(url.rsplit("/", 1)[-1], "→", len(labels), "con etiquetas de evento", flush=True)
    both = sorted((i for i, s in pair.items() if len(s) == 2), key=_pair_pick)
    extra = [i for i in both if i not in labels][:PAIR_CAP]
    for i in extra:
        labels[i] = {"Table", "Chair"}
    for i in both:
        if i in labels:
            labels[i] |= pair[i]
    print("Table+Chair juntas:", len(both), "→ agregadas", len(extra), flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    kept = rejected = 0
    with CANDIDATES.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "subset", "labels", "source_url", "landing_url", "author", "author_url", "license", "title", "rotation"])
        for url in IMAGES:
            for row in _stream(url):
                if row["ImageID"] not in labels:
                    continue
                if ALLOWED_LICENSE not in row["License"]:
                    rejected += 1
                    continue
                kept += 1
                w.writerow([row["ImageID"], row["Subset"], "|".join(sorted(labels[row["ImageID"]])), row["OriginalURL"],
                            row["OriginalLandingURL"], row["Author"], row["AuthorProfileURL"], row["License"], row["Title"],
                            row["Rotation"] or "0"])
            print(url.rsplit("/", 1)[-1], "→", kept, "con licencia CC BY", flush=True)
    print(f"candidatos: {kept} · fuera por licencia: {rejected}")


def _get(row: dict) -> str:
    dst = RAW / f"{row['image_id']}.jpg"
    if dst.exists():
        return "ya"
    data, origin = None, "s3"
    # el bucket oficial solo trae el subconjunto con cajas; las demás se bajan de su OriginalURL (la fuente original, CC BY)
    urls = [("commons", row["source_url"])] if row["subset"] == "commons" else [
        ("s3", S3.format(subset=row["subset"], image_id=row["image_id"])), ("flickr", row["source_url"])]
    for origin, url in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
                data = r.read()
            break
        except Exception:  # se intenta la otra fuente; si ninguna responde, queda en el reporte
            continue
    if data is None:
        return "error"
    tmp = dst.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.rename(dst)
    return f"ok-{origin}"


def descargar(lote: int = 0) -> None:
    """Con `lote`, solo las siguientes N que no se han limpiado (para no llenar el disco: se limpian y se borran por lotes)."""
    RAW.mkdir(parents=True, exist_ok=True)
    log = WORK / "limpieza.csv"
    done = {r["image_id"] for r in csv.DictReader(log.open(encoding="utf-8"))} if log.exists() else set()
    failed = WORK / "descarga_fallida.txt"  # borradas por su autor en Flickr: no se reintentan en cada lote
    done |= set(failed.read_text().split()) if failed.exists() else set()
    rows = [r for src in SOURCES if src.exists() for r in csv.DictReader(src.open(encoding="utf-8")) if r["image_id"] not in done]
    rows = rows[:lote] if lote else rows
    for r in [r for r in rows if r["subset"] == "commons"]:  # Commons: de una en una, con pausa (respondió 429 en paralelo)
        if _get(r) == "error":
            with failed.open("a") as f:
                f.write(r["image_id"] + chr(10))
        time.sleep(1.0)
    rows = [r for r in rows if r["subset"] != "commons"]
    counts: dict[str, int] = {}
    with ThreadPoolExecutor(16) as pool:
        for k, (row, res) in enumerate(zip(rows, pool.map(_get, rows)), 1):
            key = res.split()[0]
            if key == "error":
                with failed.open("a") as f:
                    f.write(row["image_id"] + chr(10))
            counts[key] = counts.get(key, 0) + 1
            if k % 2000 == 0:
                print(k, "/", len(rows), counts, flush=True)
    print("descarga:", counts)


if __name__ == "__main__":
    if sys.argv[1] == "descargar":
        descargar(int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    else:
        listar()
