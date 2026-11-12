"""Paso 1 (revisiones automáticas): ΔE2000 contra los pares publicados por Sharma, Wu y Dalal (2005) y emparejado de sillas."""
import numpy as np

from scripts.eval_revisiones import ciede2000, match_centers


def test_ciede2000_pares_de_sharma():
    pares = [((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, -1, 2), (50, 0, 0), 2.3669),
             ((50, 2.5, 0), (73, 25, -18), 27.1492), ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644)]
    for a, b, esperado in pares:
        assert abs(float(ciede2000(np.array(a), np.array(b))) - esperado) < 1e-3


def test_sillas_se_emparejan_por_posicion_no_por_cantidad():
    antes = [(100, 300, 60), (300, 300, 60)]
    assert match_centers(antes, [(105, 302, 60), (296, 298, 60)])["ok"]
    movidas = match_centers(antes, [(100, 300, 60), (450, 300, 60)])  # mismo número, una en otro lugar
    assert not movidas["ok"] and movidas["emparejadas"] == 1
    assert not match_centers(antes, antes + [(200, 300, 60)])["ok"]  # una de más
