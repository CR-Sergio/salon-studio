"""H3.7: el mensaje del bot corresponde al estado real (propuesta ya aceptada, botón de apartado viejo)."""
import httpx

from app import bot, core_client, worker
from tests.test_sprint10 import _say


def _with_quotation(monkeypatch):
    base = core_client._post

    def post(path, payload):
        if path.endswith("send-quotation"):
            body = {"ok": True, "folio": "COT-2027-0001", "proposal_url": "http://web/propuesta?t=abc"}
            return httpx.Response(200, json=body, request=httpx.Request("POST", "http://core/" + path))
        return base(path, payload)

    monkeypatch.setattr(core_client, "_post", post)


# Op §2.3: una propuesta aceptada (lead WON) no se acepta otra vez
def test_lead_won_que_pregunta_precio_no_recibe_invitacion_a_aceptar(client, channel, queue, core, monkeypatch):
    _say(client, channel, queue, "Hola, quiero informes para una boda de 250 personas")
    for lead in core["leads"].values():
        lead["stage"] = "WON"
    _with_quotation(monkeypatch)
    out = _say(client, channel, queue, "¿Cuál es el precio?")["text"]["body"]
    assert "COT-2027-0001" in out and "aceptarla" not in out


# Op §2.2 · C01b: un botón de apartado ya usado no cae al RAG
def test_segundo_toque_de_apartar_no_cae_al_rag(client, channel, queue, core, monkeypatch):
    process = worker.process
    rag = lambda tenant_id, question: bot.Answer("Insumo del catálogo: Renta exclusiva", "-", "-", False, [], 0)  # noqa: E731
    monkeypatch.setattr(worker, "process", lambda q, mid: process(q, mid, answer=rag))
    _say(client, channel, queue, "Hola, quiero informes para una boda de 250 personas")
    offer = _say(client, channel, queue, "20 de marzo 2027, unos 250, presupuesto 400 mil")["interactive"]
    button = offer["action"]["sections"][0]["rows"][0]
    reply = {"id": button["id"], "title": button["title"]}
    assert "Te aparté" in _say(client, channel, queue, button["title"], reply=reply)["text"]["body"]
    again = _say(client, channel, queue, button["title"], reply=reply)["text"]["body"]
    assert "ya no está vigente" in again
    assert core["tool_calls"].count("hold-date") == 1
