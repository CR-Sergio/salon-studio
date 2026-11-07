"""Pre-proceso (SRS §2.3 pasos 1 y 2) con modelos falsos; la prueba real en la GPU va marcada `gpu` (Plan Fase 2, Sprint 5)."""
import io
import os

import numpy as np
import pytest
from PIL import Image

import app.pipeline as pipeline
from app.pipeline import stages


@pytest.fixture
def storage(monkeypatch):
    """Almacenamiento simulado: la foto de origen y lo que el pipeline sube por URL firmada."""
    uploaded = {}
    monkeypatch.setattr(pipeline, "fetch_image", lambda url: Image.new("RGB", (400, 300), (120, 100, 80)))
    monkeypatch.setattr(pipeline, "put", lambda url, data, ct: uploaded.__setitem__(url, (data, ct)))
    return uploaded


def test_preprocess_sube_profundidad_y_mascaras(storage):
    up = {k: f"https://s3/{k}" for k in ("depth", "depth_preview", "segmentation", "overlay")}
    out = pipeline.preprocess({"source_url": "https://s3/raw", "uploads": up, "area_type": "MESAS", "disabled_classes": ["fondo"]})
    depth = Image.open(io.BytesIO(storage[up["depth"]][0]))
    assert depth.size == (400, 300) and depth.mode.startswith("I;16")  # Z-buffer PNG de 16 bits
    assert np.asarray(depth).max() == 65535
    labels = np.asarray(Image.open(io.BytesIO(storage[up["segmentation"]][0])))
    assert labels.shape == (300, 400) and set(np.unique(labels)) <= {0, *stages.CLASS_ID.values()}
    assert (labels == stages.CLASS_ID["mesa"]).any()  # la mesa queda encima del piso
    assert storage[up["overlay"]][1] == "image/jpeg"
    assert out["searched"] == ["mesa", "mantel", "silla", "vajilla", "copa", "cubierteria", "servilleta", "camino", "centro", "piso"]  # vocabulario de MESAS sin "fondo" (desactivado)
    assert {d["label"] for d in out["detections"]} == {"piso", "mesa"} and all("area_pct" in d and "score" in d for d in out["detections"])
    assert out["classes"]["mesa"]["max_score"] == 0.8 and out["classes"]["piso"]["color"] == stages.CLASSES["piso"]["color"]
    assert out["protected"] == ["fondo"] and len(out["vocabulary_version"]) == 12


def test_vocabulario_por_zona():
    assert stages.zone_classes("MESAS") == ["mesa", "mantel", "silla", "vajilla", "copa", "cubierteria", "servilleta", "camino", "centro", "piso", "fondo"]
    assert "pista" not in stages.zone_classes("MESAS") and "arco" not in stages.zone_classes("MESAS")  # caso de la foto real
    assert stages.zone_classes("PISTA") == ["pista", "escenario", "piso", "fondo"]
    assert stages.zone_classes("ENTRADA") == ["arco", "entrada", "piso", "fondo"]
    assert stages.zone_classes("JARDIN") == ["piso", "mesa", "silla", "carpa", "fondo"]
    assert stages.zone_classes("JARDIN", ["carpa"]) == ["piso", "mesa", "silla", "fondo"]


def test_nms_y_mosaicos():
    dets = [{"label": "silla", "score": 0.5, "box": [0, 0, 10, 10]}, {"label": "silla", "score": 0.8, "box": [1, 1, 10, 10]},
            {"label": "mesa", "score": 0.4, "box": [0, 0, 10, 10]}]
    assert [(d["label"], d["score"]) for d in stages.nms(dets)] == [("silla", 0.8), ("mesa", 0.4)]
    assert stages.tiles(1000, 800) == []  # foto chica: no hace falta
    t = stages.tiles(2000, 1600)
    assert len(t) == 4 and t[0][:2] == (0, 0) and t[-1][2:] == (2000, 1600)
    assert stages._cut_by_tile([1240, 100, 1300, 200], (0, 0, 1250, 1000), 2000, 1600)  # tocada por el borde interior
    assert not stages._cut_by_tile([0, 100, 300, 200], (0, 0, 1250, 1000), 2000, 1600)  # el borde de la foto no cuenta


def test_limpieza_de_mascara():
    m = np.zeros((200, 200), bool)
    m[20:180, 20:180] = True
    m[40, 40] = False  # agujero chico: se rellena
    m[80:120, 80:120] = False  # agujero grande (4% de la foto): se queda
    m[0, 199] = True  # mota suelta: se quita
    out = stages.cleanup(m, close_px=0, fill_holes_pct=1.0, min_component_pct=0.01)
    assert out[40, 40] and not out[100, 100] and not out[0, 199]


def test_prioridad_de_traslapes():
    shape = (100, 100)
    def box(x0, y0, x1, y1):
        m = np.zeros(shape, bool)
        m[y0:y1, x0:x1] = True
        return m
    dets = [{"label": n, "score": 0.9} for n in ("fondo", "piso", "mesa", "mantel", "vajilla")]
    masks = [box(0, 0, 100, 100), box(0, 50, 100, 100), box(20, 40, 80, 80), box(25, 40, 75, 60), box(40, 45, 50, 55)]
    labels, summary = stages.compose(shape, dets, masks)
    ids = stages.CLASS_ID
    assert labels[50, 45] == ids["vajilla"] and labels[42, 30] == ids["mantel"] and labels[70, 30] == ids["mesa"]
    assert labels[90, 10] == ids["piso"] and labels[10, 10] == ids["fondo"]
    assert summary["fondo"]["protected"] and not summary["mesa"]["protected"]


def test_benchmark_mide_el_render():
    out = pipeline.benchmark({"n": 3, "target_ms": 4000})
    assert out["stage"] == "RENDER_PREVIEW" and out["render_available"] is True and isinstance(out["meets_target"], bool)
    assert len(out["times_ms"]) == 3 and out["p95_ms"] >= out["p50_ms"]
    assert out["meets_target"] == (out["p95_ms"] < 4000)

def test_percentil_igual_que_core_api():
    assert pipeline.percentile([100, 200, 300, 400], 50) == 200
    assert pipeline.percentile(list(range(1, 101)), 95) == 95


def test_versiones_de_modelos_fijadas():
    for key in ("depth", "detector", "segmenter"):
        assert len(stages.LOCK[key]["revision"]) == 40 and stages.LOCK[key]["license"] == "apache-2.0"  # P-31
    assert "Small" in stages.LOCK["depth"]["repo"]  # Base y Large son no comerciales


@pytest.mark.gpu
@pytest.mark.skipif(os.environ.get("AI_FAKE_MODELS") == "1", reason="prueba real: AI_FAKE_MODELS=0 en el contenedor con GPU")
def test_profundidad_real_en_gpu():
    d = stages.depth(Image.new("RGB", (640, 480), (90, 80, 70)))
    assert d.shape == (480, 640)


def test_se_elige_la_mascara_mas_completa_y_confiable():
    masks = np.zeros((3, 100, 100), bool)
    masks[0, 40:60, 40:60] = True  # parte (marco sin cojín)
    masks[1, 30:80, 30:70] = True  # objeto completo, llena su caja
    masks[2, :, :] = True  # se sale de la caja: es el fondo
    box = [30, 30, 70, 80]
    out = stages.pick_mask(masks, np.array([0.95, 0.90, 0.97]), box, most_complete=True)
    assert out[75, 35] and not out[5, 5]  # la completa; el fondo se descarta aunque tenga mejor puntaje
    assert not stages.pick_mask(masks, np.array([0.95, 0.60, 0.97]), box, most_complete=True)[75, 35]  # la completa no es confiable
    assert not stages.pick_mask(masks, np.array([0.95, 0.90, 0.97]), box)[75, 35]  # sin most_complete: la de mejor puntaje dentro


def test_p34_traslapes_por_profundidad():
    """P-34: la silla de enfrente gana a la mesa donde se traslapan; la vajilla sobre el mantel la decide la prioridad."""
    shape = (100, 100)
    def box(x0, y0, x1, y1):
        m = np.zeros(shape, bool)
        m[y0:y1, x0:x1] = True
        return m
    depth = np.full(shape, 0.5, np.float32)
    depth[60:100, 0:40] = 0.9  # silla de enfrente: más cerca
    depth[0:30, 60:100] = 0.2  # silla del fondo: más lejos que la mesa
    depth[0, 0], depth[-1, -1] = 0.0, 1.0
    dets = [{"label": n, "score": 0.9} for n in ("mesa", "silla", "silla", "mantel", "vajilla")]
    masks = [box(10, 20, 90, 80),  # mesa (se fuga al cojín de la silla de enfrente)
             box(0, 60, 40, 100), box(60, 0, 100, 30), box(15, 20, 85, 45), box(40, 25, 50, 35)]
    labels, _ = stages.compose(shape, dets, masks, depth)
    ids = stages.CLASS_ID
    assert labels[70, 20] == ids["silla"]  # cojín de enfrente: gana la silla aunque la mesa tenga más prioridad
    assert labels[25, 70] == ids["mantel"]  # silla del fondo tapada por la mesa con su mantel
    assert labels[30, 45] == ids["vajilla"] and labels[40, 20] == ids["mantel"]  # misma profundidad: prioridad
    labels_sin, _ = stages.compose(shape, dets, masks)  # sin profundidad: solo la prioridad (mesa > silla)
    assert labels_sin[70, 20] == ids["mesa"]


def test_filtros_de_sentido_comun():
    """07/11/2026: el mantel no es "camino de mesa" y las varillas de una silla no son cubiertos ni copas."""
    dets = [{"label": "mantel", "score": 0.7, "box": [100, 100, 400, 300]},
            {"label": "camino", "score": 0.71, "box": [102, 98, 398, 305]},  # misma caja que el mantel
            {"label": "silla", "score": 0.8, "box": [120, 200, 200, 400]},
            {"label": "cubierteria", "score": 0.4, "box": [130, 210, 190, 300]},  # dentro del respaldo
            {"label": "copa", "score": 0.5, "box": [300, 150, 320, 200]}]  # sobre la mesa: se queda
    assert [d["label"] for d in stages.plausible(dets)] == ["mantel", "silla", "copa"]
