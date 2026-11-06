"""Sprint 6 · pasos 3 y 4 del SRS §2.3 con modelos falsos: texturas, Embedding Match, regiones y composición."""
import io
import socket

import numpy as np
import pytest
from PIL import Image

from app.pipeline import render, stages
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
    monkeypatch.setattr(render, "fetch_image", lambda url: images[url])
    monkeypatch.setattr(render, "put", lambda url, data, ct: uploads.__setitem__(url, data))
    monkeypatch.setattr(tex, "fetch_texture", lambda url: (_ for _ in ()).throw(tex.TextureError("respondió 404")))
    payload = {"render_id": "r1", "seed": 7, "lighting_preset": "WARM", "upload_url": "out",
               "photo": {"source_url": "raw", "segmentation_url": "seg", "depth_url": "depth", "class_ids": dict(IDS)},
               "items": [{"id": "i-silla", "name": "Silla Tiffany Dorada", "candidates": ["silla"], "patch_url": "patch-silla"},
                         {"id": "i-mantel", "name": "Mantel Velvet Terracota", "candidates": ["mantel", "mesa"], "patch_url": "patch-mantel"}]}
    return payload, photo, labels, uploads


def test_render_repinta_solo_las_siluetas(escena):
    payload, photo, labels, uploads = escena
    out = render.render(payload)
    final = np.asarray(Image.open(io.BytesIO(uploads["out"])).convert("RGB"), np.int16)
    w, h = render.working_size(400, 300)
    assert (out["width"], out["height"]) == (w, h) == (1024, 768)
    lab = np.asarray(Image.fromarray(labels).resize((w, h), Image.Resampling.NEAREST))
    orig = np.asarray(photo.resize((w, h), Image.Resampling.LANCZOS), np.int16)
    region = render.dilate(lab == IDS["silla"], render.DILATE_PX) | render.dilate(lab == IDS["mesa"], render.DILATE_PX)
    fondo_fuera = (lab == IDS["fondo"]) & ~render.dilate(region, 16)  # 16 px: bloques y submuestreo de color del JPEG
    assert np.abs(final[fondo_fuera] - orig[fondo_fuera]).max() <= 3  # "fondo" intacto fuera de las siluetas (salvo redondeo del JPEG)
    assert np.abs(final[lab == IDS["silla"]].mean(axis=0) - [212, 175, 55]).max() < 15  # la silla tomó su textura
    assert {a["class"] for a in out["assignments"]} == {"silla", "mesa"}  # sin mantel en la foto: va sobre la mesa
    assert out["models_version"] == render.MODELS_VERSION and out["warnings"] == []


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
    out = render.embed_item({"texture_url": "https://t.example/a.jpg", "patch_upload_url": "up"})
    assert len(out["embedding"]) == 768 and uploads["up"][1] == "image/jpeg"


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
