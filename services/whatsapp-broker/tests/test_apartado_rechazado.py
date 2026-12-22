"""H3.4: si el core-api rechaza el apartado (409), el cliente recibe respuesta y el mensaje no se reintenta."""
import httpx
from sqlalchemy import select

from app import core_client
from app.db import engine, messages
from tests.test_sprint10 import _say


# Op §2.2 · C01b: el bot le dice al cliente si quedó el apartado
def test_apartado_rechazado_con_409_avisa_al_cliente_y_no_reintenta(client, channel, queue, core, monkeypatch):
    ok = core_client._post

    def post(path, payload):
        if path.endswith("hold-date"):
            return httpx.Response(409, json={"detail": "Fecha ocupada"}, request=httpx.Request("POST", "http://core/" + path))
        return ok(path, payload)

    monkeypatch.setattr(core_client, "_post", post)
    _say(client, channel, queue, "Hola, quiero informes para una boda de 250 personas")
    offer = _say(client, channel, queue, "20 de marzo 2027, unos 250, presupuesto 400 mil")["interactive"]
    button = offer["action"]["sections"][0]["rows"][0]
    out = _say(client, channel, queue, button["title"], reply={"id": button["id"], "title": button["title"]})
    assert "ya no está disponible" in out["text"]["body"]
    with engine.connect() as conn:
        rows = conn.execute(select(messages.c.status, messages.c.attempts).where(messages.c.direction == "IN")).all()
    assert all(r.status == "DONE" and r.attempts == 0 for r in rows)
