"""Cambios 2-4 del reporte de fidelidad (DEC 06/11/2026): borrar, poner el artículo del catálogo y armonizar."""
import numpy as np
from PIL import Image, ImageDraw

from app.pipeline import erase, place
from app.pipeline import texture as tex


def silla_catalogo(alto=300, ancho=150):
    """Recorte de catálogo: una silla café sobre gris neutro, con un hueco entre varillas."""
    img = Image.new("RGB", (512, 512), (tex.NEUTRAL,) * 3)
    d = ImageDraw.Draw(img)
    x0, y0 = 256 - ancho // 2, 256 - alto // 2
    d.rectangle([x0, y0, x0 + ancho, y0 + alto], fill=(120, 80, 40))
    d.rectangle([x0 + 30, y0 + 20, x0 + ancho - 30, y0 + 100], fill=(tex.NEUTRAL,) * 3)  # hueco del respaldo
    return img


def test_recorte_con_huecos_transparentes():
    rgb, alpha = place.cutout_rgba(silla_catalogo())
    assert alpha.shape == (301, 151) and alpha[150, 75] > 0.9
    assert alpha[60, 75] < 0.1  # entre varillas se ve lo de atrás


def test_silla_completa_se_apoya_en_el_piso_y_cabe_el_respaldo():
    rgb, alpha = place.cutout_rgba(silla_catalogo())
    old = np.zeros((400, 400), bool)
    old[200:350, 150:230] = True  # silla vieja más baja (150 px)
    p = place.place(rgb, alpha, old, np.zeros_like(old), (400, 400))
    ys, xs = np.nonzero(p["new"])
    assert ys.max() in (348, 349) and abs(ys.min() - 200) <= 3  # mismo alto, apoyada en el piso
    assert (p["insert"] >= (old | p["new"])).all() and p["insert"].sum() > (old | p["new"]).sum()  # unión dilatada
    assert not p["hidden_legs"]


def test_silla_detras_de_la_mesa_se_apoya_arriba_y_la_mesa_queda_delante():
    rgb, alpha = place.cutout_rgba(silla_catalogo())
    old = np.zeros((400, 400), bool)
    old[100:180, 150:230] = True  # solo se ve el respaldo
    front = np.zeros_like(old)
    front[180:260, :] = True  # la mesa, más cerca, tapa el resto
    p = place.place(rgb, alpha, old, front, (400, 400))
    ys, _ = np.nonzero(p["new"])
    assert p["hidden_legs"] and abs(ys.min() - 100) <= 3
    assert not (p["new"] & front).any()  # la mesa sigue delante


def test_borrado_solo_dentro_de_la_mascara():
    img = Image.new("RGB", (64, 64), (10, 200, 10))
    ImageDraw.Draw(img).rectangle([20, 20, 40, 40], fill=(200, 10, 10))
    m = np.zeros((64, 64), bool)
    m[18:43, 18:43] = True
    out = np.asarray(erase.lama(img, m))
    assert (out[~m] == np.asarray(img)[~m]).all() and np.abs(out[30, 30].astype(int) - [10, 200, 10]).max() < 5


def test_bordes_para_controlnet():
    img = np.zeros((50, 50, 3), np.uint8)
    img[:, 25:] = 255
    e = place.edges(img)
    assert e[25, 24] or e[25, 25]
    assert not e[25, 5] and not e[25, 45]


def test_centro_de_mesa_solo_en_espacio_libre():
    """Cambio 8: en la mesa vacía el arreglo cabe; en la montada (vajilla en la franja central) se pide la foto vacía."""
    from app.pipeline import render

    zone = np.zeros((100, 200), bool)
    zone[45:55, 30:170] = True
    depth = np.full((100, 200), 0.5, np.float32)
    keep = np.zeros_like(zone)
    spot, _ = render.free_spot(zone, [], np.zeros_like(zone), depth, keep)
    assert spot.sum() == zone.sum()
    copas = []
    for x in range(30, 170, 14):  # copas a todo lo largo del centro
        m = np.zeros_like(zone)
        m[40:58, x:x + 8] = True
        copas.append({"mask": m, "kind": "copa"})
    spot, _ = render.free_spot(zone, copas, np.zeros_like(zone), depth, keep)
    assert not spot.any()
