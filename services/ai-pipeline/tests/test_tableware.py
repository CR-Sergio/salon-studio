"""Vajilla por instancia y determinista (DEC 06/11/2026, revisión de MrM · Op §4 fidelidad), con modelos falsos."""
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.pipeline import color, render, stages, tableware

IDS = stages.CLASS_ID
PLATES = [[200, 300, 300, 380], [450, 300, 550, 380], [700, 300, 800, 380]]
CUTLERY = [310, 300, 318, 380]  # largo y delgado
GLASS = [560, 220, 590, 300]  # más alta que ancha
GOLD, BLUE, BROWN = (200, 160, 60), (60, 90, 200), (120, 80, 50)


@pytest.fixture
def mesa(monkeypatch):
    """Foto 1024×768 (ya del tamaño de trabajo): mantel café con 3 platos dorados, un cubierto y una copa."""
    img = Image.new("RGB", (1024, 768), (90, 140, 90))
    d = ImageDraw.Draw(img)
    d.rectangle([100, 200, 900, 450], fill=BROWN)
    for b in PLATES:
        d.rectangle(b, fill=GOLD)
    d.rectangle(CUTLERY, fill=(180, 180, 180))
    d.rectangle(GLASS, fill=(200, 220, 240))
    labels = np.full((768, 1024), IDS["fondo"], np.uint8)
    labels[200:451, 100:901] = IDS["mantel"]
    for b in PLATES + [CUTLERY, GLASS]:
        labels[b[1]:b[3] + 1, b[0]:b[2] + 1] = IDS["vajilla"]
    sample = Image.new("RGB", (512, 512), (128, 128, 128))
    ImageDraw.Draw(sample).ellipse([56, 56, 456, 456], fill=BLUE)
    images = {"raw": img, "seg": Image.fromarray(labels), "depth": Image.new("L", (1024, 768), 128), "plato": sample,
              "mantel": Image.new("RGB", (512, 512), (180, 60, 40))}
    uploads, calls = {}, []
    boxes = {"todo": PLATES + [CUTLERY, GLASS]}

    def detect(image, names):
        calls.append(names)
        found = boxes["todo"] if len(calls) == 1 else boxes.get("render", boxes["todo"])
        return [{"label": "vajilla", "score": 0.9, "box": [float(v) for v in b]} for b in found] if names == ["vajilla"] else []

    monkeypatch.setattr(stages, "detect", detect)
    monkeypatch.setattr(render, "fetch_image", lambda url: images[url])
    monkeypatch.setattr(render, "put", lambda url, data, ct: uploads.__setitem__(url, data))
    payload = {"render_id": "r", "seed": 3, "lighting_preset": "WARM", "upload_url": "out",
               "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth", "class_ids": dict(IDS)},
               "items": [{"id": "plato", "name": "Plato base cristal con filo dorado", "candidates": ["vajilla"], "patch_url": "plato", "color": "#3c5ac8"},
                         {"id": "mantel", "name": "Mantel Velvet Terracota", "category": "MANTELERIA_TEXTILES", "candidates": ["mantel"],
                          "patch_url": "mantel", "color": "#b43c28"}]}
    return payload, img, uploads, boxes


def _out(uploads):
    return np.asarray(Image.open(io.BytesIO(uploads["out"])).convert("RGB"), np.int16)


def lit(rgb):
    return color.grade(np.array([[rgb]], np.uint8), "WARM")[0, 0].astype(np.int16)


def test_platos_por_instancia_y_lo_demas_se_conserva(mesa):
    payload, img, uploads, _ = mesa
    out = render.render(payload)
    final = _out(uploads)
    graded = color.grade(np.asarray(img), "WARM").astype(np.int16)
    for x0, y0, x1, y1 in PLATES:  # cada plato, en su lugar y con la muestra del catálogo (no una charola)
        assert np.abs(final[(y0 + y1) // 2, (x0 + x1) // 2] - lit(BLUE)).max() < 25
    assert np.abs(final[340, 375] - graded[340, 375]).max() > 40  # entre platos ya no hay vajilla nueva: es mantel
    cx, cy = (CUTLERY[0] + CUTLERY[2]) // 2, (CUTLERY[1] + CUTLERY[3]) // 2
    assert np.abs(final[cy, cx] - graded[cy, cx]).max() <= 6  # el cubierto (no elegido) sigue igual
    gx, gy = (GLASS[0] + GLASS[2]) // 2, (GLASS[1] + GLASS[3]) // 2
    assert np.abs(final[gy, gx] - graded[gy, gx]).max() <= 6  # la copa también
    t = out["tableware_check"]
    assert (t["plates_before"], t["plates_after"], t["ok"]) == (3, 3, True) and out["checks_ok"]
    assert all(abs(r - 1) <= 0.25 for r in t["scale"]) and len(t["scale"]) == 3


def test_el_mantel_nunca_borra_la_vajilla(mesa):
    payload, img, uploads, _ = mesa
    payload["items"] = payload["items"][1:]  # solo el mantel
    out = render.render(payload)
    final = _out(uploads)
    graded = color.grade(np.asarray(img), "WARM").astype(np.int16)
    for x0, y0, x1, y1 in PLATES + [CUTLERY, GLASS]:
        c = ((y0 + y1) // 2, (x0 + x1) // 2)
        assert np.abs(final[c] - graded[c]).max() <= 6  # toda la vajilla original, encima del mantel nuevo
    assert np.abs(final[420, 150] - lit((180, 60, 40))).max() < 25  # y el mantel sí cambió
    assert out["tableware_check"]["ok"]


def test_si_faltan_platos_en_el_render_se_marca(mesa):
    payload, _, uploads, boxes = mesa
    boxes["render"] = PLATES[:1]  # al volver a detectar en el render solo aparece un plato
    out = render.render(payload)
    t = out["tableware_check"]
    assert (t["plates_before"], t["plates_after"], t["count_ok"]) == (3, 1, False)
    assert not out["checks_ok"] and any(w["code"] == "TABLEWARE_MISMATCH" for w in out["warnings"])


def test_escala_fuera_de_tolerancia():
    def plate(cx, area):
        return {"ellipse": {"cx": cx, "cy": 50.0, "a": 20.0, "b": 10.0, "theta": 0.0, "area": 0}, "box_area": area}

    before = [plate(50, 1000), plate(150, 1000)]
    assert tableware.verify(before, [plate(50, 1100), plate(150, 900)])["ok"]
    bad = tableware.verify(before, [plate(50, 1400), plate(150, 1000)])
    assert bad["count_ok"] and not bad["scale_ok"] and bad["scale"] == [1.4, 1.0]


def test_plato_sobre_plato_base_cuenta_como_un_lugar():
    big = np.zeros((200, 200), bool)
    big[40:160, 40:160] = True
    small = np.zeros((200, 200), bool)
    small[80:120, 80:120] = True
    other = np.zeros((200, 200), bool)
    other[10:30, 170:195] = True
    ps = tableware.plates([{"mask": m, "kind": "plato", "box": [0, 0, 1, 1]} for m in (small, big, other)])
    assert len(ps) == 2 and ps[0]["mask"] is big


def test_homografia_lleva_la_muestra_a_la_elipse_del_plato():
    sample = Image.new("RGB", (512, 512), (128, 128, 128))
    ImageDraw.Draw(sample).ellipse([106, 156, 406, 356], fill=BLUE)  # el plato de la muestra, visto en perspectiva
    src = tableware.sample_ellipse(sample)
    assert abs(src["a"] - 150) < 6 and abs(src["b"] - 100) < 6
    dst = {"cx": 300.0, "cy": 200.0, "a": 60.0, "b": 25.0, "theta": 0.3, "area": 0}
    rgb, alpha = tableware.warp(sample, src, dst, (600, 400))
    inside = alpha > 0.5
    assert abs(inside.sum() - np.pi * 60 * 25) / (np.pi * 60 * 25) < 0.05  # mismo tamaño que el plato real
    assert np.abs(rgb[200, 300].astype(int) - BLUE).max() < 10  # y con la muestra encima
    fit = tableware.ellipse(inside)
    assert abs(fit["cx"] - 300) < 1 and abs(fit["cy"] - 200) < 1


@pytest.mark.parametrize("name, kind", [("Plato base cristal con filo dorado", "plato"), ("Copa de cristal tallada", "copa"),
                                        ("Juego de cubiertos dorados", "cubierto"), ("Servilleta de lino", "servilleta")])
def test_tipo_de_pieza_por_nombre(name, kind):
    assert tableware.item_kind(name) == kind


def test_cubiertos_sin_halo_del_mantel_viejo():
    """Lo que dentro de la máscara de un cubierto es la mesa vieja no se conserva: ahí va el mantel nuevo."""
    img = np.full((100, 100, 3), 235, np.uint8)  # mesa de mármol blanco
    img[40:60, 45:47] = (190, 160, 70)  # tenedor dorado
    img[40:60, 53:55] = (190, 160, 70)  # cuchillo
    labels = np.full((100, 100), IDS["mesa"], np.uint8)
    mask = np.zeros((100, 100), bool)
    mask[38:62, 43:57] = True  # SAM toma el par completo, con el mármol de en medio
    gap = tableware.see_through(Image.fromarray(img), labels, [IDS["mesa"]], [{"kind": "cubierto", "mask": mask}])
    assert gap[50, 50] and not gap[50, 45] and not gap[50, 54]  # el mármol de en medio se va; el metal se queda


def test_copa_deja_ver_el_plato_nuevo_y_conserva_su_borde():
    img = np.full((100, 100, 3), 120, np.uint8)  # mantel
    img[20:80, 20:80] = 245  # plato viejo blanco
    img[30:70, 40:60] = 245  # la copa transparente deja ver el plato viejo
    img[30:70, 40] = 60  # borde de la copa (oscuro)
    labels = np.full((100, 100), IDS["mantel"], np.uint8)
    plate = np.zeros((100, 100), bool)
    plate[20:80, 20:80] = True
    glass = np.zeros((100, 100), bool)
    glass[30:70, 40:61] = True
    gap = tableware.see_through(Image.fromarray(img), labels, [IDS["mantel"]],
                                [{"kind": "plato", "mask": plate}, {"kind": "copa", "mask": glass}], ("plato",))
    assert gap[50, 50] and not gap[50, 40]  # el plato viejo detrás del cristal se va; el borde se queda
