"""P-38 · clientes que Meta entrega sin teléfono, solo con su identificador (BSUID, `from_user_id`).

Formato: developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids
"""
import json
import uuid

import httpx
import pytest
from sqlalchemy import insert, select, update

from app import core_client, identity, outbound, providers, worker
from app.db import contacts, engine, messages
from tests.conftest import make_channel, sign

ANA, BETO, PHONE = "MX.13491208655302741918", "MX.99887766554433221100", "+528112345678"


def hook(client, channel, queue=None, text="Hola", user_id=None, phone=None, reply=None, context=None, field="messages", name="Ana", system=None, **value):
    msg = {"id": f"wamid.{uuid.uuid4().hex}", "timestamp": "1", "type": "text", "text": {"body": text},
           **({"from": phone} if phone else {}), **({"from_user_id": user_id} if user_id else {}), **({"context": {"id": context}} if context else {})}
    if reply:
        msg |= {"type": "button", "button": {"payload": reply, "text": "Sí"}}
    if system:
        msg |= {"type": "system", "system": system}
    profile = {"profile": {"name": name, "username": name.lower()}, **({"wa_id": phone} if phone else {}), **({"user_id": user_id} if user_id else {})}
    value = {"metadata": {"phone_number_id": channel["phone_number_id"]}, "contacts": [profile], **(value or {"messages": [msg]})}
    raw = json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": field, "value": value}]}]}).encode()
    r = client.post("/api/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sign(channel, raw)})
    assert r.status_code == 200, r.text
    for mid in queue.pop_due() if queue else []:
        worker.process(queue, mid)


def people():
    with engine.connect() as conn:
        return {(c.phone, c.wa_user_id): c for c in conn.execute(select(contacts))}


def sent(contact_id=None):
    with engine.connect() as conn:
        q = select(messages).where(messages.c.direction == "OUT").order_by(messages.c.created_at)
        return conn.execute(q.where(messages.c.contact_id == contact_id) if contact_id else q).all()


@pytest.fixture
def leads(core, monkeypatch):
    """El core-api: un lead por teléfono o, sin él, por contacto."""
    fake, seen = core_client._post, []

    def post(path, body):
        if path == "tools/find-or-create-lead":
            seen.append({k: body.get(k) for k in ("phone", "contact_id")})
            body = {**body, "phone": body["phone"] or body["contact_id"]}
        return fake(path, body)

    monkeypatch.setattr(core_client, "_post", post)
    monkeypatch.setattr(core_client, "guests", lambda path, tenant_id, **b: httpx.Response(
        200, json={"guest": None}, request=httpx.Request("POST", "http://core/" + path)))
    return seen


def test_dos_clientes_sin_telefono_son_dos_conversaciones_y_dos_leads(client, queue, channel, leads):
    hook(client, channel, queue, "Hola, soy Ana", user_id=ANA)
    hook(client, channel, queue, "Hola, soy Beto", user_id=BETO, name="Beto")
    hook(client, channel, queue, "Boda para 200 personas", user_id=ANA)
    got = people()
    assert set(got) == {(None, ANA), (None, BETO)}
    ana, beto = got[None, ANA], got[None, BETO]
    assert (ana.name, beto.name) == ("Ana", "Beto") and ana.lead_id != beto.lead_id
    assert leads == [{"phone": None, "contact_id": str(c.id)} for c in (ana, beto, ana)]
    assert (len(sent(ana.id)), len(sent(beto.id))) == (2, 1)


def test_un_mensaje_sin_telefono_ni_identificador_se_ignora(client, queue, channel, leads):
    hook(client, channel, queue)
    assert people() == {} and sent() == []


def test_a_meta_se_le_contesta_por_recipient_sin_to(client, queue, leads, monkeypatch):
    calls = []
    monkeypatch.setitem(providers.PROVIDERS, "META_CLOUD", providers.MetaCloudProvider(httpx.Client(transport=httpx.MockTransport(
        lambda r: calls.append(json.loads(r.content)) or httpx.Response(200, json={"messages": [{"id": f"wamid.{len(calls)}"}]})))))
    meta = make_channel("META_CLOUD")
    hook(client, meta, queue, user_id=ANA)
    hook(client, meta, queue, phone=PHONE[1:], user_id=BETO)
    assert (calls[0]["recipient"], "to" in calls[0]) == (ANA, False)
    assert (calls[1]["to"], "recipient" in calls[1]) == (PHONE[1:], False)


def test_quien_ya_escribio_con_su_telefono_sigue_en_su_conversacion_al_ocultarlo(client, queue, channel, leads):
    hook(client, channel, queue, phone="5218112345678", user_id=ANA)
    hook(client, channel, queue, user_id=ANA)
    assert set(people()) == {(PHONE, ANA)}
    assert leads[1]["phone"] == PHONE


def test_el_estado_de_un_envio_liga_el_telefono_con_su_identificador(client, queue, channel, leads):
    row = _invited(channel)
    hook(client, channel, phone="5218112345678", user_id=ANA, statuses=[{"id": "wamid.INV", "status": "delivered", "recipient_id": "5218112345678"}])
    hook(client, channel, queue, user_id=ANA)
    assert people()[PHONE, ANA].id == row and leads == [{"phone": PHONE, "contact_id": None}]


def _invited(channel, phone=PHONE, **values):
    cid = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(insert(contacts).values(id=cid, tenant_id=channel["tenant_id"], channel_id=channel["id"], phone=phone, **values))
        conn.execute(insert(messages).values(id=uuid.uuid4(), tenant_id=channel["tenant_id"], channel_id=channel["id"], contact_id=cid, direction="OUT",
                                             kind="template", sender="BOT", body={}, status="SENT", provider_message_id="wamid.INV"))
    return cid


@pytest.mark.parametrize("wrote_before", [False, True])
def test_el_boton_de_la_invitacion_reconoce_al_invitado_sin_telefono(client, queue, channel, leads, monkeypatch, wrote_before):
    invited = _invited(channel)
    if wrote_before:
        hook(client, channel, queue, user_id=ANA)
    taps = []
    monkeypatch.setattr(core_client, "guests", lambda path, tenant_id, **b: taps.append((path, b)) or httpx.Response(
        200, json={"invitation_id": "i", "messages": [{"text": "¡Gracias!"}]}, request=httpx.Request("POST", "http://core/" + path)))
    hook(client, channel, queue, user_id=ANA, reply="rsvp:si:i", context="wamid.INV")
    assert taps == [("rsvp", {"phone": PHONE, "tap": "rsvp:si:i"})]
    assert [c.id for c in people().values()] == [invited]


def test_al_mostrar_su_telefono_se_juntan_sus_dos_conversaciones(client, queue, channel, leads):
    invited = _invited(channel)
    hook(client, channel, queue, user_id=ANA)
    alone = people()[None, ANA]
    with engine.begin() as conn:
        conn.execute(update(contacts).where(contacts.c.id == alone.id).values(mode="HUMAN"))
    hook(client, channel, queue, phone="5218112345678", user_id=ANA)
    [one] = people().values()
    assert (one.id, one.phone, one.wa_user_id, one.mode, one.lead_id) == (invited, PHONE, ANA, "HUMAN", alone.lead_id)
    assert one.state["greeted"] is True
    with engine.connect() as conn:
        assert set(conn.execute(select(messages.c.contact_id)).scalars()) == {invited}


def test_si_no_habia_otra_conversacion_solo_se_completa_el_telefono(client, queue, channel, leads):
    hook(client, channel, queue, user_id=ANA)
    before = people()[None, ANA]
    hook(client, channel, queue, phone="5218112345678", user_id=ANA)
    assert people()[PHONE, ANA].id == before.id


def test_quien_cambia_de_numero_sigue_en_su_conversacion(client, queue, channel, leads):
    hook(client, channel, queue, phone="5218112345678", user_id=ANA)
    hook(client, channel, queue, phone="5218187654321", user_id=ANA)
    [one] = people().values()
    assert (one.phone, one.wa_user_id) == ("+528187654321", ANA)


NEW = "MX.55555555555555555555"


@pytest.mark.parametrize("change", [
    {"field": "user_id_update", "user_id_update": [{"user_id": {"previous": ANA, "current": NEW}, "timestamp": "1"}]},
    {"system": {"type": "user_changed_user_id", "user_id": NEW, "body": f"User Ana changed from {ANA} to {NEW}"}},
])
@pytest.mark.parametrize("wrote_with_new", [False, True])
def test_si_meta_cambia_el_identificador_la_conversacion_sigue(client, queue, channel, leads, change, wrote_with_new):
    hook(client, channel, queue, user_id=ANA)
    before = people()[None, ANA]
    if wrote_with_new:
        hook(client, channel, queue, user_id=NEW)
    answered = len(sent())
    hook(client, channel, queue, user_id=NEW, **change)
    [after] = people().values()
    assert (after.id, after.wa_user_id) == (before.id, NEW)
    assert len(sent()) == answered  # el aviso de Meta no lo escribió el cliente


def test_el_portal_le_escribe_por_su_contacto(client, queue, channel, leads):
    hook(client, channel, queue, user_id=ANA)
    ana = people()[None, ANA]
    job = {"tenant_id": str(channel["tenant_id"]), "action": "SEND_TEXT", "text": "Soy tu asesora", "agent_user_id": str(uuid.uuid4())}
    assert outbound.run({**job, "contact_id": str(ana.id)})["ok"]
    assert sent(ana.id)[-1].body["text"]["body"] == "Soy tu asesora"
    other = make_channel()
    for who in ({}, {"phone": None}, {"contact_id": str(uuid.uuid4())}):
        with pytest.raises(outbound.HTTPException) as e:
            outbound.run({**job, **who})
        assert e.value.detail["code"] == "NO_PHONE"
    with pytest.raises(outbound.HTTPException):  # el contacto es de otro salón
        outbound.run({**job, "tenant_id": str(other["tenant_id"]), "contact_id": str(ana.id)})


def test_el_limite_por_minuto_es_de_cada_cliente(client, channel, leads, monkeypatch):
    monkeypatch.setattr("app.webhook.CONTACT_MESSAGES_PER_MINUTE", 2)
    for _ in range(3):
        hook(client, channel, user_id=f"{ANA}7")
    hook(client, channel, user_id=f"{BETO}7")
    with engine.connect() as conn:
        assert len(conn.execute(select(messages.c.id)).all()) == 3


def test_address_nombra_al_contacto_ante_el_core_api(client, queue, channel, leads):
    hook(client, channel, user_id=ANA)
    ana = people()[None, ANA]
    assert identity.address(ana) == {"contact_id": str(ana.id)}
