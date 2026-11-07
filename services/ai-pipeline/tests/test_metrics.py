"""Cambio 5 del reporte de fidelidad: métricas por objeto (con modelos falsos)."""
import numpy as np
from PIL import Image

from app.pipeline import metrics


def test_respaldo_cortado_se_detecta():
    exp = np.zeros((200, 100), bool)
    exp[20:190, 20:80] = True
    entero = exp.copy()
    cortado = exp.copy()
    cortado[:60] = False  # le falta el respaldo de arriba
    assert metrics.silhouette(exp, entero)["ok"]
    r = metrics.silhouette(exp, cortado)
    assert not r["ok"] and r["top_shift"] > 0.2


def test_regla_del_render_las_mas_visibles_deben_pasar():
    grande, chica = np.ones((10, 10), bool), np.zeros((10, 10), bool)
    chica[:2, :2] = True
    mediana = np.zeros((10, 10), bool)
    mediana[:5, :5] = True
    placed = [{"new": grande}, {"new": chica}, {"new": mediana}]  # falla solo la menos visible
    ok = [{"object": 0, "ok": True}, {"object": 1, "ok": False}, {"object": 2, "ok": True}]
    assert metrics.objects_ok(ok, placed)
    assert not metrics.objects_ok([{**ok[0], "ok": False}] + ok[1:], placed)  # la silla más visible falla


def test_fondo_intacto_y_fondo_cambiado():
    rng = np.random.default_rng(3)
    ref = rng.integers(0, 255, (128, 128, 3), dtype=np.uint8)
    touched = np.zeros((128, 128), bool)
    touched[40:80, 40:80] = True
    same = ref.copy()
    same[40:80, 40:80] = 0  # lo que se tocó no cuenta
    assert metrics.background(Image.fromarray(same), ref, touched)["ok"]
    otro = ref.copy()
    otro[:30] = 255 - otro[:30]  # el follaje se regeneró
    r = metrics.background(Image.fromarray(otro), ref, touched)
    assert not r["ok"] and r["ssim"] < 0.9


def test_textura_lisa_contra_ruido():
    rng = np.random.default_rng(5)
    muestra = Image.fromarray(np.clip(128 + rng.normal(0, 12, (256, 256, 3)), 0, 255).astype(np.uint8))
    region = np.ones((256, 256), bool)
    parecida = metrics.texture(muestra, region, muestra)["texture_ratio"]
    ruido = Image.fromarray(rng.integers(0, 255, (256, 256, 3), dtype=np.uint8))
    assert abs(parecida - 1) < 0.2 and metrics.texture(ruido, region, muestra)["texture_ratio"] > 2.5
