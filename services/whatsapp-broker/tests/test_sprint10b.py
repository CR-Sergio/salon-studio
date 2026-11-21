"""Sprint 10b · correcciones del Sprint 10 (P-39/P-40)."""
from app.commercial import Out
from app.worker import outbound_payload

LONG = Out("¡Buenas noticias!", ({"id": "hold:a", "title": "Apartar Jardín Principal"},
                                 {"id": "hold:b", "title": "Apartar Gran Imperial"},
                                 {"id": "otra_fecha", "title": "Ver otra fecha"}))


def _titles(p):
    inter = p["interactive"]
    if inter["type"] == "button":
        return [b["reply"]["title"] for b in inter["action"]["buttons"]]
    return [inter["action"]["button"]] + [r["title"] for s in inter["action"]["sections"] for r in s["rows"]]


def test_ningun_boton_pasa_de_20_caracteres_y_si_no_caben_va_lista():
    p = outbound_payload(LONG)
    assert p["interactive"]["type"] == "list"
    assert all(len(t) <= 20 for t in [p["interactive"]["action"]["button"]])
    rows = [r for s in p["interactive"]["action"]["sections"] for r in s["rows"]]
    assert [r["id"] for r in rows] == ["hold:a", "hold:b", "otra_fecha"]
    assert all(len(r["title"]) <= 24 for r in rows)  # límite de Meta para filas de lista
    assert "Gran Imperial" in " ".join(r["title"] + r.get("description", "") for r in rows)  # no se corta el nombre


def test_botones_cortos_siguen_como_botones():
    p = outbound_payload(Out("¿Qué día?", ({"id": "si", "title": "Sí"}, {"id": "no", "title": "No"})))
    assert p["interactive"]["type"] == "button" and _titles(p) == ["Sí", "No"]


def test_texto_sin_botones():
    assert outbound_payload(Out("Hola")) == {"type": "text", "text": {"body": "Hola"}}
