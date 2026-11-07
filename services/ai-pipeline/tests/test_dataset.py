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

    mesa, silla, plato = ({"label": n, "score": 0.6, "box": [0, 0, 1, 1]} for n in ("mesa", "silla", "vajilla"))
    assert section({"Photo booth"}, "", []) == "photobooth_arco"
    assert section({"Arch"}, "", []) == "otro"  # un arco de edificio no es un arco floral
    assert section({"Wedding cake"}, "banquet_hall", [mesa]) == "mesa_postres"
    assert section({"Banquet"}, "banquet_hall", [mesa, silla, plato]) == "mesas_montadas"
    assert section({"Banquet"}, "banquet_hall", [mesa, silla]) == "mesas_base"
    assert section({"Ballroom"}, "ballroom", []) == "salon_vacio"
    assert section({"Wedding"}, "lobby", []) == "entrada"
    assert section({"Garden"}, "lawn", [mesa, silla]) == "jardin"
    assert section({"Stage"}, "stage/indoor", []) == "otro"  # concierto o teatro
    assert section({"Stage", "Wedding"}, "stage/indoor", []) == "pista_escenario"
