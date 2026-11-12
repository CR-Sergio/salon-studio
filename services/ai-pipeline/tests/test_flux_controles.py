"""Controles alrededor de FLUX (P-36/P-37): sugerencia de mesa, sillas por profundidad, zona estricta, pegado sin escalón."""
import numpy as np

from scripts import flux_controles as fc

IDS = {"mantel": 6, "mesa": 1, "silla": 3, "piso": 2, "fondo": 8}


def _escena():
    h, w = 300, 600
    labels = np.full((h, w), IDS["fondo"], np.uint8)
    labels[200:, :] = IDS["piso"]
    labels[60:110, 40:200] = IDS["mantel"]  # mesa del fondo
    labels[160:260, 300:560] = IDS["mantel"]  # mesa del frente
    depth = np.repeat((np.arange(h, dtype=np.float32) / h)[:, None], w, 1)  # cerca = mayor, hacia abajo
    return labels, depth


def test_sugerencia_es_la_mesa_mas_cercana():
    labels, depth = _escena()
    cands = fc.tables(labels, IDS)
    assert len(cands) == 2 and cands[fc.suggest(cands, depth)][200, 400]


def test_sillas_de_la_mesa_por_contacto_y_profundidad():
    labels, depth = _escena()
    cands = fc.tables(labels, IDS)
    table = cands[fc.suggest(cands, depth)]
    frente = np.zeros_like(table)
    frente[180:270, 260:298] = True  # junto a la mesa, base a su profundidad
    atras = np.zeros_like(table)
    atras[100:165, 400:430] = True  # sus patas quedan detrás de la mesa: en la imagen "toca" la cubierta...
    depth = depth.copy()
    depth[atras] = 0.3  # ...pero su profundidad es la suya, más lejos que la mesa
    keep = fc.chairs_of(table, [frente, atras], depth)
    assert len(keep) == 1 and keep[0] is frente


def test_zona_estricta_sin_piso_ni_franja_de_lado_a_lado():
    labels, _ = _escena()
    table = labels == IDS["mantel"]
    table[:120] = False  # solo la del frente
    z = fc.zone(table, [], labels == IDS["piso"])
    assert z[200, 400] and z[150, 400]  # la cubierta y un poco por encima (centro y copas)
    assert not z[150, 100] and not z[290, 400]  # ni a los lados de la mesa ni el piso de abajo


def test_pegado_igualando_el_color_y_sin_cambios_fuera_del_recorte():
    rng = np.random.default_rng(0)
    photo = rng.integers(60, 200, (300, 600, 3), dtype=np.uint8)
    z = np.zeros((300, 600), bool)
    z[100:200, 200:400] = True
    box = (150, 50, 450, 250)
    gen = np.clip(photo[50:250, 150:450].astype(int) + 40, 0, 255).astype(np.uint8)  # FLUX subió la luz de todo el recorte
    gen[50:150, 50:250] = (200, 80, 40)  # y pintó el mantel nuevo
    out = fc.paste(photo, gen, box, z, match=True)
    assert (out[:50] == photo[:50]).all() and (out[:, :150] == photo[:, :150]).all()  # fuera del recorte: idéntico
    borde = np.abs(out[100:200, 197].astype(int) - photo[100:200, 197]).mean()
    assert borde < 8  # el escalón de luz (+40) desaparece al igualar el color
    assert abs(int(out[150, 300, 0]) - 200) < 60  # el mantel nuevo sí queda


def test_instruccion_con_cantidades_y_prohibiciones():
    p = fc.prompt("reestilizar", 6, "round")
    for frase in ("exactly 6 chairs", "exactly 6 place settings", "Do not add, remove or move any furniture",
                  "Remove all the existing glassware", "existing centerpiece", "Keep the table round", "Do not change the floor"):
        assert frase in p
    assert "cross-back" not in fc.prompt("vestir", 0, "rectangular")


def test_clic_elige_la_mesa_y_junta_sus_fragmentos_sin_falsas():
    labels, depth = _escena()
    labels[10:40, 280:320] = 12  # un candelabro detectado como "centro": no es mesa
    ids = {**IDS, "centro": 12}
    labels[160:260, 410:440] = IDS["fondo"]  # una silla de adelante parte el mantel del frente en dos
    cands = fc.tables(labels, ids)
    assert len(cands) == 3  # mesa del fondo + 2 fragmentos del frente; sin el candelabro
    k = fc.pick(cands, (350, 200))
    mesa = fc.with_fragments(cands, k, depth)
    assert mesa[200, 350] and mesa[200, 500] and not mesa[80, 100]  # los dos trozos del frente, no la del fondo


def test_hex_amarrado_al_mantel_en_la_instruccion():
    assert "tablecloth in color #C8553D" in fc.prompt("vestir", 4, "round", "#C8553D")


def test_recolor_mueve_solo_el_tono_de_la_tela_y_conserva_la_luz():
    from app.pipeline import color

    img = np.zeros((60, 80, 3), np.uint8)
    img[:] = (180, 150, 90)  # ocre
    img[:, :20] = (90, 90, 90)  # fuera de la mesa
    img[20:30, 40:50] = (240, 240, 240)  # un plato encima
    mesa = np.zeros((60, 80), bool)
    mesa[:, 20:] = True
    target = color.rgb_to_lab(np.array([[[200, 85, 61]]], np.uint8))[0, 0]  # terracota
    out = fc.recolor(img, mesa, target)
    lab_in, lab_out = color.rgb_to_lab(img), color.rgb_to_lab(out)
    assert (out[:, :18] == img[:, :18]).all() and (out[22:28, 42:48] == img[22:28, 42:48]).all()  # fuera y el plato: igual
    assert abs(lab_out[40, 60, 0] - lab_in[40, 60, 0]) < 1.5  # L intacta
    assert np.hypot(*(lab_out[40, 60, 1:] - target[1:])) < 3  # a*, b* en el terracota
