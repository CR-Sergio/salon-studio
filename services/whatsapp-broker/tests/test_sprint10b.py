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


# ---------- enlace del anfitrión en la demo (solo con WHATSAPP_SIMULATOR=1) ----------
import json  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import core_client, providers  # noqa: E402
from app.db import engine, messages  # noqa: E402
from tests.test_sprint10 import _job, _say  # noqa: E402

LINK = "https://demo.example/anfitrion/acceso/AbC_12-x9"


@pytest.fixture
def raw_store(monkeypatch):
    store = providers.MemoryRawStore()
    monkeypatch.setattr(providers, "RAW_STORE", store)
    return store


def _raw(client, ids):
    body = json.dumps({"provider_message_ids": ids, "exp": int(time.time()) + 60}).encode()
    return client.post("/internal/simulator/raw", content=body, headers={"X-Signature": core_client.sign(body)})


def _send_link(client, channel, queue):
    _say(client, channel, queue, "Hola")
    from app import outbound
    out = outbound.run(_job(channel, action="SEND_TEXT", text=f"Tu acceso: {LINK}"))
    with engine.connect() as conn:
        row = conn.execute(select(messages.c.body, messages.c.provider_message_id).where(messages.c.id == uuid.UUID(out["message_id"]))).first()
    return row


def test_con_simulador_el_telefono_ve_el_enlace_completo_y_la_base_no(client, channel, queue, core, raw_store):
    row = _send_link(client, channel, queue)
    assert "•••" in json.dumps(row.body, ensure_ascii=False) and "AbC_12-x9" not in json.dumps(row.body)
    got = _raw(client, [row.provider_message_id]).json()
    assert LINK in json.dumps(got[row.provider_message_id])
    assert raw_store.ttl[f"wa:sim:raw:{row.provider_message_id}"] == providers.RAW_TTL_SECONDS


def test_sin_simulador_el_enlace_nunca_sale_completo(client, channel, queue, core, raw_store, monkeypatch):
    monkeypatch.setattr(providers, "WHATSAPP_SIMULATOR", False)
    monkeypatch.setattr("app.main.WHATSAPP_SIMULATOR", False)
    row = _send_link(client, channel, queue)
    assert raw_store.data == {}
    r = _raw(client, [row.provider_message_id])
    assert r.status_code == 404 and "AbC_12-x9" not in r.text


def test_sin_firma_no_se_lee(client, raw_store):
    assert client.post("/internal/simulator/raw", content=b'{"provider_message_ids": []}').status_code == 401
