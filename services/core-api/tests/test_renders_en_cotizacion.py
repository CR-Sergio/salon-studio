"""Sprint 7 · render pedido con `quotation_id` (P-26): solo en borrador, también en un acierto de caché y con bitácora."""
import uuid

from app.models import Quotation, QuotationStatus
from tests.test_photos import salon  # noqa: F401  (fixture)
from tests.test_renders import R, _listo, cotizacion, last_render, lista, pedir  # noqa: F401  (fixtures)
from tests.conftest import callback


def _bitacora(client, h, lead_id):
    return [a["description"] for a in client.get(f"/api/v1/crm/leads/{lead_id}/activity", headers=h).json()]


def test_render_con_cotizacion_aceptada_se_rechaza(client, lista, queue, cotizacion, db):
    db.get(Quotation, uuid.UUID(cotizacion["id"])).status = QuotationStatus.ACCEPTED
    db.commit()
    r = pedir(client, lista, "silla", quotation_id=cotizacion["id"])
    assert r.status_code == 409, r.text
    assert not [j for j in queue if j["kind"] == "RENDER_PREVIEW"]


def test_acierto_de_cache_se_adjunta_a_la_cotizacion_pedida(client, lista, queue, cotizacion):
    h = lista["salon"]["sales"]
    q = cotizacion["id"]
    otra = client.post("/api/v1/quotations", json={"lead_id": cotizacion["lead_id"]}, headers=h).json()
    render_id = _listo(client, lista, queue, "silla")
    assert client.post(f"/api/v1/quotations/{otra['id']}/renders/{render_id}", headers=h).status_code == 200
    again = pedir(client, lista, "silla", quotation_id=q)
    assert again.status_code == 200 and again.json()["cached"] is True
    assert again.json()["quotation_id"] == q
    assert len(client.get(f"/api/v1/quotations/{q}/renders", headers=h).json()) == 1
    assert any("Adjuntó un render" in d for d in _bitacora(client, h, cotizacion["lead_id"]))


def test_acierto_de_cache_devuelve_los_insumos_pedidos(client, lista, queue):
    _listo(client, lista, queue, "silla")
    again = pedir(client, lista, "silla", "menu")
    assert again.json()["cached"] is True
    assert again.json()["selected_decoration_ids"] == [lista["silla"], lista["menu"]]


def test_render_nuevo_con_cotizacion_queda_en_la_bitacora(client, lista, queue, cotizacion):
    h = lista["salon"]["sales"]
    r = pedir(client, lista, "silla", quotation_id=cotizacion["id"]).json()
    callback(client, last_render(queue)["job_id"], status="DONE", provider_used="LOCAL", duration_ms=1000, result={})
    assert client.get(f"/api/v1/ai/renders/{r['id']}", headers=h).json()["quotation_id"] == cotizacion["id"]
    assert any("Adjuntó un render" in d for d in _bitacora(client, h, cotizacion["lead_id"]))
