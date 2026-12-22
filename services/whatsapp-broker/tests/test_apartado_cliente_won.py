"""#42: un cliente cuyo evento ya está confirmado (WON) que toca un botón 'Apartar' viejo no recibe 'ya no está disponible'."""
from app import tools
from tests.test_sprint10 import _say


# Op §2.3: el bot responde conforme al estado real
def test_boton_apartar_viejo_con_lead_won_no_dice_que_no_esta_disponible(client, channel, queue, core, monkeypatch):
    _say(client, channel, queue, "Hola, quiero informes para una boda de 250 personas")
    offer = _say(client, channel, queue, "20 de marzo 2027, unos 250, presupuesto 400 mil")["interactive"]
    button = offer["action"]["sections"][0]["rows"][0]
    find = tools.find_or_create_lead
    monkeypatch.setattr(tools, "find_or_create_lead", lambda *a, **k: {**find(*a, **k), "stage": "WON"})
    calls = []
    monkeypatch.setattr(tools, "hold_date", lambda *a, **k: calls.append(a))
    out = _say(client, channel, queue, button["title"], reply={"id": button["id"], "title": button["title"]})
    assert "ya no está disponible" not in out["text"]["body"]
    assert calls == []
