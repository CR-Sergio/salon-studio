"""P-41 · SPRINT11_DISENO §7: pase QR Ed25519. La puerta valida SIN red: firma con la llave pública que bajó el escáner
y hash en la lista de confirmados de su evento (R1). Criterio del Sprint 11: "uno alterado o de otro evento se rechaza"."""
import socket
import uuid
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PIL import Image, ImageDraw

from app import guest_flow as gf
from app import passes
from app.models import EventStatus, RsvpStatus, Tenant

EVENT, OTHER_EVENT, GUEST = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
MENU = SimpleNamespace(menu_options=[{"code": "RES", "name": "Res", "button": "Res"}], rsvp_deadline=None)


@pytest.fixture
def offline(monkeypatch):
    """Sin red: cualquier socket nuevo falla. La verificación no puede depender de nada fuera del proceso."""
    def no_network(*a, **kw):
        raise AssertionError("la verificación del pase intentó usar la red")

    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)


@pytest.fixture
def key():
    private = Ed25519PrivateKey.generate()
    return private, passes.public_b64(private)


def door(token: str, name="Familia López", party_size=4) -> dict:
    """La lista que el escáner bajó: solo filas CONFIRMED (formato §7)."""
    return passes.door_list([{"qr_code_hash": passes.qr_hash(token), "name": name, "party_size": party_size, "table": 8,
                              "menu_counts": {"RES": party_size}}])


def test_token_determinista_de_135_caracteres(key):
    private, _ = key
    token = passes.sign(private, EVENT, GUEST)
    assert token == passes.sign(private, EVENT, GUEST)  # R2b: mismo evento e invitado → mismo pase
    assert len(token) == 135 and token.startswith("v1.")
    assert len(passes.qr_hash(token)) == 64


def test_pase_valido_se_acepta_sin_red(key, offline):
    private, public = key
    token = passes.sign(private, EVENT, GUEST)
    assert passes.verify(public, token, EVENT) == GUEST
    assert passes.validate_at_door(public, token, EVENT, door(token))["party_size"] == 4


def test_pase_alterado_se_rechaza_sin_red(key, offline):
    private, public = key
    token = passes.sign(private, EVENT, GUEST)
    other_guest = passes.sign(private, EVENT, uuid.uuid4()).split(".")[2]
    forged = ".".join([*token.split(".")[:2], other_guest, token.split(".")[3]])  # cambia el invitado, firma vieja
    flipped = token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]
    for bad, reason in ((forged, "SIGNATURE"), (flipped, "SIGNATURE"), ("v1.nada", "FORMAT"), ("v2." + token[3:], "FORMAT"), ("", "FORMAT")):
        with pytest.raises(passes.InvalidPass) as e:
            passes.validate_at_door(public, bad, EVENT, door(token))
        assert e.value.reason == reason


def test_pase_de_otro_evento_se_rechaza_sin_red(key, offline):
    private, public = key
    token = passes.sign(private, OTHER_EVENT, GUEST)
    with pytest.raises(passes.InvalidPass) as e:
        passes.validate_at_door(public, token, EVENT, door(token))
    assert e.value.reason == "OTHER_EVENT"


def test_pase_firmado_con_la_llave_de_otro_tenant_se_rechaza_sin_red(key, offline):
    _, public = key
    token = passes.sign(Ed25519PrivateKey.generate(), EVENT, GUEST)
    with pytest.raises(passes.InvalidPass) as e:
        passes.validate_at_door(public, token, EVENT, door(token))
    assert e.value.reason == "SIGNATURE"


def test_pase_de_un_invitado_que_declino_se_rechaza_sin_red(key, offline):
    """R1 · camino 2 de §8.3: con un escáner que solo revisa la firma, el pase que llegó después de "No podré asistir" entraba.
    La firma sigue siendo buena (el token es determinista), así que la lista de confirmados es la que lo rechaza."""
    private, public = key
    token = passes.sign(private, EVENT, GUEST)
    row = gf.Row(RsvpStatus.PENDING, 4, {}, None, None)
    confirmed = gf.apply_tap(row, SimpleNamespace(status=EventStatus.CONFIRMED), MENU, gf.PickDish(GUEST, "RES"), None, False, passes.qr_hash(token)).row
    declined = gf.apply_tap(confirmed, SimpleNamespace(status=EventStatus.CONFIRMED), MENU, gf.Decline(GUEST), None, False, passes.qr_hash(token)).row
    rows = [{"qr_code_hash": r.qr_code_hash, "name": "Familia López", "party_size": r.party_size, "table": None, "menu_counts": r.menu_counts}
            for r in (declined,) if r.rsvp_status == RsvpStatus.CONFIRMED]
    assert passes.verify(public, token, EVENT) == GUEST  # la firma sola no basta
    with pytest.raises(passes.InvalidPass) as e:
        passes.validate_at_door(public, token, EVENT, passes.door_list(rows))
    assert e.value.reason == "NOT_CONFIRMED"


def test_r7_un_pase_de_n_deja_entrar_a_n_como_maximo(key):
    private, public = key
    token = passes.sign(private, EVENT, GUEST)
    entry = passes.validate_at_door(public, token, EVENT, door(token, party_size=2))
    assert [passes.admits(entry, entered) for entered in range(4)] == [True, True, False, False]


def test_llaves_del_tenant_se_crean_una_vez_y_la_privada_va_cifrada(db):
    tenant = Tenant(name="Salón")
    db.add(tenant)
    db.commit()
    first = passes.ensure_tenant_keys(db, tenant.id)
    db.commit()
    again = passes.ensure_tenant_keys(db, tenant.id)
    db.commit()
    assert passes.public_b64(first) == passes.public_b64(again) == db.get(Tenant, tenant.id).pass_public_key
    stored = db.get(Tenant, tenant.id).pass_private_key_enc
    raw = passes.private_raw_b64(first)
    assert raw not in stored  # cifrada con Fernet


def test_imagen_del_pase_es_un_png_con_el_qr(key):
    private, _ = key
    png = passes.pass_image(passes.sign(private, EVENT, GUEST), "Familia López", 4, "Res ×3, Vegano ×1", "Mesa 8", "Boda Camila & Andrés")
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 2000


def test_el_pase_lleva_los_colores_de_la_empresa(key):
    from io import BytesIO

    from PIL import Image

    colors = {"primary": "#0A7D5A", "soft": "#BFE8DA", "ink": "#06543C", "dark": "#1B0A33"}
    png = passes.pass_image(passes.sign(key[0], EVENT, GUEST), "Familia López", 4, "Res ×4", "Mesa 8", "Boda", colors=colors)
    assert Image.open(BytesIO(png)).convert("RGB").getpixel((2, 2)) == (0x1B, 0x0A, 0x33)


def test_la_fuente_del_pase_tiene_acentos_y_el_signo_por():
    """Visto en vivo (21/11/2026): con la fuente por defecto "Familia López" y "Res ×4" salían con cuadros."""
    font = passes._font(24)
    def glyph(ch: str) -> bytes:
        img = Image.new("L", (40, 40))
        ImageDraw.Draw(img).text((4, 4), ch, fill=255, font=font)
        return img.tobytes()

    missing = glyph("\U0010fffd")  # un carácter que ninguna fuente trae: su cuadro de "no existe"
    for ch in "óíéáñ×·":
        assert glyph(ch) != missing, ch
