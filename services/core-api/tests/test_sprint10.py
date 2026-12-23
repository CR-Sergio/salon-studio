"""Sprint 10 en el core-api (PLAN_FASE3 §3, §6, §10): herramientas del bot (C01/C01b), B04 con enlace firmado,
acceso del anfitrión al pasar a WON (P-43), envíos del portal (A05/A06), conversación de A03 y PDF interno."""
import json
from pathlib import Path
import time
import uuid
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import ai, modules, proposals
from app.clock import now_utc
from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import DateHold, HoldStatus, HostInvite, Lead, LeadStage, Quotation, Tenant, User, UserRole, WaContact, WaMessage
from app.routers import whatsapp, whatsapp_portal
from app.security import verify_password

PHONE = "+528112345678"
DAY = (today_in(DEFAULT_TIMEZONE) + timedelta(days=200)).isoformat()


def tool(client, name, tenant_id, phone=None, **args):
    raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(tenant_id), "phone": phone, "args": args}).encode()
    return client.post(f"/api/v1/internal/whatsapp/tools/{name}", content=raw, headers={"X-Signature": ai.sign(raw)})


@pytest.fixture
def env(client, make_user, db, monkeypatch):
    """Salón con ADMIN, un recinto de 300, dos sillas en el catálogo y el broker reemplazado por una lista de trabajos."""
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    monkeypatch.setattr(whatsapp, "WHATSAPP_SIMULATOR", True)
    admin, h = make_user(role=UserRole.ADMIN)
    tid = admin.tenant_id
    loc = client.post("/api/v1/locations", json={"name": "Salón Gran Imperial", "banquet_capacity": 300}, headers=h).json()
    items = [client.post("/api/v1/catalog/items", json={"sku": sku, "category": "SILLERIA_MOBILIARIO", "item_name": name, "unit_price": price,
                                                        "charge_unit": "POR_PERSONA"}, headers=h).json()
             for sku, name, price in (("TIF", "Silla Tiffany Dorada", "85"), ("CRO", "Silla Crossback Madera", "95"))]
    jobs = []

    def broker(path, payload, timeout=30):
        jobs.append(payload)
        return httpx.Response(200, json={"ok": True, "message_id": str(uuid.uuid4())}, request=httpx.Request("POST", "http://broker" + path))

    monkeypatch.setattr(whatsapp_portal, "_signed_post", broker)
    return {"tid": tid, "h": h, "user": admin, "loc": loc, "jobs": jobs, "items": items}


def _c01(client, env) -> dict:
    tid = env["tid"]
    first = tool(client, "find-or-create-lead", tid, PHONE, first_name="Ana", event_type="BODA", guest_count=250).json()
    assert first["stage"] == "NEW" and first["missing"] == ["fecha", "presupuesto"]
    lead = tool(client, "find-or-create-lead", tid, PHONE, tentative_date=DAY, budget=400000).json()
    assert lead["lead_id"] == first["lead_id"] and lead["stage"] == "QUALIFIED" and lead["missing"] == []
    return lead


def _activity(client, env, lead_id) -> list[str]:
    return [a["description"] for a in client.get(f"/api/v1/crm/leads/{lead_id}/activity", headers=env["h"]).json()]


# ---------- herramientas del bot (C01/C01b) ----------
def test_c01_lead_calificado_disponibilidad_y_apartado_de_48_h(client, env, db):
    lead = _c01(client, env)
    avail = tool(client, "check-availability", env["tid"], date=DAY, guest_count=250, lead_id=lead["lead_id"]).json()
    assert [f["name"] for f in avail["free"]] == ["Salón Gran Imperial"]
    held = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"]).json()
    assert held["location"] == "Salón Gran Imperial" and held["stage"] == "QUALIFIED"
    hold = db.scalar(select(DateHold).where(DateHold.lead_id == uuid.UUID(lead["lead_id"])))
    assert hold.status == HoldStatus.ACTIVE and timedelta(hours=47) < hold.expires_at - hold.created_at <= timedelta(hours=48, minutes=1)
    q = db.get(Quotation, uuid.UUID(held["quotation_id"]))
    assert (q.event_date.isoformat(), str(q.location_id), q.guest_count) == (DAY, env["loc"]["id"], 250)
    assert any(a.startswith("Bot de WhatsApp: Apartó el ") for a in _activity(client, env, lead["lead_id"]))
    # otro lead ya no ve libre esa fecha y recibe fechas cercanas
    other = tool(client, "find-or-create-lead", env["tid"], "+528119998877", first_name="Luis").json()
    busy = tool(client, "check-availability", env["tid"], date=DAY, guest_count=250, lead_id=other["lead_id"]).json()
    assert busy["free"] == [] and len(busy["alternatives"]) == 3 and DAY not in busy["alternatives"]


def test_aforo_mayor_al_recinto_no_lo_ofrece(client, env):
    assert tool(client, "check-availability", env["tid"], date=DAY, guest_count=400).json()["free"] == []


def test_lead_por_telefono_y_aislado_por_tenant(client, env, make_user):
    a = tool(client, "find-or-create-lead", env["tid"], "5218112345678").json()
    assert tool(client, "find-or-create-lead", env["tid"], PHONE).json()["lead_id"] == a["lead_id"]  # mismo E.164
    other, _ = make_user(role=UserRole.ADMIN)
    assert tool(client, "find-or-create-lead", other.tenant_id, PHONE).json()["lead_id"] != a["lead_id"]
    assert tool(client, "hold-date", other.tenant_id, lead_id=a["lead_id"], date=DAY, location_id=env["loc"]["id"]).status_code == 404
    assert tool(client, "find-or-create-lead", env["tid"], "123").status_code == 422


def test_dato_raro_se_ignora(client, env):
    lead = tool(client, "find-or-create-lead", env["tid"], PHONE, tentative_date="2001-01-01", guest_count=999999, budget=-5).json()
    assert lead["tentative_date"] is None and lead["guest_count"] is None and lead["budget"] is None


def test_estimado_sale_del_motor_y_no_guarda_nada(client, env, db):
    r = tool(client, "estimate-quote", env["tid"], guest_count=250, date=DAY, text="¿Cuánto cuesta la silla tiffany?").json()
    assert r["ok"] and [i["name"] for i in r["items"]] == ["Silla Tiffany Dorada"]
    assert Decimal(r["subtotal"]) == Decimal("21250") and Decimal(r["total"]) == Decimal("24650")  # 250 × 85 + IVA 16 %
    assert Decimal(r["deposit"]) == (Decimal(r["total"]) * Decimal(r["deposit_percentage"]) / 100).quantize(Decimal("0.01"))
    assert not tool(client, "estimate-quote", env["tid"], guest_count=250, text="¿cuánto cuesta una silla?").json()["ok"]  # ambigua
    assert db.scalar(select(Quotation.id)) is None


def test_cita_pasa_a_appointment(client, env):
    lead = _c01(client, env)
    when = (today_in(DEFAULT_TIMEZONE) + timedelta(days=3)).isoformat() + "T17:00:00-06:00"
    assert tool(client, "book-appointment", env["tid"], lead_id=lead["lead_id"], when=when).json()["stage"] == "APPOINTMENT"
    assert tool(client, "book-appointment", env["tid"], lead_id=lead["lead_id"], when="2020-01-01T10:00:00-06:00").status_code == 422


def test_handoff_queda_en_la_bitacora(client, env):
    lead = _c01(client, env)
    assert tool(client, "handoff", env["tid"], lead_id=lead["lead_id"], reason="pidió a una persona").json()["ok"]
    assert any("pidió a una persona" in a for a in _activity(client, env, lead["lead_id"]))


def test_herramientas_exigen_firma(client, env):
    raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(env["tid"]), "phone": PHONE, "args": {}}).encode()
    assert client.post("/api/v1/internal/whatsapp/tools/find-or-create-lead", content=raw, headers={"X-Signature": "0" * 64}).status_code == 401


# ---------- A06 → WhatsApp → B04 → anticipo → WON → HOST ----------
def _sent_quotation(client, env) -> tuple[dict, dict]:
    lead = _c01(client, env)
    held = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"]).json()
    qid, h = held["quotation_id"], env["h"]
    client.post(f"/api/v1/quotations/{qid}/items", json={"catalog_item_id": env["items"][0]["id"], "quantity": "250"}, headers=h)
    q = client.post(f"/api/v1/quotations/{qid}/send", headers=h).json()
    assert q["status"] == "SENT", q
    return lead, q


def test_a06_manda_el_pdf_con_el_enlace_de_b04_y_el_bot_lo_reusa(client, env):
    lead, q = _sent_quotation(client, env)
    assert client.post(f"/api/v1/whatsapp/quotations/{q['id']}/send", headers=env["h"]).status_code == 200
    job = env["jobs"][-1]
    assert job["action"] == "SEND_DOCUMENT" and job["phone"] == PHONE and job["filename"].endswith(".pdf")
    assert proposals.verify(job["caption"].split("/propuesta/")[1]) == uuid.UUID(q["id"])
    sent = tool(client, "send-quotation", env["tid"], lead_id=lead["lead_id"]).json()
    assert sent["ok"] and sent["folio"] == q["quote_number"] and "/propuesta/" in sent["proposal_url"]


def test_a06_borrador_no_se_manda(client, env):
    lead = _c01(client, env)
    q = client.post("/api/v1/quotations", json={"lead_id": lead["lead_id"]}, headers=env["h"]).json()
    assert client.post(f"/api/v1/whatsapp/quotations/{q['id']}/send", headers=env["h"]).status_code == 409
    assert not tool(client, "send-quotation", env["tid"], lead_id=lead["lead_id"]).json()["ok"]


def test_b04_ver_y_aceptar_en_linea_con_apartado(client, env):
    _, q = _sent_quotation(client, env)
    token = proposals.sign(uuid.UUID(q["id"]))
    page = client.get(f"/api/v1/public/proposals/{token}").json()
    assert page["folio"] == q["quote_number"] and page["status"] == "SENT" and page["location"] == "Salón Gran Imperial"
    assert page["payment"]["provider"] == "MANUAL" and page["items"][0]["name"] == "Silla Tiffany Dorada"
    assert PHONE not in json.dumps(page)  # el enlace puede reenviarse: sin teléfono ni correo del cliente
    assert client.post(f"/api/v1/public/proposals/{token}/accept", json={"accept_terms": False}).status_code == 422
    done = client.post(f"/api/v1/public/proposals/{token}/accept", json={"accept_terms": True}).json()
    assert done["status"] == "ACCEPTED" and done["accepted_at"] and done["hold_expires_at"]
    again = client.post(f"/api/v1/public/proposals/{token}/accept", json={"accept_terms": True})
    assert again.status_code == 200 and again.json()["status"] == "ACCEPTED"  # doble clic: no falla


def test_b04_enlace_alterado_vencido_o_de_borrador(client, env):
    _, q = _sent_quotation(client, env)
    good = proposals.sign(uuid.UUID(q["id"]))
    assert client.get(f"/api/v1/public/proposals/{good[:-1]}{'0' if good[-1] != '0' else '1'}").status_code == 404
    old = proposals.sign(uuid.UUID(q["id"]), now=time.time() - (proposals.TOKEN_DAYS + 1) * 86400)
    assert client.get(f"/api/v1/public/proposals/{old}").status_code == 404
    assert client.get("/api/v1/public/proposals/basura").status_code == 404
    draft = client.post("/api/v1/quotations", json={"lead_id": q["lead_id"]}, headers=env["h"]).json()
    assert client.get(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(draft['id']))}").status_code == 404


def test_anticipo_pasa_a_won_crea_el_host_y_le_manda_su_acceso(client, env, db):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True})
    deposit = q["breakdown"]["payments"][0]["amount"]
    r = client.post(f"/api/v1/quotations/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": deposit}, headers=env["h"])
    assert r.status_code == 201 and r.json()["event_id"]
    assert db.get(Lead, uuid.UUID(lead["lead_id"])).stage == LeadStage.WON
    host = db.scalar(select(User).where(User.tenant_id == env["tid"], User.role == UserRole.HOST))
    assert host and host.email.endswith("@pendiente.salon-studio.example")
    job = env["jobs"][-1]
    assert job["action"] == "SEND_TEXT" and job["template"] == "acceso_anfitrion" and "/anfitrion/acceso/" in job["text"]
    token = job["text"].split("/anfitrion/acceso/")[1]
    assert db.scalar(select(HostInvite.token_hash)) != token  # en la base solo el SHA-256

    info = client.get(f"/api/v1/public/host-invites/{token}").json()
    assert info["needs_email"] and info["name"] == "Ana"
    assert client.post(f"/api/v1/public/host-invites/{token}", json={"password": "contraseña-larga"}).status_code == 422
    assert client.post(f"/api/v1/public/host-invites/{token}", json={"email": "ana@correo.example", "password": "corta"}).status_code == 422
    ok = client.post(f"/api/v1/public/host-invites/{token}", json={"email": "ana@correo.example", "password": "contraseña-larga"})
    assert ok.status_code == 200
    db.expire_all()
    host = db.get(User, host.id)
    assert host.email == "ana@correo.example" and verify_password("contraseña-larga", host.password_hash)
    assert client.get(f"/api/v1/public/host-invites/{token}").status_code == 404  # un solo uso
    assert client.post("/api/v1/auth/login", json={"email": "ana@correo.example", "password": "contraseña-larga"}).status_code == 200


def test_si_el_broker_no_responde_el_pago_igual_se_registra(client, env, monkeypatch):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/quotations/{q['id']}/accept", headers=env["h"])

    def down(path, payload, timeout=30):
        raise HTTPException(503, "El broker de WhatsApp no responde")

    monkeypatch.setattr(whatsapp_portal, "_signed_post", down)
    deposit = q["breakdown"]["payments"][0]["amount"]
    assert client.post(f"/api/v1/quotations/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": deposit}, headers=env["h"]).status_code == 201
    assert any("No se pudo mandar el acceso del anfitrión" in a for a in _activity(client, env, lead["lead_id"]))


# ---------- A05, A03 y PDF interno ----------
def test_a05_render_inexistente(client, env):
    lead = _c01(client, env)
    r = client.post(f"/api/v1/whatsapp/renders/{uuid.uuid4()}/send", json={"lead_id": lead["lead_id"]}, headers=env["h"])
    assert r.status_code == 404 and env["jobs"] == []


def _ready_render(db, env) -> str:
    from app.models import AIRenderCache
    r = AIRenderCache(selected_items_json={}, rendered_image_url="s3://salon-fotos/renders/listo.jpg", tenant_id=env["tid"], cache_key="k",
                      lighting_preset="WARM", status="DONE")
    db.add(r)
    db.commit()
    return str(r.id)


def test_a05_manda_el_render_listo_como_imagen(client, env, db):
    """PLAN §10 Sprint 10 (S10-5a): el render sale como imagen, con la leyenda de IA, al teléfono del lead y queda en la bitácora."""
    lead = _c01(client, env)
    r = client.post(f"/api/v1/whatsapp/renders/{_ready_render(db, env)}/send", json={"lead_id": lead["lead_id"]}, headers=env["h"])
    assert r.status_code == 200
    job = env["jobs"][-1]
    assert (job["action"], job["phone"], job["caption"]) == ("SEND_IMAGE", PHONE, whatsapp_portal.AI_CAPTION)
    assert job["url"] == "https://public.s3/get/renders/listo.jpg"  # firmada para el público (storage falso de conftest), no s3://
    assert "Mandó un render de ambientación por WhatsApp" in _activity(client, env, lead["lead_id"])


@pytest.mark.parametrize("status_code, code", [(429, "QUOTA_EXCEEDED"), (409, "WINDOW_CLOSED")])
def test_portal_relaya_el_rechazo_del_broker(client, env, db, monkeypatch, status_code, code):
    """PLAN §2 (S9-4c, S9-3): el 429 QUOTA_EXCEEDED y el 409 WINDOW_CLOSED del broker llegan igual al portal desde A03, A05 y A06."""
    lead, q = _sent_quotation(client, env)
    base = f"/api/v1/whatsapp/leads/{lead['lead_id']}/conversation"
    _conversation(db, env, lead["lead_id"])
    client.post(f"{base}/mode", json={"mode": "HUMAN"}, headers=env["h"])
    render = _ready_render(db, env)
    detail = {"code": code, "message": "rechazado por el broker"}
    monkeypatch.setattr(whatsapp_portal, "_signed_post", lambda path, payload, timeout=30: httpx.Response(
        status_code, json={"detail": detail}, request=httpx.Request("POST", "http://broker" + path)))
    sends = [client.post(f"{base}/messages", json={"text": "Hola"}, headers=env["h"]),
             client.post(f"/api/v1/whatsapp/renders/{render}/send", json={"lead_id": lead["lead_id"]}, headers=env["h"]),
             client.post(f"/api/v1/whatsapp/quotations/{q['id']}/send", headers=env["h"])]
    assert [(r.status_code, r.json()["detail"]["code"]) for r in sends] == [(status_code, code)] * 3


def _conversation(db, env, lead_id) -> WaContact:
    channel = whatsapp.simulator_channel(db, env["tid"])
    contact = WaContact(tenant_id=env["tid"], channel_id=channel.id, phone=PHONE, lead_id=uuid.UUID(lead_id), last_inbound_at=now_utc())
    db.add(contact)
    db.flush()
    db.add(WaMessage(tenant_id=env["tid"], channel_id=channel.id, contact_id=contact.id, direction="IN", sender="CONTACT", kind="text",
                     body={"text": "Hola"}, status="DONE"))
    db.commit()
    return contact


def test_a03_tomar_escribir_y_devolver_al_bot(client, env, db):
    lead = _c01(client, env)
    base = f"/api/v1/whatsapp/leads/{lead['lead_id']}/conversation"
    assert client.get(base, headers=env["h"]).json() == {"mode": None, "messages": []}
    contact = _conversation(db, env, lead["lead_id"])
    conv = client.get(base, headers=env["h"]).json()
    assert conv["mode"] == "BOT" and [m["body"]["text"] for m in conv["messages"]] == ["Hola"]
    assert client.post(f"{base}/messages", json={"text": "Hola, soy tu asesora"}, headers=env["h"]).status_code == 409  # sin tomarla
    assert client.post(f"{base}/mode", json={"mode": "HUMAN"}, headers=env["h"]).json() == {"mode": "HUMAN"}
    assert client.post(f"{base}/messages", json={"text": "Hola, soy tu asesora"}, headers=env["h"]).status_code == 200
    job = env["jobs"][-1]
    assert (job["action"], job["text"], job["phone"]) == ("SEND_TEXT", "Hola, soy tu asesora", PHONE)
    assert job["agent_user_id"] == str(env["user"].id)  # el broker lo guarda como sender=AGENT
    # A03 pinta cliente, bot y vendedor (con su nombre) distinto
    db.add_all([WaMessage(tenant_id=env["tid"], channel_id=contact.channel_id, contact_id=contact.id, direction="OUT", sender=s,
                          agent_user_id=env["user"].id if s == "AGENT" else None, kind="text", body={"text": t}, status="SENT",
                          created_at=now_utc() + timedelta(seconds=n))  # una transacción = mismo now(); el orden lo da la hora
                for n, (s, t) in enumerate((("BOT", "Soy el asistente"), ("AGENT", "Hola, soy tu asesora")), 1)])
    db.commit()
    msgs = client.get(base, headers=env["h"]).json()["messages"]
    assert [(m["sender"], m["agent_name"]) for m in msgs] == [("CONTACT", None), ("BOT", None), ("AGENT", env["user"].full_name)]
    assert client.post(f"{base}/mode", json={"mode": "ROBOT"}, headers=env["h"]).status_code == 422
    client.post(f"{base}/mode", json={"mode": "BOT"}, headers=env["h"])
    db.expire_all()
    assert db.get(WaContact, contact.id).mode == "BOT"


def test_a03_conversacion_de_otro_tenant_no_se_ve(client, env, db, make_user):
    lead = _c01(client, env)
    _conversation(db, env, lead["lead_id"])
    _, h_other = make_user(role=UserRole.ADMIN)
    assert client.get(f"/api/v1/whatsapp/leads/{lead['lead_id']}/conversation", headers=h_other).status_code == 404


def test_pdf_interno_solo_con_firma_y_del_mismo_tenant(client, env, make_user):
    _, q = _sent_quotation(client, env)

    def pdf(tid):
        raw = json.dumps({"exp": int(time.time()) + 60, "tenant_id": str(tid), "quotation_id": q["id"]}).encode()
        return client.post("/api/v1/internal/whatsapp/quotation-pdf", content=raw, headers={"X-Signature": ai.sign(raw)})

    r = pdf(env["tid"])
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    other, _ = make_user()
    assert pdf(other.tenant_id).status_code == 404
    assert client.post("/api/v1/internal/whatsapp/quotation-pdf", content=b"{}", headers={"X-Signature": "0" * 64}).status_code == 401


# ---------- P-40: modelo de lenguaje desde "Procesamiento IA" ----------
def test_elegir_el_modelo_del_bot_en_procesamiento_ia(client, db, monkeypatch):
    from app import ai as ai_mod
    from app.security import create_token, hash_password
    u = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER,
             password_hash=hash_password("x" * 10), totp_enabled=True)
    db.add(u)
    db.commit()
    h = {"Authorization": f"Bearer {create_token(u, mfa=True)}"}
    seen = []

    def broker(path, payload, timeout=30):
        seen.append((path, payload))
        return httpx.Response(200, json={"ok": True, "detail": "modelo-nube (CLOUD) respondió en 900 ms"}, request=httpx.Request("POST", "http://b"))

    monkeypatch.setattr(whatsapp, "_signed_post", broker)
    base = "/api/v1/platform/ai/llm"
    assert client.get("/api/v1/platform/ai", headers=h).json()["llm"]["provider"] == "LOCAL"
    assert client.put(f"{base}/active", json={"provider": "CLOUD"}, headers=h).status_code == 409  # sin prueba
    assert client.post(f"{base}/test", json={"provider": "CLOUD"}, headers=h).status_code == 422  # sin conexión
    assert client.put(f"{base}/cloud", json={"url": "http://interno:8080", "model": "m", "api_key": "x" * 24}, headers=h).status_code == 422
    out = client.put(f"{base}/cloud", json={"url": "https://nube.example/v1", "model": "modelo-nube", "api_key": "sk-secreta-0123456789abcd"},
                     headers=h).json()
    assert out["credentials_hint"] == "llave …abcd" and "sk-secreta" not in json.dumps(out)
    assert client.post(f"{base}/test", json={"provider": "CLOUD"}, headers=h).json()["ok"] and seen[-1] == ("/internal/llm/test", {"provider": "CLOUD"})
    assert client.put(f"{base}/active", json={"provider": "CLOUD"}, headers=h).json()["provider"] == "CLOUD"
    # el broker lo lee por la ruta interna, con la llave cifrada
    raw = json.dumps({"exp": int(time.time()) + 60}).encode()
    cfg = client.post("/api/v1/internal/whatsapp/llm", content=raw, headers={"X-Signature": ai.sign(raw)}).json()
    assert cfg["provider"] == "CLOUD" and "sk-secreta" not in json.dumps(cfg)
    assert ai_mod.decrypt(cfg["credentials_encrypted"]) == {"api_key": "sk-secreta-0123456789abcd"}
    # una conexión nueva sin probar regresa el bot a LOCAL
    client.put(f"{base}/cloud", json={"url": "https://otra.example/v1", "model": "otro", "api_key": "sk-otra-0123456789abcdef"}, headers=h)
    assert client.get("/api/v1/platform/ai", headers=h).json()["llm"]["provider"] == "LOCAL"
    assert client.put(f"{base}/active", json={"provider": "LOCAL"}).status_code == 401  # solo el dueño de la plataforma


def test_reenviar_acceso_del_anfitrion_solo_admin_invalida_el_anterior(client, env, db, make_user, monkeypatch):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/quotations/{q['id']}/accept", headers=env["h"])
    url = f"/api/v1/leads/{lead['lead_id']}/host-access/resend"
    _, h_sales = make_user(role=UserRole.SALES, tenant=db.get(Tenant, env["tid"]))
    assert client.post(url, headers=env["h"]).status_code == 409  # aún no es WON
    client.post(f"/api/v1/quotations/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": q["breakdown"]["payments"][0]["amount"]},
                headers=env["h"])
    first = env["jobs"][-1]["text"].split("/anfitrion/acceso/")[1]
    assert client.post(url, headers=h_sales).status_code == 403
    r = client.post(url, headers=env["h"]).json()
    assert r == {"sent": True, "url": None}
    second = env["jobs"][-1]["text"].split("/anfitrion/acceso/")[1]
    assert second != first and client.get(f"/api/v1/public/host-invites/{first}").status_code == 404
    assert client.get(f"/api/v1/public/host-invites/{second}").status_code == 200

    def down(path, payload, timeout=30):
        raise HTTPException(503, "El broker de WhatsApp no responde")

    monkeypatch.setattr(whatsapp_portal, "_signed_post", down)
    r = client.post(url, headers=env["h"]).json()  # si no sale por WhatsApp, el ADMIN lo copia
    assert r["sent"] is False and "/anfitrion/acceso/" in r["url"]
    assert client.get(f"/api/v1/public/host-invites/{second}").status_code == 404
    assert client.get(f"/api/v1/public/host-invites/{r['url'].split('/anfitrion/acceso/')[1]}").status_code == 200


def _host_token(client, env) -> str:
    _, q = _sent_quotation(client, env)
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True})
    deposit = q["breakdown"]["payments"][0]["amount"]
    client.post(f"/api/v1/quotations/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": deposit}, headers=env["h"])
    return env["jobs"][-1]["text"].split("/anfitrion/acceso/")[1]


def test_enlace_del_anfitrion_dos_usos_seguidos_el_segundo_falla(client, env):
    url = f"/api/v1/public/host-invites/{_host_token(client, env)}"
    body = {"email": "ana@correo.example", "password": "contraseña-larga"}
    assert client.post(url, json=body).status_code == 200
    assert client.post(url, json={**body, "password": "otra-contraseña"}).status_code == 404


def test_enlace_del_anfitrion_dos_usos_al_mismo_tiempo_solo_uno_gana(client, env):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    url = f"/api/v1/public/host-invites/{_host_token(client, env)}"
    start = Barrier(2)

    def use(i: int) -> int:
        start.wait()  # cada petición abre su propia sesión de la base: el FOR UPDATE las serializa
        return client.post(url, json={"email": f"ana{i}@correo.example", "password": f"contraseña-larga-{i}"}).status_code

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(use, range(2)))
    assert codes == [200, 404]


def test_reenviar_acceso_no_toma_al_anfitrion_de_otro_lead_por_correo(client, env, db, make_user):
    otro, _ = make_user(role=UserRole.HOST, tenant=db.get(Tenant, env["tid"]))
    lead, q = _sent_quotation(client, env)
    client.patch(f"/api/v1/crm/leads/{lead['lead_id']}", json={"email": otro.email}, headers=env["h"])
    db.query(Lead).filter(Lead.id == uuid.UUID(lead["lead_id"])).update({"email": otro.email, "stage": LeadStage.WON})
    db.commit()
    r = client.post(f"/api/v1/leads/{lead['lead_id']}/host-access/resend", headers=env["h"])
    assert r.status_code == 404 and not any(j.get("template") == "acceso_anfitrion" for j in env["jobs"])


def test_reenviar_acceso_no_sirve_si_el_anfitrion_ya_activo_su_cuenta(client, env):
    lead, q = _sent_quotation(client, env)
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True})
    client.post(f"/api/v1/quotations/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": q["breakdown"]["payments"][0]["amount"]},
                headers=env["h"])
    token = env["jobs"][-1]["text"].split("/anfitrion/acceso/")[1]
    client.post(f"/api/v1/public/host-invites/{token}", json={"email": "ana@correo.example", "password": "contraseña-larga"})
    assert client.post(f"/api/v1/leads/{lead['lead_id']}/host-access/resend", headers=env["h"]).status_code == 409


def test_a03_igualar_el_telefono_no_abre_la_conversacion_de_otro_lead(client, env, db):
    _conversation(db, env, _c01(client, env)["lead_id"])
    otro = Lead(tenant_id=env["tid"], first_name="Otro", phone=PHONE)  # un SALES copia el teléfono en otro lead
    db.add(otro)
    db.commit()
    base = f"/api/v1/whatsapp/leads/{otro.id}/conversation"
    assert client.get(base, headers=env["h"]).json() == {"mode": None, "messages": []}
    assert client.post(f"{base}/mode", json={"mode": "HUMAN"}, headers=env["h"]).status_code == 404


# ---------- S10-2b: las 30 preguntas de precio contra el motor real ----------
# Las mismas 30 de services/whatsapp-broker/tests/test_sprint10.py::PRECIO. Lo que regresa la ruta real queda en
# ESTIMADOS, que el broker reproduce: así cada cifra que el bot escribe se compara con lo que dio pricing.py.
ESTIMADOS = Path(__file__).resolve().parents[2] / "whatsapp-broker" / "tests" / "estimados_motor.json"
PRECIO = ([f"¿Cuánto cuesta {x}?" for x in ("la silla Tiffany", "la renta", "el menú", "la barra libre", "el valet", "la pista",
                                             "el techo de luces", "el centro de mesa", "la hora extra", "el plato base")]
          + [f"¿Precio de {x}?" for x in ("las sillas tiffany", "la mantelería", "las copas", "el coordinador", "el desalojo tardío")]
          + [f"¿Cuánto me sale {x}?" for x in ("una boda", "con sillas tiffany", "todo", "la recepción", "un evento así")]
          + [f"Mi presupuesto es de {n} mil, ¿me alcanza?" for n in (300, 350, 400, 450, 500)]
          + [f"¿Tienen descuentos {x}?" for x in ("por volumen", "en viernes", "para 300", "en temporada baja", "por pago anticipado")])
CATALOGO = [("MEN", "BANQUETE", "Menú de Tres Tiempos", "650", "POR_PERSONA"), ("BAR", "BEBIDAS", "Barra Libre Nacional", "180", "POR_PERSONA"),
            ("MAN", "MANTELERIA_TEXTILES", "Mantelería de Lino", "120", "POR_MESA"), ("COP", "VAJILLA_CRISTALERIA", "Copas de Cristal", "15", "POR_PIEZA"),
            ("CEN", "DISENO_FLORAL", "Centro de Mesa Floral", "650", "POR_MESA"), ("PIS", "PISTA_ESCENARIO", "Pista de Baile Iluminada", "8500", "POR_EVENTO"),
            ("VAL", "LOGISTICA_PERSONAL", "Servicio de Valet", "4500", "POR_SERVICIO"), ("HEX", "RENTA_RECINTO", "Hora Extra de Salón", "3500", "POR_HORA"),
            ("COR", "LOGISTICA_PERSONAL", "Coordinador de Evento", "5000", "POR_SERVICIO")]
PER_GUEST, PER_TABLE = {"POR_PERSONA", "POR_PIEZA"}, {"POR_MESA"}


def test_30_preguntas_de_precio_salen_del_motor(client, env, db):
    """PLAN §10 Sprint 10: ninguna cifra deja de cuadrar con el motor. Cada línea es cantidad × precio del catálogo
    (P-21: persona o pieza = invitados, mesa = 1 por cada 10) y el total y el anticipo son los de pricing.calculate."""
    import os
    from app import clock
    from app.pricing import Line, calculate
    from app.routers.business_rules import get_rules
    for sku, cat, name, price, unit in CATALOGO:
        assert client.post("/api/v1/catalog/items", json={"sku": sku, "category": cat, "item_name": name, "unit_price": price, "charge_unit": unit},
                           headers=env["h"]).status_code == 201
    catalog = {name: (cat, Decimal(price), unit) for _, cat, name, price, unit in CATALOGO + [
        ("TIF", "SILLERIA_MOBILIARIO", "Silla Tiffany Dorada", "85", "POR_PERSONA"), ("CRO", "SILLERIA_MOBILIARIO", "Silla Crossback Madera", "95", "POR_PERSONA")]}
    got = []
    for q in PRECIO:
        r = tool(client, "estimate-quote", env["tid"], guest_count=250, text=q).json()
        got.append({"question": q, "guest_count": 250, "estimate": r})
        if not r["ok"]:
            continue
        lines = []
        for item in r["items"]:
            cat, price, unit = catalog[item["name"]]
            qty = Decimal(250) if unit in PER_GUEST else Decimal(25) if unit in PER_TABLE else Decimal(1)
            assert (Decimal(item["quantity"]), Decimal(item["total"])) == (qty, qty * price), (q, item)
            lines.append(Line(cat, qty, price))
        expected = calculate(lines, get_rules(db, env["tid"]), 250, None, None, today=clock.tenant_today(db, env["tid"]))
        assert (Decimal(r["subtotal"]), Decimal(r["total"]), Decimal(r["deposit"])) == (
            expected["subtotal"], expected["total"], expected["payments"][0]["amount"]), q
    assert sum(g["estimate"]["ok"] for g in got) >= 12 and len({g["estimate"].get("total") for g in got}) >= 10  # cifras distintas
    if os.environ.get("REGENERAR_ESTIMADOS") == "1":
        ESTIMADOS.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(ESTIMADOS.read_text(encoding="utf-8")) == got  # el broker reproduce exactamente esto
