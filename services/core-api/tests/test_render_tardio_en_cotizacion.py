"""Issue #40 · un render pedido con `quotation_id` en borrador no se adjunta si la cotización ya salió de borrador al terminar (DEC Sprint 7; #26)."""
import uuid

from app.models import Quotation, QuotationStatus
from tests.test_photos import salon  # noqa: F401  (fixture)
from tests.test_renders import R, _listo, cotizacion, last_render, lista, pedir  # noqa: F401  (fixtures)
from tests.conftest import callback


def test_render_que_termina_despues_de_enviar_no_se_adjunta(client, lista, queue, cotizacion, db):
    h = lista["salon"]["sales"]
    r = pedir(client, lista, "silla", quotation_id=cotizacion["id"])
    assert r.status_code in (200, 202), r.text
    db.get(Quotation, uuid.UUID(cotizacion["id"])).status = QuotationStatus.SENT
    db.commit()
    callback(client, last_render(queue)["job_id"], status="DONE", provider_used="LOCAL", duration_ms=1000, result={})
    out = client.get(f"/api/v1/ai/renders/{r.json()['id']}", headers=h).json()
    assert out["quotation_id"] is None
    assert client.get(f"/api/v1/quotations/{cotizacion['id']}/renders", headers=h).json() == []
