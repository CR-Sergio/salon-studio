"""C01b · «Apartar» una fecha que ya pasó: el core-api contesta 422 y el cliente recibe respuesta (issue #53)."""
import httpx
from sqlalchemy import select

from app import core_client
from app.db import engine, messages
from tests.test_sprint10 import _say


def test_apartar_una_fecha_pasada_contesta_y_no_se_reintenta(client, channel, queue, core, monkeypatch):
    ok = core_client._post
    monkeypatch.setattr(core_client, "_post", lambda path, body: httpx.Response(
        422, json={"detail": "La fecha del evento ya pasó"}, request=httpx.Request("POST", "http://core/" + path))
        if path == "tools/hold-date" else ok(path, body))
    _say(client, channel, queue, "Hola, quiero informes para una boda de 250 personas")
    offer = _say(client, channel, queue, "20 de marzo 2027, unos 250, presupuesto 400 mil")["interactive"]
    button = offer["action"]["sections"][0]["rows"][0]
    out = _say(client, channel, queue, button["title"], reply={"id": button["id"], "title": button["title"]})
    assert "¿Qué otra fecha te interesa?" in out["text"]["body"]
    with engine.connect() as conn:
        rows = conn.execute(select(messages.c.status, messages.c.attempts).where(messages.c.direction == "IN")).all()
    assert all(r.status == "DONE" and r.attempts == 0 for r in rows)
