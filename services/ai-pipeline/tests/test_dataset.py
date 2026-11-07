"""Diagnóstico del pipeline, Fase 1 (MrM 07/11/2026): limpieza del dataset de salones."""
import numpy as np
from PIL import Image

from scripts import dataset_limpiar as dl


def _foto(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (120, 160, 3), dtype=np.uint8)).resize((640, 480))


def test_dhash_iguala_la_misma_foto_recomprimida_y_separa_otra():
    a = _foto(1)
    b = a.resize((320, 240))  # la misma toma a otro tamaño: dHash exacto igual
    assert dl.dhash(a) == dl.dhash(b)
    assert dl.dhash(a) != dl.dhash(_foto(2))


def test_difuminado_solo_dentro_de_la_cara_y_su_margen():
    img = _foto(3)
    out = dl.blur(img, [(200, 150, 80, 80)])
    a, b = np.asarray(img, np.int16), np.asarray(out, np.int16)
    cambio = np.abs(a - b).max(-1) > 0
    m = int(0.25 * 80)
    assert cambio[150:230, 200:280].mean() > 0.9  # la cara queda irreconocible
    fuera = np.ones(cambio.shape, bool)
    fuera[150 - m:230 + m, 200 - m:280 + m] = False
    assert not cambio[fuera].any()  # nada fuera de la caja ampliada


def test_seccion_por_etiquetas_humanas_escena_y_pistas():
    from scripts.dataset_secciones import section

    plato = {"label": "vajilla", "score": 0.6, "box": [0, 0, 1, 1]}
    assert section({"Photo booth"}, "", set(), []) == "photobooth_arco"
    assert section({"Arch"}, "", set(), []) == "otro"  # un arco de edificio no es un arco floral
    assert section({"Wedding cake", "Table"}, "banquet_hall", set(), []) == "mesa_postres"
    assert section({"Banquet"}, "banquet_hall", {"silla", "copa"}, []) == "mesas_montadas"  # vajilla por etiqueta humana
    assert section({"Table", "Chair"}, "banquet_hall", set(), [plato]) == "mesas_montadas"  # o por el detector
    assert section({"Table", "Chair"}, "banquet_hall", set(), []) == "mesas_base"
    assert section({"Ballroom"}, "ballroom", set(), []) == "salon_vacio"
    assert section({"Wedding"}, "lobby", set(), []) == "entrada"
    assert section({"Garden", "Table", "Chair"}, "lawn", set(), []) == "jardin"
    assert section({"Stage"}, "stage/indoor", set(), []) == "otro"  # concierto o teatro
    assert section({"Stage", "Wedding"}, "stage/indoor", set(), []) == "pista_escenario"


def test_licencias_permitidas_de_commons():
    from scripts.dataset_commons import allowed

    assert all(allowed(n) for n in ("CC0", "Public domain", "CC BY 2.0", "CC BY 4.0"))
    assert not any(allowed(n) for n in ("CC BY-SA 4.0", "CC BY-NC 2.0", "CC BY-ND 3.0", "GFDL", ""))


def test_medidas_de_deteccion_contra_la_verdad_humana():
    from scripts.diag_deteccion import chair_fusion, evaluate

    s1, s2 = [0.1, 0.5, 0.2, 0.9], [0.22, 0.5, 0.32, 0.9]
    junta = [0.1, 0.5, 0.32, 0.9]  # una caja para dos sillas encimadas
    assert chair_fusion([junta], [s1, s2]) == (1, 1)
    assert chair_fusion([s1, s2], [s1, s2]) == (0, 2)
    dets = {"a": [{"label": "silla", "score": 0.5, "box": s1}], "b": [{"label": "copa", "score": 0.3, "box": s1}]}
    gt = {"a": {"presentes": ["silla"], "ausentes": [], "cajas": [{"clase": "silla", "box": s1, "grupo": False}, {"clase": "silla", "box": s2, "grupo": False}]},
          "b": {"presentes": [], "ausentes": ["copa"], "cajas": []}}
    r = evaluate(dets, gt, {"a": "mesas_base", "b": "mesas_base"})["total"]["clases"]
    assert r["silla"]["recall_iou50"] == 0.5 and r["copa"]["falsos_obvios"] == 1.0


def test_coherencia_de_profundidad_plano_y_tamano():
    from scripts.diag_profundidad import measure

    h, w = 400, 600
    depth = np.repeat((np.arange(h, dtype=np.float32) / h)[:, None], w, 1)  # piso: más cerca (mayor) hacia abajo
    boxes = [("silla", [x, y - 0.4 * y, x + 40, y]) for x, y in ((50, 150), (200, 220), (350, 300), (500, 390))]
    r = measure(depth, boxes)
    assert r["incoherencia_plano"] < 0.05 and r["plano_cerca_abajo"] and r["rho_tamano"] > 0.9
    al_reves = [("silla", [x, y - 100, x + 40, y]) for x, y in ((50, 390), (200, 150), (350, 300), (500, 220))]
    assert measure(depth, al_reves)["rho_tamano"] < 0.3  # misma altura en cualquier profundidad: incoherente
