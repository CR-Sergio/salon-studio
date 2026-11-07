"""Fase 2-A del diagnóstico: verdad de referencia HUMANA de Open Images para medir la detección (MrM 07/11/2026).

    python -m scripts.dataset_gt     # → _trabajo/oi_gt.jsonl

Por imagen candidata: clases del pipeline que un humano marcó PRESENTES (Confidence 1) o AUSENTES (Confidence 0), y las
cajas humanas (normalizadas 0-1, con IsGroupOf = "varias en una caja" e IsOccluded). Independiente del pipeline: el
recall sale de las cajas, los "falsos obvios" de las clases marcadas ausentes y las sillas fusionadas de cajas del
detector que cubren 2+ sillas humanas. Los CSV oficiales se leen por streaming.
"""
import csv
import io
import json
import urllib.request
from pathlib import Path

WORK = Path(__file__).resolve().parents[3] / "datos" / "dataset-salones" / "_trabajo"
OUT = WORK / "oi_gt.jsonl"
GCS = "https://storage.googleapis.com/openimages"
BOXES = [f"{GCS}/v6/oidv6-train-annotations-bbox.csv", f"{GCS}/v5/validation-annotations-bbox.csv", f"{GCS}/v5/test-annotations-bbox.csv"]
LABELS = [f"{GCS}/v7/oidv7-{s}-annotations-human-imagelabels.csv" for s in ("train", "val", "test")]
CLASS_OF = {  # MID con caja (oidv7-class-descriptions-boxable.csv) → clase del vocabulario del pipeline
    "/m/01mzpv": "silla", "/m/04bcr3": "mesa", "/m/0h8n5zk": "mesa", "/m/050gv4": "vajilla", "/m/09tvcd": "copa",
    "/m/0dt3t": "cubierteria", "/m/04ctx": "cubierteria", "/m/0cmx8": "cubierteria", "/m/02s195": "centro",
    "/m/01j61q": "carpa", "/m/02dgv": "entrada",
}
USER_AGENT = "SalonStudio-dataset/1.0 (diagnostico interno)"


def _stream(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as r:  # URL oficial fija
        yield from csv.DictReader(io.TextIOWrapper(r, encoding="utf-8", newline=""))


def main() -> None:
    ids = {r["image_id"] for r in csv.DictReader((WORK / "oi_candidatos.csv").open(encoding="utf-8"))}
    gt: dict[str, dict] = {}
    for url in LABELS:
        for row in _stream(url):
            if row["ImageID"] in ids and row["LabelName"] in CLASS_OF:
                g = gt.setdefault(row["ImageID"], {"presentes": set(), "ausentes": set(), "cajas": []})
                (g["presentes"] if float(row["Confidence"]) == 1.0 else g["ausentes"]).add(CLASS_OF[row["LabelName"]])
        print(url.rsplit("/", 1)[-1], len(gt), flush=True)
    for url in BOXES:
        for row in _stream(url):
            if row["ImageID"] in ids and row["LabelName"] in CLASS_OF:
                g = gt.setdefault(row["ImageID"], {"presentes": set(), "ausentes": set(), "cajas": []})
                g["presentes"].add(CLASS_OF[row["LabelName"]])
                g["cajas"].append({"clase": CLASS_OF[row["LabelName"]], "box": [float(row[k]) for k in ("XMin", "YMin", "XMax", "YMax")],
                                   "grupo": row["IsGroupOf"] == "1", "ocluida": row["IsOccluded"] == "1"})
        print(url.rsplit("/", 1)[-1], sum(len(g["cajas"]) for g in gt.values()), "cajas", flush=True)
    with OUT.open("w", encoding="utf-8") as f:
        for i, g in gt.items():
            g["ausentes"] -= g["presentes"]  # una caja humana manda sobre una etiqueta "ausente" de otra fuente
            f.write(json.dumps({"image_id": i, "presentes": sorted(g["presentes"]), "ausentes": sorted(g["ausentes"]), "cajas": g["cajas"]}) + "\n")
    print("imágenes con verdad de referencia:", len(gt))


if __name__ == "__main__":
    main()
