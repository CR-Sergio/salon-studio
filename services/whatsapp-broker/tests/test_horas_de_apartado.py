"""Fix #13 · C01b: el bot dice las horas de apartado que trae el core-api (regla de A07), no un 48 fijo."""
from app import core_client
from tests.test_sprint10 import _say


def test_oferta_y_confirmacion_dicen_las_horas_de_la_regla(client, channel, queue, core, monkeypatch):
    base = core_client._post

    def post(path, payload):
        r = base(path, payload)
        if path.endswith(("check-availability", "hold-date")):
            return type(r)(200, json={**r.json(), "hold_hours": 6}, request=r.request)
        return r

    monkeypatch.setattr(core_client, "_post", post)
    offer = _say(client, channel, queue, "Boda de 250 personas el 20 de marzo 2027, presupuesto 400 mil")["interactive"]
    assert "6 h sin costo" in offer["body"]["text"] and "48" not in offer["body"]["text"]
    button = offer["action"]["sections"][0]["rows"][0]
    done = _say(client, channel, queue, button["title"], reply={"id": button["id"], "title": button["title"]})["text"]["body"]
    assert "por 6 horas" in done and "48" not in done
