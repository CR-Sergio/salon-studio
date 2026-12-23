"""P-38 · juntar las dos conversaciones de una persona, también a media respuesta del bot, y cambios de número."""
import json
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select, update

from app import core_client, identity, maintenance, outbound, providers, worker
from app.db import contacts, engine, messages
from tests.conftest import make_channel
from tests.test_cliente_sin_telefono import ANA, BETO, NEW, PHONE, _invited, hook, leads, people, sent  # noqa: F401

WA = "5218112345678"
MOVED = {"field": "user_id_update", "user_id_update": [{"user_id": {"previous": ANA, "current": NEW}, "timestamp": "1"}]}


@pytest.fixture
def out(monkeypatch):
    """A quién sale cada mensaje; `during` corre mientras el proveedor lo está mandando."""
    seen, real = [], providers.SimulatorProvider.send
    seen_during = {"run": None}

    def send(self, channel, to, payload):
        seen.append(to)
        run, seen_during["run"] = seen_during["run"], None
        if run:
            run()
        return real(self, channel, to, payload)

    monkeypatch.setattr(providers.SimulatorProvider, "send", send)
    return seen, seen_during


def _phones(told):
    [news] = told
    return list(news["previous_phones"])


def _mode(contact_id, mode):
    with engine.begin() as conn:
        conn.execute(update(contacts).where(contacts.c.id == contact_id).values(mode=mode))


@pytest.fixture
def told(core, monkeypatch):
    """Lo que el core-api supo de la identidad de cada contacto."""
    seen, fake = [], core_client._post

    def post(path, body):
        if path == "tools/settle-contact":
            seen.append({k: v for k, v in body["args"].items() if k != "contact_id"})
        return fake(path, body)

    monkeypatch.setattr(core_client, "_post", post)
    return seen


@pytest.mark.parametrize("writes_again", [True, False])
def test_el_core_decide_cual_de_los_dos_leads_sigue(client, queue, channel, told, leads, writes_again):  # noqa: F811
    hook(client, channel, queue, phone=WA)
    hook(client, channel, queue, user_id=ANA)
    extra = people()[None, ANA].lead_id
    hook(client, channel, phone=WA, user_id=ANA, statuses=[{"id": "wamid.X", "status": "delivered"}])
    if writes_again:
        hook(client, channel, queue, "Boda para 200 personas", phone=WA, user_id=ANA)
    worker.recover(queue)
    worker.recover(queue)
    extra_contact = told[0].pop("merged_contacts")
    assert len(extra_contact) == 1 and told == [{"merged_leads": [str(extra)]}]  # se avisa una vez, escriba o no
    assert "pending" not in people()[PHONE, ANA].state


def test_si_se_juntan_mientras_el_bot_envia_no_se_repite_la_respuesta(client, queue, channel, leads, out):  # noqa: F811
    hook(client, channel, queue, phone=WA)
    known = people()[PHONE, None]
    seen, during = out
    seen.clear()
    during["run"] = lambda: hook(client, channel, phone=WA, user_id=ANA, statuses=[{"id": "wamid.X", "status": "delivered"}])
    hook(client, channel, queue, "Boda para 200 personas", user_id=ANA)
    assert seen == [ANA] and queue.items == {}
    [one] = people().values()
    assert (one.id, one.wa_user_id, one.lead_id) == (known.id, ANA, known.lead_id)
    with engine.connect() as conn:
        assert {m.contact_id for m in conn.execute(select(messages))} == {known.id}
        assert set(conn.execute(select(messages.c.status).where(messages.c.direction == "IN")).scalars()) == {"DONE"}


def test_si_se_juntan_mientras_el_bot_decide_no_se_pierde_el_pase_a_asesor(client, queue, channel, leads, monkeypatch):  # noqa: F811
    hook(client, channel, queue, phone=WA)
    fake = core_client._post

    def post(path, body):
        if path == "tools/handoff":
            hook(client, channel, phone=WA, user_id=ANA, statuses=[{"id": "wamid.X", "status": "read"}])
        return fake(path, body)

    monkeypatch.setattr(core_client, "_post", post)
    hook(client, channel, queue, "Quiero hablar con un asesor", user_id=ANA)
    [one] = people().values()
    assert (one.phone, one.mode, one.state["greeted"]) == (PHONE, "HUMAN", True)


def test_si_el_vendedor_la_toma_mientras_el_bot_redacta_el_bot_se_calla(client, queue, channel, leads, core, monkeypatch):  # noqa: F811
    hook(client, channel, queue, phone=WA)
    contact, before, fake = people()[PHONE, None], len(sent()), core_client._post
    monkeypatch.setattr(core_client, "_post", lambda path, body: _mode(contact.id, "HUMAN") or fake(path, body))
    hook(client, channel, queue, "Boda para 200 personas", phone=WA)
    assert people()[PHONE, None].mode == "HUMAN" and len(sent()) == before


@pytest.mark.parametrize("change", [MOVED, {"system": {"type": "user_changed_user_id", "user_id": NEW, "body": f"User Ana changed from {ANA} to {NEW}"}}])
def test_tras_cambiar_de_numero_no_se_escribe_al_numero_viejo(client, queue, channel, leads, out, change):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, user_id=NEW, **change)
    hook(client, channel, queue, "Boda para 200 personas", user_id=NEW)
    outbound.run({"tenant_id": str(channel["tenant_id"]), "action": "SEND_TEXT", "text": "Soy tu asesora", "phone": PHONE})
    assert out[0] == [PHONE, NEW, NEW]
    assert set(people()) == {(PHONE, NEW)}  # el teléfono sigue diciendo de qué invitación es


@pytest.mark.parametrize("wrote_before", [False, True])
def test_sin_aviso_de_meta_tambien_se_nota_el_cambio_de_numero(client, queue, channel, leads, out, wrote_before):  # noqa: F811
    _invited(channel, wa_user_id=ANA)
    if wrote_before:
        hook(client, channel, queue, user_id=NEW)
    out[0].clear()
    hook(client, channel, queue, "Boda para 200 personas", user_id=NEW, context="wamid.INV")
    assert set(people()) == {(PHONE, NEW)} and out[0] == [NEW]


def test_quien_hereda_el_numero_viejo_no_entra_a_esa_conversacion(client, queue, channel, leads):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    ana = people()[PHONE, ANA]
    hook(client, channel, queue, user_id=NEW, **MOVED)
    hook(client, channel, queue, phone=WA, user_id=BETO, name="Beto")
    got = people()
    assert set(got) == {(None, NEW), (PHONE, BETO)} and got[None, NEW].id == ana.id != got[PHONE, BETO].id


def test_si_confirma_que_sigue_en_su_numero_se_le_vuelve_a_escribir_ahi(client, queue, channel, leads, out):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, user_id=NEW, **MOVED)
    hook(client, channel, queue, "Boda para 200 personas", phone=WA, user_id=NEW)
    assert out[0] == [PHONE, PHONE]


def test_el_aviso_de_cambio_que_llega_tarde_tambien_las_junta(client, queue, channel, leads):  # noqa: F811
    hook(client, channel, queue, user_id=ANA)
    hook(client, channel, queue, phone=WA, user_id=NEW)
    hook(client, channel, queue, user_id=NEW, **MOVED)
    assert set(people()) == {(PHONE, NEW)}


def test_un_estado_atrasado_no_retrocede_el_mensaje(client, queue, channel, leads):  # noqa: F811
    _invited(channel)
    for status in ("read", "delivered", "sent"):
        hook(client, channel, phone=WA, statuses=[{"id": "wamid.INV", "status": status}])
    assert sent()[0].status == "READ"


def test_dos_numeros_del_salon_no_mezclan_a_la_misma_persona(client, queue, channel, leads):  # noqa: F811
    _invited(channel)
    other = make_channel()
    hook(client, other, queue, user_id=ANA, context="wamid.INV")
    hook(client, channel, queue, user_id=ANA)
    with engine.connect() as conn:
        rows = conn.execute(select(contacts.c.channel_id, contacts.c.phone).where(contacts.c.wa_user_id == ANA)).all()
    assert sorted(rows, key=str) == sorted([(other["id"], None), (channel["id"], None)], key=str)


def test_citar_no_liga_si_el_mensaje_no_lo_mando_el_salon_o_ya_se_conoce_su_telefono(client, queue, channel, leads):  # noqa: F811
    _invited(channel)
    with engine.begin() as conn:
        conn.execute(update(messages).values(direction="IN"))
    hook(client, channel, queue, user_id=ANA, context="wamid.INV")
    assert (None, ANA) in people()
    with engine.begin() as conn:
        conn.execute(update(messages).where(messages.c.provider_message_id == "wamid.INV").values(direction="OUT"))
    hook(client, channel, queue, phone="5218187654321", user_id=BETO)
    hook(client, channel, queue, user_id=BETO, context="wamid.INV")  # le reenviaron la invitación de otra persona
    assert ("+528187654321", BETO) in people() and (PHONE, None) in people()


OTHER = "5218199990001"


def test_al_mostrar_su_numero_nuevo_sigue_en_su_conversacion(client, queue, channel, told, leads, out):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    ana = people()[PHONE, ANA]
    hook(client, channel, queue, user_id=NEW, **MOVED)
    hook(client, channel, queue, "Boda para 200 personas", phone=OTHER, user_id=NEW)
    [one] = people().values()
    assert (one.id, one.phone) == (ana.id, "+528199990001") and out[0][-1] == "+528199990001"
    assert _phones(told) == [PHONE]
    hook(client, channel, queue, phone=WA, user_id=BETO, name="Beto")  # otra persona hereda el número viejo
    assert people()[PHONE, BETO].id != ana.id


def test_el_invitado_que_cambia_de_numero_y_lo_muestra_sigue_siendo_invitado(client, queue, channel, told, leads):  # noqa: F811
    invited = _invited(channel)
    hook(client, channel, queue, phone=OTHER, user_id=NEW, context="wamid.INV")
    assert people()["+528199990001", NEW].id == invited and _phones(told) == [PHONE]


def test_quien_perdio_su_numero_sigue_siendo_el_invitado_y_se_borra_a_los_90_dias(client, queue, channel, leads, monkeypatch):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, user_id=NEW, **MOVED)
    hook(client, channel, queue, phone=WA, user_id=BETO, name="Beto")
    taps = []
    monkeypatch.setattr(core_client, "guests", lambda path, tenant_id, **b: taps.append(b) or httpx.Response(
        200, json={"messages": []}, request=httpx.Request("POST", "http://core/" + path)))
    hook(client, channel, queue, user_id=NEW, reply="rsvp:si:i")
    ana = people()[None, NEW]
    assert taps == [{"contact_id": str(ana.id), "tap": "rsvp:si:i"}]
    with engine.begin() as conn:
        conn.execute(update(contacts).values(lead_id=None))
    maintenance.forget(str(channel["tenant_id"]), None, datetime.now(timezone.utc), str(ana.id))
    assert set(people()) == {(PHONE, BETO)}


def test_un_estado_atrasado_no_le_quita_su_numero(client, queue, channel, leads):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, user_id=NEW, **MOVED)
    hook(client, channel, phone=WA, user_id=ANA, statuses=[{"id": "wamid.X", "status": "read"}])
    assert set(people()) == {(PHONE, NEW)}


def test_si_el_aviso_de_cambio_llega_durante_el_envio_no_se_repite(client, queue, channel, leads, out):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=NEW)
    seen, during = out
    seen.clear()
    during["run"] = lambda: hook(client, channel, user_id=NEW, **MOVED)
    hook(client, channel, queue, "Boda para 200 personas", user_id=ANA)
    assert seen == [ANA] and queue.items == {} and set(people()) == {(PHONE, NEW)}


def test_dos_numeros_del_salon_no_mezclan_contactos_que_se_juntaron(client, queue, channel, leads):  # noqa: F811
    hook(client, channel, queue, phone=WA)
    hook(client, channel, queue, user_id=ANA)
    gone = people()[None, ANA]
    hook(client, channel, queue, phone=WA, user_id=ANA)
    with engine.begin() as conn:
        assert identity.current(conn, gone).phone == PHONE
        assert identity.current(conn, SimpleNamespace(id=gone.id, channel_id=uuid.uuid4())) is None


def test_antes_de_contestar_a_quien_hereda_el_numero_el_core_ya_sabe_de_quien_era(client, queue, channel, told, leads, core):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, user_id=NEW, **MOVED)
    hook(client, channel, queue, phone=WA, user_id=BETO, name="Beto")
    [lost] = [t["lost"] for t in told]
    assert list(lost) == [PHONE] and datetime.fromisoformat(lost[PHONE]) < datetime.now(timezone.utc)
    assert "pending" not in people()[None, NEW].state


@pytest.mark.parametrize("user_id", [ANA, NEW])
def test_un_estado_atrasado_no_regresa_a_su_numero_anterior(client, queue, channel, told, leads, user_id):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    if user_id == NEW:
        hook(client, channel, queue, user_id=NEW, **MOVED)
    else:
        hook(client, channel, queue, "Boda para 200 personas", phone=OTHER, user_id=ANA)
    before = people()
    hook(client, channel, phone=WA, user_id=user_id, statuses=[{"id": "wamid.X", "status": "read"}])
    assert {k: v.state for k, v in people().items()} == {k: v.state for k, v in before.items()}


def test_dos_cambios_de_numero_antes_de_avisar_no_se_pisan(client, queue, channel, told, leads):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, phone=OTHER, user_id=ANA)
    hook(client, channel, queue, "Boda para 200 personas", phone="5218199990002", user_id=ANA)
    assert _phones(told) == [PHONE, "+528199990001"]


def test_quien_perdio_su_numero_y_muestra_el_nuevo_se_avisa_otra_vez(client, queue, channel, told, leads):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, user_id=NEW, **MOVED)
    moved = people()[PHONE, NEW].state["moved"]
    hook(client, channel, queue, phone=WA, user_id=BETO, name="Beto")
    hook(client, channel, queue, "Boda para 200 personas", phone=OTHER, user_id=NEW)
    assert told == [{"lost": {PHONE: moved}}, {"shown": ["+528199990001"]}]


def test_al_juntarse_con_su_numero_nuevo_se_avisa_el_anterior(client, queue, channel, told, leads):  # noqa: F811
    hook(client, channel, queue, phone=WA, user_id=ANA)
    hook(client, channel, queue, phone=OTHER, user_id=NEW)
    hook(client, channel, user_id=NEW, **MOVED)
    worker.recover(queue)
    [news] = told
    assert list(news["previous_phones"]) == [PHONE] and set(people()) == {("+528199990001", NEW)}


def test_a_quien_no_muestra_su_telefono_se_le_busca_por_su_contacto(client, queue, channel, leads, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(core_client, "guests", lambda path, tenant_id, **b: asked.append((path, b)) or httpx.Response(
        200, json={"guest": None}, request=httpx.Request("POST", "http://core/" + path)))
    hook(client, channel, queue, user_id=ANA)
    assert asked == [("context", {"contact_id": str(people()[None, ANA].id)})]


def test_el_borrado_incluye_a_quien_perdio_su_numero(client, queue, channel, leads, monkeypatch):  # noqa: F811
    hook(client, channel, queue, user_id=ANA)
    with engine.begin() as conn:
        conn.execute(update(contacts).values(lead_id=None))
    event = {"event_id": "e1", "tenant_id": str(channel["tenant_id"]), "cutoff": datetime.now(timezone.utc).isoformat(), "phones": [],
             "contact_ids": [str(people()[None, ANA].id)]}
    monkeypatch.setattr(core_client, "maintenance", lambda path: {"events": [event]} if path == "retention/due" else {})
    maintenance.purge()
    assert people() == {}
