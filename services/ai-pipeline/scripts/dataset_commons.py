"""Fase 1 del diagnóstico: complemento de Wikimedia Commons para las secciones cortas (MrM 07/11/2026).

    python -m scripts.dataset_commons     # → _trabajo/commons_candidatos.csv (mismas columnas que oi_candidatos.csv)

API MediaWiki con extmetadata (licencia y autor de cada archivo). Solo CC0, dominio público y CC BY (sin SA, NC ni ND).
User-Agent genérico (sin datos personales) y una pausa entre peticiones (buenas prácticas de rate limit de Wikimedia).
Se baja la miniatura de 1600 px que sirve Commons (la limpieza la deja igual a ese tamaño).
"""
import csv
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

WORK = Path(__file__).resolve().parents[3] / "datos" / "dataset-salones" / "_trabajo"
OUT = WORK / "commons_candidatos.csv"
API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "SalonStudioDataset/1.0 (evaluacion interna de un pipeline de imagenes)"
PAUSE_S = 3.0  # con 1 s Commons respondió 429
CATEGORIES = {  # categoría de Commons → etiquetas equivalentes a las de Open Images (para asignar la sección)
    "Dance floors": "Dance floor", "Ballrooms": "Ballroom", "Banquet halls": "Function hall", "Function halls": "Function hall",
    "Wedding venues": "Wedding reception", "Event venues": "Function hall", "Event venues in Mexico": "Function hall|Mexico",
    "Photo booths": "Photo booth", "Banquets": "Banquet", "Wedding receptions": "Wedding reception", "Chiavari chairs": "Chiavari|Chair",
}


def allowed(short_name: str) -> bool:
    n = short_name.strip()
    return n.startswith("CC0") or n.lower().startswith("public domain") or bool(re.fullmatch(r"CC BY \d(\.\d)?", n))


def _clean(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def _get(params: dict) -> dict:
    """Con 429 (demasiadas peticiones) espera lo que pide Retry-After (o 30 s, 60 s, ...) y reintenta, hasta 5 veces."""
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "maxlag": 5})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:  # API fija
                data = json.load(r)
            time.sleep(PAUSE_S)
            return data
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise
            time.sleep(int(exc.headers.get("Retry-After") or 30 * (attempt + 1)))
    raise RuntimeError("sin respuesta de Commons")


def main() -> None:
    rows, seen = [], set()
    for cat, labels in CATEGORIES.items():
        cont: dict = {}
        while True:
            data = _get({"action": "query", "generator": "categorymembers", "gcmtitle": f"Category:{cat}", "gcmtype": "file",
                         "gcmlimit": 20, "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1600,
                         "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl|AttributionRequired|ObjectName", **cont})
            for page in (data.get("query") or {}).get("pages", {}).values():
                info = (page.get("imageinfo") or [{}])[0]
                meta = info.get("extmetadata") or {}
                lic = (meta.get("LicenseShortName") or {}).get("value", "")
                if page["pageid"] in seen or not allowed(lic) or not page["title"].lower().endswith((".jpg", ".jpeg", ".png")):
                    continue
                seen.add(page["pageid"])
                rows.append({"image_id": f"wm{page['pageid']}", "subset": "commons", "labels": labels,
                             "source_url": info.get("thumburl") or info.get("url"), "landing_url": info.get("descriptionurl"),
                             "author": _clean((meta.get("Artist") or {}).get("value", "")), "author_url": "",
                             "license": f"{lic} {(meta.get('LicenseUrl') or {}).get('value', '')}".strip(),
                             "title": _clean((meta.get("ObjectName") or {}).get("value", page["title"])), "rotation": "0"})
            if "continue" not in data:
                break
            cont = data["continue"]
        print(cat, "→", len(rows), flush=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["image_id", "subset", "labels", "source_url", "landing_url", "author", "author_url", "license", "title", "rotation"])
        w.writeheader()
        w.writerows(rows)
    print("candidatos de Commons:", len(rows))


if __name__ == "__main__":
    main()
