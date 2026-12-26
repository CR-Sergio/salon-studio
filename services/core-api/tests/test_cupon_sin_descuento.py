"""Cupones · Operativo §2.2 · DEC P-13 · #141 (MrM 26/12/2026): un cupón que pierde contra el descuento por volumen no se gasta."""
from app.routers import quotations as quotations_router
from tests.test_quotations import Q, _add, setup  # noqa: F401
from tests.test_r7_archivar import cruzar


def _draft(client, setup, item, guests):  # noqa: F811
    h = setup["h"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, setup["items"][item], str(guests if item == "BAN" else 1))
    r = client.patch(f"{Q}/{qid}", json={"coupon_code": "UNO"}, headers=h)
    assert r.status_code == 200, r.text
    return qid


def _send(client, setup, qid):  # noqa: F811
    r = client.post(f"{Q}/{qid}/send", headers=setup["h"])
    assert r.status_code == 200, r.text
    return r.json()["breakdown"]["discount_source"]


def test_solo_cuenta_el_cupon_que_desconto(client, setup):  # noqa: F811
    client.post("/api/v1/coupons", json={"code": "UNO", "discount_percentage": "3", "max_uses": 1}, headers=setup["h_admin"])

    def uses():
        return client.get("/api/v1/coupons", headers=setup["h"]).json()[0]["uses"]

    lost = _draft(client, setup, "BAN", 200)
    assert uses() == 0
    assert (_send(client, setup, lost), uses()) == ("VOLUME", 0)
    won = _draft(client, setup, "REN", 200)
    assert uses() == 1
    assert (_send(client, setup, won), uses()) == ("COUPON", 1)


def test_un_borrador_que_empieza_a_descontar_no_se_envia_sin_usos(client, setup):  # noqa: F811
    client.post("/api/v1/coupons", json={"code": "UNO", "discount_percentage": "3", "max_uses": 1}, headers=setup["h_admin"])
    lost, h = _draft(client, setup, "BAN", 200), setup["h"]
    _send(client, setup, _draft(client, setup, "REN", 200))
    _add(client, h, lost, setup["items"]["REN"], "5")  # ahora el cupón gana, y su único uso ya se gastó
    assert client.post(f"{Q}/{lost}/send", headers=h).status_code == 422


def test_el_empate_con_el_volumen_no_gasta_el_cupon(client, setup):  # noqa: F811
    client.post("/api/v1/coupons", json={"code": "UNO", "discount_percentage": "8", "max_uses": 1}, headers=setup["h_admin"])
    _draft(client, setup, "BAN", 220)
    assert client.get("/api/v1/coupons", headers=setup["h"]).json()[0]["uses"] == 0


def test_sin_usos_se_envia_la_cotizacion_que_no_gasta_el_cupon(client, setup):  # noqa: F811
    client.post("/api/v1/coupons", json={"code": "UNO", "discount_percentage": "3", "max_uses": 1}, headers=setup["h_admin"])
    lost = _draft(client, setup, "BAN", 200)
    _send(client, setup, _draft(client, setup, "REN", 200))
    assert _send(client, setup, lost) == "VOLUME"


def test_cambiar_el_porcentaje_no_devuelve_un_uso(client, setup):  # noqa: F811
    c = client.post("/api/v1/coupons", json={"code": "UNO", "discount_percentage": "3", "max_uses": 1}, headers=setup["h_admin"]).json()
    _draft(client, setup, "REN", 200)
    assert client.patch(f"/api/v1/coupons/{c['id']}", json={"discount_percentage": "5"}, headers=setup["h_admin"]).json()["uses"] == 1


def test_de_dos_borradores_el_ultimo_uso_es_de_quien_envia_primero(client, setup, monkeypatch):  # noqa: F811
    client.post("/api/v1/coupons", json={"code": "UNO", "discount_percentage": "3", "max_uses": 1}, headers=setup["h_admin"])
    h, both = setup["h"], []
    for _ in range(2):
        both.append(client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"])
        assert client.patch(f"{Q}/{both[-1]}", json={"coupon_code": "UNO"}, headers=h).status_code == 200
    for qid in both:
        _add(client, h, qid, setup["items"]["REN"], "1")
    # el primero se detiene con el cupón tomado; el segundo espera y ya cuenta ese uso
    assert cruzar(monkeypatch, quotations_router, "log",
                  *[lambda c, q=q: c.post(f"{Q}/{q}/send", headers=h) for q in both]) == (200, 422)
