"""#65: un cliente WON sin evento vigente aparta otra fecha y "mi cotización" dice el estado real (P-42)."""
import pytest

from app import tools
from tests.test_sprint10 import _say


def _client_won(monkeypatch, has_current_event, sent=None):
    find = tools.find_or_create_lead
    monkeypatch.setattr(tools, "find_or_create_lead",
                        lambda *a, **k: {**find(*a, **k), "stage": "WON", "has_current_event": has_current_event})
    if sent:
        monkeypatch.setattr(tools, "send_quotation", lambda *a: {"ok": True, "folio": "COT-0002", "proposal_url": "http://x/p", **sent})


def _offer(client, channel, queue):
    _say(client, channel, queue, "Hola, quiero informes para una boda de 250 personas")
    offer = _say(client, channel, queue, "20 de marzo 2027, unos 250, presupuesto 400 mil")["interactive"]
    return offer["action"]["sections"][0]["rows"][0]


# Op §2.3 · P-42
def test_cliente_sin_evento_vigente_aparta_otra_fecha(client, channel, queue, core, monkeypatch):
    _client_won(monkeypatch, has_current_event=False)
    button = _offer(client, channel, queue)
    out = _say(client, channel, queue, button["title"], reply={"id": button["id"], "title": button["title"]})
    assert "Te aparté" in out["text"]["body"]
    assert len(core["holds"]) == 1


@pytest.mark.parametrize("current, event_status, expected", [
    (False, "CANCELLED", "se canceló"),
    (False, None, "puedes verla y aceptarla"),
    (False, "CLOSED", "ya fue aceptada"),
    (True, "CONFIRMED", "ya fue aceptada"),
    (True, None, "ya fue aceptada"),
])
def test_mi_cotizacion_dice_el_estado_real(client, channel, queue, core, monkeypatch, current, event_status, expected):
    _client_won(monkeypatch, current, sent={"event_status": event_status})
    out = _say(client, channel, queue, "¿Me puedes cotizar?")
    assert expected in out["text"]["body"]
