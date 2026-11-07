"""Sprint 6 · pasos 3 y 4 del SRS §2.3 con modelos falsos: texturas, Embedding Match, regiones y composición."""
import io
import socket

import numpy as np
import pytest
from PIL import Image

from app.pipeline import color, render, stages
from app.pipeline import texture as tex

IDS = stages.CLASS_ID


@pytest.fixture
def escena(monkeypatch):
    """Foto 400×300 con fondo arriba, piso abajo, una mesa y una silla; texturas en memoria; subidas capturadas."""
    photo = Image.new("RGB", (400, 300), (90, 140, 90))
    labels = np.full((300, 400), IDS["fondo"], np.uint8)
    labels[200:, :] = IDS["piso"]
    labels[120:200, 100:300] = IDS["mesa"]
    labels[150:260, 20:80] = IDS["silla"]
    images = {"raw": photo, "seg": Image.fromarray(labels), "depth": Image.new("L", (400, 300), 128),
              "patch-silla": Image.new("RGB", (512, 512), (212, 175, 55)), "patch-mantel": Image.new("RGB", (512, 512), (180, 60, 40))}
    uploads = {}
    monkeypatch.setattr(render, "fetch_image", lambda url: Image.fromarray(labels) if url == "seg" else images[url])  # labels: editable
    monkeypatch.setattr(render, "put", lambda url, data, ct: uploads.__setitem__(url, data))
    monkeypatch.setattr(tex, "fetch_texture", lambda url: (_ for _ in ()).throw(tex.TextureError("respondió 404")))
    payload = {"render_id": "r1", "seed": 7, "lighting_preset": "WARM", "upload_url": "out",
               "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth", "class_ids": dict(IDS)},
               "items": [{"id": "i-silla", "name": "Silla Tiffany Dorada", "candidates": ["silla"], "patch_url": "patch-silla"},
                         {"id": "i-mantel", "name": "Mantel Velvet Terracota", "candidates": ["mantel", "mesa"], "patch_url": "patch-mantel"}]}
    return payload, photo, labels, uploads


def _final(uploads, key="out"):
    return np.asarray(Image.open(io.BytesIO(uploads[key])).convert("RGB"), np.int16)


@pytest.mark.parametrize("luz", list(color.GRADES))
def test_nada_fuera_de_lo_pedido_cambia(escena, luz):
    """Revisión de calidad 1 y 5: fuera de las máscaras de lo elegido la imagen es la foto original con la corrección de
    luz del preset (solo tono, pixel por pixel): ningún objeto se agrega ni se mueve."""
    payload, photo, labels, uploads = escena
    payload["lighting_preset"] = luz
    out = render.render(payload)
    final = _final(uploads)
    w, h = render.working_size(400, 300)
    assert (out["width"], out["height"]) == (w, h) == (1024, 768)
    lab = np.asarray(Image.fromarray(labels).resize((w, h), Image.Resampling.NEAREST))
    graded = color.grade(np.asarray(photo.resize((w, h), Image.Resampling.LANCZOS)), luz).astype(np.int16)
    region = render.dilate(lab == IDS["silla"], render.DILATE_PX) | render.dilate(lab == IDS["mesa"], render.DILATE_PX)
    fuera = ~render.dilate(region, 16)  # 16 px: bloques y submuestreo de color del JPEG
    assert np.abs(final[fuera] - graded[fuera]).max() <= 3  # "fondo" y piso: solo la luz, sin cambios de estructura
    assert {a["class"] for a in out["assignments"]} == {"silla", "mesa"}  # sin mantel en la foto: va sobre la mesa
    assert out["models_version"] == render.MODELS_VERSION and out["warnings"] == []


@pytest.mark.parametrize("luz", list(color.GRADES))
def test_color_del_material_constante_en_cada_luz(escena, luz):
    """Revisión de calidad 2: el color dentro de la silla coincide con su muestra bajo esa luz (tolerancia Lab)."""
    payload, photo, labels, uploads = escena
    payload["lighting_preset"] = luz
    out = render.render(payload)
    assert {c["class"] for c in out["color_checks"]} == {"silla", "mesa"} and all(c["ok"] for c in out["color_checks"])
    lab = np.asarray(Image.fromarray(labels).resize((1024, 768), Image.Resampling.NEAREST))
    medido = color.rgb_to_lab(_final(uploads)[render.erode(lab == IDS["silla"], 8)].astype(np.uint8)).mean(axis=0)
    esperado = color.rgb_to_lab(color.grade(np.array([[[212, 175, 55]]], np.uint8), luz))[0, 0]
    assert color.delta(medido, esperado) <= render.COLOR_TOLERANCE


def test_la_luz_cambia_el_tono_no_la_estructura():
    """Revisión de calidad 5: el preset es monotónico por canal (no mueve bordes) y cada luz se ve distinta."""
    rng = np.random.default_rng(1)
    img = rng.integers(0, 256, (32, 32, 3), dtype=np.uint8)
    gray = np.repeat(np.arange(256, dtype=np.uint8)[:, None, None], 3, axis=2)
    for luz in color.GRADES:
        out = color.grade(gray, luz).astype(int)
        assert (np.diff(out[:, 0, :], axis=0) >= 0).all()  # más claro sigue siendo más claro
        g = color.grade(img, luz).astype(float).mean(-1)
        assert np.corrcoef(np.diff(img.astype(float).mean(-1), axis=1).ravel(), np.diff(g, axis=1).ravel())[0, 1] > 0.95
    warm, amber, party = (color.grade(gray[128:129], k)[0, 0].astype(int) for k in ("WARM", "AMBER", "RGB_PARTY"))
    assert warm[0] > warm[2] and amber[0] - amber[2] > warm[0] - warm[2] and party[2] > party[1]


def test_color_fuera_de_tolerancia_se_corrige():
    img = Image.new("RGB", (64, 64), (150, 150, 140))  # gris beige donde debía ir roble
    sil = np.zeros((64, 64), bool)
    sil[10:50, 10:50] = True
    a = {"item_id": "i", "class": "silla", "mode": "REPLACE", "color": "#8a5a32"}
    out, checks = render.anchor(img, [a], [sil], "WARM")
    assert checks[0]["corrected"] and checks[0]["delta_before"] > render.COLOR_TOLERANCE and checks[0]["ok"]
    assert (np.asarray(out)[~sil] == [150, 150, 140]).all()  # afuera, ni un pixel cambia


def test_mantel_con_caida_hasta_donde_algo_esta_delante():
    """Revisión de calidad 4: cubierta + caída por debajo de su borde, proporcional a la altura de la mesa (medida con
    las patas); una silla más cerca de la cámara queda delante del mantel."""
    labels = np.zeros((200, 200), np.uint8)
    labels[60:100, 40:160] = IDS["mantel"]  # cubierta: borde inferior en la fila 99
    labels[100:180, 50:56] = IDS["mesa"]  # patas hasta el piso (fila 179): la mesa mide 80 px
    labels[100:180, 144:150] = IDS["mesa"]
    labels[110:190, 120:140] = IDS["silla"]
    depth = np.full((200, 200), 0.5, np.float32)
    depth[110:190, 120:140] = 0.8  # la silla está más cerca
    fall, plane = render.drape(labels == IDS["mantel"], labels, depth)
    largo = round(render.DRAPE_RATIO * 80)
    assert fall[100:100 + largo, 60].all() and not fall[100 + largo + 1:, 60].any()
    assert not fall[115, 130] and fall[105, 100]  # la silla de enfrente no se tapa
    assert not fall[:100].any() and not fall[:, :40].any()  # solo debajo de la cubierta
    assert np.allclose(plane[fall], 0.5)  # la caída es un plano a la distancia del borde


def test_centro_de_mesa_en_la_franja_central():
    """P-35: la zona de colocación es la franja central de la cubierta, sin las puntas, y no sale de ella."""
    top = np.zeros((200, 300), bool)
    top[80:120, 30:270] = True  # cubierta larga y horizontal
    zone = render.placement(top)
    ys, xs = np.nonzero(zone)
    assert zone.any() and not (zone & ~top).any()
    assert xs.min() > 50 and xs.max() < 250  # sin las puntas
    assert abs(np.median(ys) - 97) < 8 and ys.max() <= 106  # alrededor del eje, más la elevación hacia arriba


def test_profundidad_suelta_en_lo_que_se_reemplaza_y_firme_en_superficies():
    """Revisión de calidad 3: la profundidad vieja no amarra la silla nueva; mesa, piso y fondo conservan la suya."""
    labels = np.full((200, 200), IDS["fondo"], np.uint8)
    labels[150:, :] = IDS["piso"]
    labels[80:120, 100:190] = IDS["mantel"]
    labels[60:180, 20:60] = IDS["silla"]
    depth = np.zeros((200, 200), np.float32)
    depth[:, ::8] = 1.0  # rayas finas: el difuminado las borra
    a = [{"item_id": "s", "name": "Silla", "class": "silla", "class_id": IDS["silla"], "mode": "REPLACE", "category": "SILLERIA_MOBILIARIO"},
         {"item_id": "m", "name": "Mantel", "class": "mantel", "class_id": IDS["mantel"], "mode": "REPLACE", "category": "MANTELERIA_TEXTILES"}]
    sils, control, _ = render.regions(labels, depth, a)
    assert control[100:140, 30:50].std() < 0.1  # silla: suelta
    assert (control[10:40, 100:190] == depth[10:40, 100:190]).all()  # fondo: firme
    assert (control[90:100, 100:190] == depth[90:100, 100:190]).all()  # cubierta del mantel: firme


def test_prompt_negativo_vajilla_vacia_y_material_del_catalogo():
    silla = {"name": "Silla Crossback roble envejecido", "class": "silla", "mode": "REPLACE", "color": "#8a5a32"}
    plato = {"name": "Plato base cristal con filo dorado", "class": "vajilla", "mode": "REPLACE", "color": "#f0ece0"}
    pos, neg = render.prompts([silla, plato], "WARM")
    assert "cross-back oak wood" in pos and "brown" in pos and "empty" in pos
    assert all(w in neg for w in ("food", "fruit", "drinks", "flowers", "extra objects"))
    _, neg2 = render.prompts([silla, {"name": "Centro de peonías", "class": "mantel", "mode": "ADD", "color": "#e0a0b0",
                                      "category": "DISENO_FLORAL"}], "WARM")
    assert "flowers" not in neg2 and "food" in neg2  # si eligieron flores, no se prohíben


def test_alta_calidad_sube_2k_y_4k_con_avance(escena):
    payload, _, _, uploads = escena
    payload.update(level="HIGH", upload_4k_url="out4k")
    avance = []
    out = render.render(payload, avance.append)
    big, two = Image.open(io.BytesIO(uploads["out4k"])), Image.open(io.BytesIO(uploads["out"]))
    assert big.size == (4096, 3072) and two.size == (2048, 1536)  # paso 5: 4K y 2K
    assert (out["width_4k"], out["width"], out["level"]) == (4096, 2048, "HIGH")
    assert avance == sorted(avance) and avance[-1] == 100


def test_centro_de_mesa_se_agrega_sobre_el_mantel(escena):
    payload, photo, labels, uploads = escena
    labels[130:170, 110:290] = IDS["mantel"]
    payload["items"].append({"id": "i-flor", "name": "Centro de peonías", "category": "DISENO_FLORAL", "mode": "ADD",
                             "candidates": ["mantel", "mesa"], "patch_url": "patch-silla", "color": "#e0a0b0"})
    out = render.render(payload)
    by = {a["item_id"]: a for a in out["assignments"]}
    assert by["i-flor"]["mode"] == "ADD" and by["i-flor"]["class"] == "mantel" and by["i-mantel"]["class"] == "mantel"
    final = _final(uploads)
    centro = color.grade(np.array([[[224, 160, 176]]], np.uint8), "WARM")[0, 0]
    assert np.abs(final[int(150 * 768 / 300), int(200 * 1024 / 400)] - centro).max() < 20  # el arreglo, al centro de la cubierta


def test_material_recortado_de_la_muestra():
    """Solo el insumo: un objeto sobre fondo neutro o una muestra limpia del material (sin lo que lo rodea)."""
    img = np.full((300, 400, 3), 230, np.uint8)
    img[50:150, 100:300] = (140, 90, 50)  # el insumo (más ancho que alto)
    img[60:90, 110:140] = (40, 200, 40)  # algo encima (una copa, una flor)
    mask = np.zeros((300, 400), bool)
    mask[50:150, 100:300] = True
    cut = np.asarray(tex.cutout(Image.fromarray(img), mask))
    assert cut.shape == (512, 512, 3) and (cut[5, 5] == tex.NEUTRAL).all() and (np.abs(cut[256, 256].astype(int) - [140, 90, 50]) < 4).all()
    mask[60:90, 110:140] = False  # SAM deja fuera lo que está encima
    sw = np.asarray(tex.swatch(Image.fromarray(img), mask))
    assert (np.abs(sw.reshape(-1, 3).astype(int) - [140, 90, 50]) < 6).all()  # puro material
    assert tex.largest_square(np.ones((5, 8), bool)) == (0, 0, 5)
    assert tex.material_words("Mantel Velvet Terracota") == "velvet terracotta"


def test_avisos_claros_sin_inventar(escena):
    payload, *_ = escena
    payload["items"] += [{"id": "i-plato", "name": "Plato filo dorado", "candidates": ["vajilla"], "patch_url": "patch-silla"},
                         {"id": "i-roto", "name": "Silla Crossback", "candidates": ["silla"], "texture_url": "https://ejemplo.com/x.jpg"},
                         {"id": "i-otra", "name": "Silla Chiavari", "candidates": ["silla"], "patch_url": "patch-mantel"}]
    out = render.render(payload)
    codes = {w["item_id"]: w["code"] for w in out["warnings"]}
    assert codes == {"i-plato": "NO_TARGET", "i-roto": "TEXTURE_ERROR", "i-otra": "DUPLICATE_TARGET"}
    assert "404" in next(w["message"] for w in out["warnings"] if w["item_id"] == "i-roto")


def test_sin_nada_que_pintar_falla_con_el_motivo(escena):
    payload, *_ = escena
    payload["items"] = [{"id": "i-plato", "name": "Plato", "candidates": ["vajilla"], "patch_url": "patch-silla"}]
    with pytest.raises(ValueError, match="no hay dónde poner «Plato»"):
        render.render(payload)


def test_composicion_no_toca_afuera():
    a = Image.new("RGB", (64, 64), (10, 20, 30))
    b = Image.new("RGB", (64, 64), (200, 200, 200))
    region = np.zeros((64, 64), bool)
    region[20:40, 20:40] = True
    out = np.asarray(render.composite(a, b, region))
    assert (out[~region] == [10, 20, 30]).all() and (out[30, 30] == [200, 200, 200]).all()


@pytest.mark.parametrize("ip, ok", [("8.8.8.8", True), ("127.0.0.1", False), ("10.0.0.5", False), ("169.254.169.254", False),
                                     ("172.21.0.3", False), ("::1", False)])
def test_textura_solo_desde_internet_publico(monkeypatch, ip, ok):
    """SSRF: la URL la escribe el salón; nunca debe alcanzar la red interna (core-api, redis, metadatos de la nube)."""
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(None, None, None, None, (ip, 443))])
    if ok:
        assert tex._public_host("https://texturas.example/mantel.jpg") == ip
    else:
        with pytest.raises(tex.TextureError, match="red interna"):
            tex._public_host("https://texturas.example/mantel.jpg")


def test_textura_solo_http():
    with pytest.raises(tex.TextureError, match="http"):
        tex._public_host("file:///etc/passwd")


def test_parche_y_embedding():
    p = tex.patch(Image.new("RGB", (800, 400), (1, 2, 3)))
    assert p.size == (512, 512)
    e = tex.embed_images([p])
    assert e.shape == (1, 768) and abs(np.linalg.norm(e[0]) - 1) < 1e-5
    assert tex.match(e[0], ["silla"])[0] == "silla"


def test_embed_item(monkeypatch):
    uploads = {}
    monkeypatch.setattr(tex, "fetch_texture", lambda url: Image.new("RGB", (600, 600), (5, 5, 5)))
    monkeypatch.setattr(render, "put", lambda url, data, ct: uploads.__setitem__(url, (data, ct)))
    out = render.embed_item({"texture_url": "https://t.example/a.jpg", "patch_upload_url": "up", "category": "SILLERIA_MOBILIARIO"})
    assert len(out["embedding"]) == 768 and uploads["up"][1] == "image/jpeg"
    assert out["color"] == "#050505" and out["patch_mode"] == "full"  # modelos falsos: sin detector, parche central


def test_match_prefiere_la_clase_principal_salvo_diferencia_clara(monkeypatch):
    e = np.zeros(768, np.float32)
    e[0] = 1.0  # con _unit sin cambios, la similitud es la primera columna del texto
    monkeypatch.setattr(tex, "_unit", lambda v: v)
    sims = lambda a, b: (lambda texts: np.array([[a] + [0] * 767, [b] + [0] * 767]))  # noqa: E731
    monkeypatch.setattr(tex, "embed_texts", sims(0.0673, 0.0692))
    assert tex.match(e, ["silla", "mesa"])[0] == "silla"  # casi empate (caso de la foto real): gana la principal
    monkeypatch.setattr(tex, "embed_texts", sims(0.05, 0.12))
    assert tex.match(e, ["silla", "mesa"])[0] == "mesa"  # diferencia clara: una mesa dada de alta como mobiliario


def test_conexion_fijada_a_la_ip_validada():
    """DNS rebinding: la petición va a la IP ya validada; el nombre viaja en Host y en el SNI de TLS."""
    assert tex._pinned("https://texturas.example/a/b.jpg?x=1", "93.184.216.34") == (
        "https://93.184.216.34/a/b.jpg?x=1", {"Host": "texturas.example"}, {"sni_hostname": "texturas.example"})
    assert tex._pinned("http://t.example:8080/a.jpg", "2606:2800::1")[0] == "http://[2606:2800::1]:8080/a.jpg"


def test_error_tecnico_no_llega_al_usuario(escena, monkeypatch):
    payload, *_ = escena
    monkeypatch.setattr(tex, "fetch_texture", lambda url: (_ for _ in ()).throw(OSError("connect to 10.0.0.7:6379 refused")))
    payload["items"].append({"id": "i-x", "name": "Silla X", "candidates": ["silla"], "texture_url": "https://t.example/x.jpg"})
    payload["items"] = payload["items"][1:]  # la silla queda solo con el insumo de textura rota
    out = render.render(payload)
    msg = next(w["message"] for w in out["warnings"] if w["item_id"] == "i-x")
    assert "10.0.0.7" not in msg and "no se pudo descargar" in msg


def test_color_del_insumo_sin_el_fondo_neutro_del_recorte(escena, monkeypatch):
    """Fase 3a (07/11/2026): sin "color" en el pedido, el color del insumo sale del recorte SIN su fondo gris neutro
    (tex.NEUTRAL); antes salía #808080 y la corrección Lab llevaba las sillas de roble hacia el gris."""
    payload, photo, labels, uploads = escena
    patch = Image.new("RGB", (512, 512), (tex.NEUTRAL,) * 3)
    patch.paste((76, 51, 37), (160, 60, 350, 470))  # la silla de roble oscuro, recortada sobre gris
    monkeypatch.setattr(render, "fetch_image", lambda url: patch if url == "patch-silla" else Image.fromarray(labels))
    assignments, _ = render.plan({**payload, "items": payload["items"][:1]}, labels)
    assert color.color_name(assignments[0]["color"]) == "dark walnut brown"
