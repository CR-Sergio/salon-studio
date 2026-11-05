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
    out = pipeline.preprocess({"source_url": "https://s3/raw", "uploads": up})
    depth = Image.open(io.BytesIO(storage[up["depth"]][0]))
    assert depth.size == (400, 300) and depth.mode.startswith("I;16")  # Z-buffer PNG de 16 bits
    assert np.asarray(depth).max() == 65535
    labels = np.asarray(Image.open(io.BytesIO(storage[up["segmentation"]][0])))
    assert labels.shape == (300, 400) and set(np.unique(labels)) <= {0, *stages.CLASS_ID.values()}
    assert (labels == stages.CLASS_ID["mesa"]).any()  # la mesa queda encima del piso
    assert storage[up["overlay"]][1] == "image/jpeg"
    assert {d["label"] for d in out["detections"]} == {"piso", "mesa"} and all("area_pct" in d for d in out["detections"])
    assert out["width"] == 400 and "depth_ms" in out and "segmentation_ms" in out


def test_benchmark_no_finge_la_meta_del_render():
    out = pipeline.benchmark({"n": 3, "target_ms": 4000})
    assert out["stage"] == "PREPROCESS" and out["render_available"] is False and out["meets_target"] is None
    assert len(out["times_ms"]) == 3 and out["p95_ms"] >= out["p50_ms"]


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
