"""Modo Vestir (DEC 07/11/2026, docs/ESPEC_AMBIENTACION.md): un lugar puesto por silla, a escala, sobre la mesa vacía."""
import numpy as np

from app.pipeline import setting


def _escena():
    """Mesa cuadrada vista de frente y desde arriba: cara superior (trapecio) y caída; una silla al frente y una a la izquierda."""
    h, w = 400, 600
    table = np.zeros((h, w), bool)
    for y in range(100, 180):  # cara superior: se ensancha hacia el frente
        half = 120 + (y - 100)
        table[y, 300 - half:300 + half] = True
    table[180:300, 100:500] = True  # caída del mantel (vertical: ancho constante)
    front = np.zeros((h, w), bool)
    front[150:380, 260:340] = True  # silla del frente: 80 px de ancho ≈ 42 cm
    left = np.zeros((h, w), bool)
    left[60:220, 40:110] = True  # silla lateral a media mesa
    depth = np.repeat((np.arange(h, dtype=np.float32) / h)[:, None], w, 1)  # más cerca (mayor) hacia abajo
    return table, [front, left], depth


def test_cara_superior_y_perspectiva():
    table, _, _ = _escena()
    top, aspect = setting.top_face(table)
    assert top[100:180].any() and not top[200:].any()
    assert 0.2 < aspect < 0.5  # 80 px de fondo contra ~200 px de ancho medio


def test_un_lugar_por_silla_a_escala():
    table, chairs, depth = _escena()
    places = setting.places(table, chairs, depth)
    assert len(places) == 2
    s = 80 / setting.CHAIR_CM
    frente, izq = places
    assert frente["side"] == "front" and izq["side"] == "left"
    e = frente["plate"]
    assert abs(e["a"] - setting.PLATE_CM / 2 * s) < 2  # radio del plato base a la escala de la silla
    assert e["b"] < e["a"]  # círculo acostado: elipse achatada
    assert 100 <= e["cy"] < 180 and abs(e["cx"] - 300) < 10  # sobre la cara superior, frente a su silla
    assert izq["plate"]["cx"] < 300 and 120 < izq["plate"]["cy"] < 160  # de su lado, a su profundidad
    for p in places:
        for kind in ("cubierto", "servilleta", "copa"):
            assert p[kind].any(), kind
        assert not (p["cubierto"] & p["occluded"]).any()  # nada se pinta encima de una silla que está delante


def test_tipo_de_pieza_de_las_muestras_de_vestir():
    from app.pipeline import tableware

    nombres = {"Plato base cristal con filo dorado": "plato", "Servilleta de tela con aro metálico": "servilleta",
               "Cubertería dorada": "cubierto", "Copa de cristal con filo de oro": "copa"}
    assert {n: tableware.item_kind(n) for n in nombres} == nombres


def test_render_vestir_coloca_un_lugar_por_silla(monkeypatch):
    """Render con modelos falsos: en la mesa vacía, plato base, cubiertos, servilleta y copa (mode SET) se colocan sin
    avisos NO_TARGET y solo sobre la cubierta y la copa encima de ella; el resto de la foto no cambia."""
    import io

    from PIL import Image

    from app.pipeline import render, stages

    ids = stages.CLASS_ID
    labels = np.full((300, 400), ids["fondo"], np.uint8)
    labels[200:, :] = ids["piso"]
    for y in range(100, 150):  # cara superior en perspectiva y caída vertical
        labels[y, 200 - (70 + y - 100):200 + (70 + y - 100)] = ids["mantel"]
    labels[150:200, 80:320] = ids["mantel"]
    labels[150:290, 170:230] = ids["silla"]
    photo = Image.new("RGB", (400, 300), (200, 200, 200))
    images = {"raw": photo, "seg": Image.fromarray(labels), "depth": Image.new("L", (400, 300), 128),
              "p": Image.new("RGB", (512, 512), (212, 175, 55))}
    up = {}
    monkeypatch.setattr(render, "fetch_image", lambda url: images[url])
    monkeypatch.setattr(render, "put", lambda url, data, ct: up.__setitem__(url, data))
    silla = np.zeros((768, 1024), bool)
    silla[384:742, 435:589] = True
    monkeypatch.setattr(render.place, "instances", lambda image, cls, labels: [silla])
    names = ["Plato base cristal con filo dorado", "Cubertería dorada", "Servilleta de tela con aro metálico", "Copa de cristal con filo de oro"]
    payload = {"render_id": "v", "seed": 1, "lighting_preset": "WARM", "upload_url": "out",
               "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth", "class_ids": dict(ids)},
               "items": [{"id": n, "name": n, "candidates": ["mantel", "mesa"], "patch_url": "p", "mode": "SET"} for n in names]}
    out = render.render(payload)
    assert [w["code"] for w in out["warnings"]] == [] and len(out["assignments"]) == 4
    final = np.asarray(Image.open(io.BytesIO(up["out"])).convert("RGB"), np.int16)
    graded = np.asarray(Image.fromarray(np.full((768, 1024, 3), 200, np.uint8)), np.int16)
    cambio = np.abs(final - render.color.grade(graded.astype(np.uint8), "WARM")).max(-1) > 12
    mesa = render.dilate(np.asarray(Image.fromarray(labels).resize((1024, 768), Image.Resampling.NEAREST)) == ids["mantel"], 24)
    assert cambio.sum() > 500 and not (cambio & ~mesa).any()
