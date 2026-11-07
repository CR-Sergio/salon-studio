"""Correcciones de calibración (MrM 07/11/2026): por mesa, alcance a la mesa del frente y vajilla por clase propia."""
import numpy as np
from PIL import Image

from app.pipeline import render, stages, tableware
from scripts import calibracion as cal

IDS = stages.CLASS_ID


def _two_tables():
    m = np.zeros((300, 600), bool)
    m[60:110, 40:200] = True  # mesa del fondo
    m[180:280, 300:560] = True  # mesa del frente
    return m


def test_cubierta_por_mesa_no_rellena_el_piso_entre_mesas():
    m = _two_tables()
    union = render.table_top(m)
    per = cal.per_table(render.table_top)(m)
    assert union[150, 250]  # el error del producto: la envolvente de las dos mesas cubre el piso entre ellas
    assert not per[150, 250] and per[80, 100] and per[230, 400]


def test_alcance_solo_mesa_del_frente_y_sus_sillas():
    labels = np.full((300, 600), IDS["fondo"], np.uint8)
    labels[_two_tables()] = IDS["mantel"]
    near, far = np.zeros((300, 600), bool), np.zeros((300, 600), bool)
    near[170:300, 250:298] = True  # junto a la mesa del frente
    far[40:120, 210:240] = True  # junto a la del fondo
    behind = np.zeros((300, 600), bool)
    behind[140:190, 400:430] = True  # silla de una mesa de atrás que en la imagen toca la cubierta del frente
    labels[near | far | behind] = IDS["silla"]
    out, keep = cal.scope(labels, [near, far, behind], IDS)
    assert len(keep) == 1 and keep[0] is near
    assert (out[far] == IDS["fondo"]).all() and (out[60:110, 40:200] == IDS["fondo"]).all()
    assert (out[200:280, 300:560] == IDS["mantel"]).all() and (out[behind] == IDS["fondo"]).all()


def test_copa_por_clase_propia_se_reemplaza_sin_platos(monkeypatch):
    labels = np.full((200, 300), IDS["fondo"], np.uint8)
    labels[80:160, 50:250] = IDS["mantel"]
    labels[90:120, 100:115] = IDS["copa"]  # hay copas, NO hay platos
    monkeypatch.setattr(render, "fetch_image", lambda url: Image.new("RGB", (64, 64), (220, 200, 120)))
    payload = {"photo": {"class_ids": {n: c for n, c in IDS.items() if n not in ("fondo", "piso")}},
               "items": [{"id": "copa", "name": "Copa de cristal con filo de oro", "candidates": cal.candidates("copa"), "patch_url": "p",
                          "color": "#e0e0e0", "mode": "REPLACE"}]}
    antes, avisos = render.plan({**payload, "items": [{**payload["items"][0], "candidates": ["vajilla"]}]}, labels)
    assert not antes and avisos[0]["code"] == "NO_TARGET"  # lo que hace hoy el producto
    plan = cal.plan_own_class(render.plan, tableware.item_kind)
    a, w = plan(payload, labels)
    assert not w and a[0]["class"] == "vajilla" and a[0]["kind"] == "copa" and a[0]["class_id"] == IDS["copa"]
