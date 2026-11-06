"""Perfil rápido de tiempos del pre-proceso sobre una foto (uso interno de medición; ver fotos_reales.py)."""
import sys
import time

from app.pipeline import stages
from scripts.fotos_reales import load

image = load(sys.argv[1])
names = stages.zone_classes(sys.argv[2] if len(sys.argv) > 2 else "MESAS")
for i in range(2):
    t0 = time.perf_counter(); dep = stages.depth(image); t1 = time.perf_counter()
    dets = stages.detect(image, names); t2 = time.perf_counter()
    masks = stages.segment(image, dets); t3 = time.perf_counter()
    stages.compose((image.height, image.width), dets, masks, dep); t4 = time.perf_counter()
    print(f"vuelta {i + 1}: profundidad {t1 - t0:.1f}s · detección {t2 - t1:.1f}s ({len(dets)} cajas) · SAM {t3 - t2:.1f}s · unión+limpieza {t4 - t3:.1f}s")
    print("   ", sorted({(d['label']) for d in dets}))
