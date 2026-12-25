"""Sprint 11 en el core-api (SPRINT11_DISENO §4-§7, PLAN_FASE3 §10): B03 (importar, editar, confirmar a mano), datos del
evento, invitaciones dentro del cupo, rutas internas del RSVP, notas, contexto, entrega, authorize-send y resumen de B01."""
import io
import json
import time
import uuid
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app import ai, guest_flow, modules, passes
from app.clock import DEFAULT_TIMEZONE, now_utc, today_in
from app.models import (Event, EventStatus, EventTable, Guest, HostInvite, Invitation, Lead, LeadActivity, LeadStage, Quotation, QuotationStatus, RsvpStatus, Tenant,
                        UsageEvent, UsageKind, User, UserRole)
from app.routers import events as events_router
from app.routers import whatsapp
from app.security import create_token, hash_password

TODAY = today_in(DEFAULT_TIMEZONE)
MENU = [{"code": "RES", "name": "Medallón de Res al Oporto", "button": "Res"},
        {"code": "SALMON", "name": "Salmón Glaseado Cítrico", "button": "Salmón"},
        {"code": "VEGANO", "name": "Risotto Silvestre Vegano", "button": "Vegano"},
        {"code": "INFANTIL", "name": "Menú Infantil Especial", "button": "Infantil"}]
DETAILS = {"host_names": "Camila y Andrés", "reception_time": "19:00:00", "dress_code": "Etiqueta rigurosa",
           "parking": "Valet parking en la entrada principal", "menu_options": MENU,
           "rsvp_deadline": (TODAY + timedelta(days=30)).isoformat()}
LOPEZ, MATEO = "+528112345678", "+528129817712"


def internal(client, path: str, **body):
    raw = json.dumps({"exp": int(time.time()) + 60, **body}).encode()
    return client.post(f"/api/v1/internal/whatsapp/{path}", content=raw, headers={"X-Signature": ai.sign(raw)})


def xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["Nombre", "Teléfono", "Grupo", "Mesa", "Pases"])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_event(db, tenant_id, location_id, days: int = 120, title: str = "Boda Camila & Andrés") -> Event:
    lead = Lead(tenant_id=tenant_id, first_name=title, phone="+528110000000", stage=LeadStage.WON)
    db.add(lead)
    db.flush()
    q = Quotation(tenant_id=tenant_id, lead_id=lead.id, quote_number=f"COT-{uuid.uuid4().hex[:6]}", status=QuotationStatus.ACCEPTED,
                  subtotal=Decimal("0"), discount_amount=Decimal("0"), total=Decimal("0"))
    db.add(q)
    db.flush()
    ev = Event(tenant_id=tenant_id, quotation_id=q.id, location_id=uuid.UUID(location_id), title=title,
               event_date=TODAY + timedelta(days=days), max_capacity=220)
    db.add(ev)
    db.commit()
    return ev


@pytest.fixture
def env(client, make_user, db, monkeypatch):
    """Salón con ADMIN, un recinto con mapa, un evento confirmado con su anfitrión (HOST) y el broker como lista de trabajos."""
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    admin, h = make_user(role=UserRole.ADMIN)
    tid = admin.tenant_id
    loc = client.post("/api/v1/locations", json={"name": "Salón Gran Imperial", "address": "Av. Roble 300, San Pedro",
                                                 "lat": 25.65, "lng": -100.40, "banquet_capacity": 300}, headers=h).json()
    ev = make_event(db, tid, loc["id"])
    host = User(tenant_id=tid, email=f"host-{uuid.uuid4().hex[:6]}@prueba.example", full_name="Camila", role=UserRole.HOST,
                password_hash=hash_password("secreto123"))
    db.add(host)
    db.flush()
    lead_id = db.scalar(select(Quotation.lead_id).where(Quotation.id == ev.quotation_id))
    db.add(HostInvite(tenant_id=tid, user_id=host.id, lead_id=lead_id, token_hash=uuid.uuid4().hex, expires_at=now_utc()))
    db.commit()
    jobs = []

    def broker(path, payload, timeout=30):
        jobs.append(payload)
        return httpx.Response(202, json={"ok": True, "queued": len(payload.get("items", []))}, request=httpx.Request("POST", "http://broker" + path))

    monkeypatch.setattr(events_router, "_signed_post", broker)
    return {"tid": tid, "h": h, "ev": ev, "eid": str(ev.id), "loc": loc, "jobs": jobs,
            "host_h": {"Authorization": f"Bearer {create_token(host)}"}}


def setup_guests(client, env, rows=None) -> list[dict]:
    assert client.put(f"/api/v1/events/{env['eid']}/details", json=DETAILS, headers=env["h"]).status_code == 200
    rows = rows or [["Familia López", "81 1234 5678", "Familia novia", 8, 4], ["Mateo Aréchiga", "81 2981 7712", "Amigos", None, None]]
    r = client.post(f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("invitados.xlsx", xlsx(rows))}, headers=env["h"])
    assert r.status_code == 201, r.text
    return client.get(f"/api/v1/events/{env['eid']}/guests", headers=env["h"]).json()


def invitation_of(db, guest_id) -> Invitation:
    db.expire_all()
    return db.scalar(select(Invitation).where(Invitation.guest_id == uuid.UUID(guest_id)))


def send_all(client, env, db) -> dict[str, Invitation]:
    assert client.post(f"/api/v1/events/{env['eid']}/invitations/send", headers=env["h"]).status_code == 202
    return {g["phone"]: invitation_of(db, g["id"]) for g in client.get(f"/api/v1/events/{env['eid']}/guests", headers=env["h"]).json()}


def tap(client, env, phone, button_id):
    return internal(client, "guests/rsvp", tenant_id=str(env["tid"]), phone=phone, tap=button_id)


# ---------- datos del evento (P-44) ----------
def test_datos_del_evento_validan_los_platillos(client, env):
    url = f"/api/v1/events/{env['eid']}/details"
    assert client.get(url, headers=env["h"]).json()["configured"] is False
    dup = {**DETAILS, "menu_options": [MENU[0], MENU[0]]}
    assert client.put(url, json=dup, headers=env["h"]).status_code == 422
    assert client.put(url, json={**DETAILS, "menu_options": []}, headers=env["h"]).status_code == 422
    long_button = {**DETAILS, "menu_options": [{**MENU[0], "button": "Medallón de Res al Oporto"}]}  # Q4: 20 caracteres
    assert client.put(url, json=long_button, headers=env["h"]).status_code == 422
    assert client.put(url, json=DETAILS, headers=env["h"]).status_code == 200
    got = client.get(url, headers=env["h"]).json()
    assert got["configured"] and got["host_names"] == "Camila y Andrés" and [m["code"] for m in got["menu_options"]] == ["RES", "SALMON", "VEGANO", "INFANTIL"]


# ---------- quién ve qué ----------
def test_el_anfitrion_solo_ve_su_evento_y_ventas_ve_todo_el_salon(client, env, db, make_user):
    other = make_event(db, env["tid"], env["loc"]["id"], days=150, title="XV Sofía")
    assert [e["id"] for e in client.get("/api/v1/events", headers=env["host_h"]).json()] == [env["eid"]]
    assert client.get(f"/api/v1/events/{other.id}/guests", headers=env["host_h"]).status_code == 404
    sales, sh = make_user(role=UserRole.SALES, tenant=db.get(Tenant, env["tid"]))
    assert {e["id"] for e in client.get("/api/v1/events", headers=sh).json()} == {env["eid"], str(other.id)}
    _, foreign = make_user(role=UserRole.ADMIN)
    assert client.get(f"/api/v1/events/{env['eid']}/details", headers=foreign).status_code == 404
    assert client.put(f"/api/v1/events/{env['eid']}/details", json=DETAILS, headers=env["host_h"]).status_code == 200  # el anfitrión edita el suyo


# ---------- B03: importar ----------
def test_importar_crea_filas_con_pases_y_las_mesas_que_faltan(client, env, db):
    guests = setup_guests(client, env)
    lopez = next(g for g in guests if g["phone"] == LOPEZ)
    assert (lopez["party_size"], lopez["group_name"], lopez["table_number"], lopez["rsvp_status"]) == (4, "Familia novia", 8, "PENDING")
    assert db.scalar(select(EventTable.number).where(EventTable.event_id == env["ev"].id)) == 8
    assert [g["first_name"] for g in client.get(f"/api/v1/events/{env['eid']}/guests?group=Amigos", headers=env["h"]).json()] == ["Mateo Aréchiga"]


def test_importar_es_todo_o_nada_y_volver_a_subir_solo_agrega(client, env, db):
    """Q6: con una fila mala no se guarda nada; un teléfono que ya está en el evento es error."""
    setup_guests(client, env)
    bad = xlsx([["Ana", "8119998877", None, None, 1], ["Luis", "123", None, None, 1], ["Repetido", "81 1234 5678", None, None, 1]])
    r = client.post(f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("x.xlsx", bad)}, headers=env["h"])
    assert r.status_code == 422
    assert [(e["row"], e["code"]) for e in r.json()["detail"]["errors"]] == [(3, "BAD_PHONE"), (4, "DUPLICATE_IN_EVENT")]
    assert len(client.get(f"/api/v1/events/{env['eid']}/guests", headers=env["h"]).json()) == 2
    big = client.post(f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("x.xlsx", b"0" * (3 * 1024 * 1024))}, headers=env["h"])
    assert big.status_code == 422 and big.json()["detail"]["errors"][0]["code"] == "FILE_TOO_LARGE"


# ---------- B03: editar (PATCH) y confirmar a mano (Q25) ----------
def test_patch_corrige_la_fila_y_los_pases_de_un_confirmado_piden_el_reparto(client, env, db):
    guests = setup_guests(client, env)
    lopez = next(g for g in guests if g["phone"] == LOPEZ)
    url = f"/api/v1/events/{env['eid']}/guests/{lopez['id']}"
    r = client.patch(url, json={"table_number": 3, "allergies": "nuez", "needs_high_chair": True, "party_size": 5}, headers=env["h"])
    assert r.status_code == 200 and (r.json()["table_number"], r.json()["party_size"], r.json()["rsvp_status"]) == (3, 5, "PENDING")
    send_all(client, env, db)
    inv = invitation_of(db, lopez["id"])
    tap(client, env, LOPEZ, f"rsvp:plato:{inv.id}:RES")
    assert client.patch(url, json={"party_size": 4}, headers=env["h"]).json()["detail"]["code"] == "MENU_COUNTS_MISMATCH"
    ok = client.patch(url, json={"party_size": 4, "menu_counts": {"RES": 3, "VEGANO": 1}}, headers=env["h"])
    assert ok.status_code == 200 and ok.json()["menu_counts"] == {"RES": 3, "VEGANO": 1}
    assert invitation_of(db, lopez["id"]).qr_code_hash == inv.qr_code_hash  # mismo pase: N no va en el QR
    assert client.patch(url, json={"rsvp_status": "DECLINED"}, headers=env["h"]).json()["rsvp_status"] == "CONFIRMED"  # el PATCH no toca el RSVP


def test_q25_el_salon_confirma_o_declina_a_mano_despues_de_la_fecha_limite(client, env, db):
    guests = setup_guests(client, env)
    client.put(f"/api/v1/events/{env['eid']}/details", json={**DETAILS, "rsvp_deadline": (TODAY - timedelta(days=1)).isoformat()}, headers=env["h"])
    mateo = next(g for g in guests if g["phone"] == MATEO)
    url = f"/api/v1/events/{env['eid']}/guests/{mateo['id']}/rsvp"
    assert client.post(url, json={"action": "CONFIRM"}, headers=env["h"]).status_code == 422  # confirmar pide el platillo
    r = client.post(url, json={"action": "CONFIRM", "dish": "VEGANO"}, headers=env["h"])
    assert r.status_code == 200 and (r.json()["rsvp_status"], r.json()["menu_counts"]) == ("CONFIRMED", {"VEGANO": 1})
    assert invitation_of(db, mateo["id"]).qr_code_hash is not None  # se emite el pase como con el toque
    assert client.post(url, json={"action": "DECLINE"}, headers=env["h"]).json()["rsvp_status"] == "DECLINED"
    assert invitation_of(db, mateo["id"]).qr_code_hash is None


def without_pass(client, env) -> list[str]:
    return [r["first_name"] for r in client.get(f"/api/v1/events/{env['eid']}/rsvp-summary", headers=env["h"]).json()["without_pass"]]


def test_q25_confirmar_a_mano_manda_el_pase_por_whatsapp_y_la_bitacora_guarda_quien(client, env, db):
    """MrM 22/11/2026: el pase sale por WhatsApp (imagen y ubicación, como con el toque) y la bitácora del lead dice quién."""
    lopez = next(g for g in setup_guests(client, env) if g["phone"] == LOPEZ)
    r = client.post(f"/api/v1/events/{env['eid']}/guests/{lopez['id']}/rsvp", json={"action": "CONFIRM", "dish": "RES"}, headers=env["h"])
    assert r.status_code == 200 and r.json()["pass_not_sent"] is None
    (job,) = env["jobs"]
    inv = invitation_of(db, lopez["id"])
    assert (job["kind"], job["action"], job["phone"], job["invitation_id"], job["qr_code_hash"]) == (
        "GUESTS", "SEND_GUEST_PASS", LOPEZ, str(inv.id), inv.qr_code_hash)
    assert [next(iter(m)) for m in job["messages"]] == ["image", "location"]  # solo el pase: el reparto es de la conversación
    assert "Familia López · 4 pases · Res ×4 · Mesa 8" == job["messages"][0]["image"]["caption"]
    # hasta que el broker lo autoriza (authorize-send con purpose PASS) la fila cuenta como sin pase
    assert without_pass(client, env) == ["Familia López"]
    assert authorize(client, env, inv.id, "PASS", qr_code_hash=inv.qr_code_hash).status_code == 200
    assert without_pass(client, env) == []
    lead_id = db.scalar(select(Quotation.lead_id).where(Quotation.id == env["ev"].quotation_id))
    (act,) = db.scalars(select(LeadActivity).where(LeadActivity.lead_id == lead_id, LeadActivity.kind == "RSVP"))
    admin = db.scalar(select(User).where(User.tenant_id == env["tid"], User.role == UserRole.ADMIN))
    assert act.user_id == admin.id and "Confirmó a mano a Familia López" in act.description


def test_q25_sin_telefono_o_sin_cupo_b01_la_marca_sin_pase_y_se_reenvia(client, env, db, monkeypatch):
    guests = {g["phone"]: g for g in setup_guests(client, env)}
    mateo = db.get(Guest, uuid.UUID(guests[MATEO]["id"]))
    mateo.phone = None  # el modelo lo permite (P-44); la importación lo pide
    db.commit()
    url = f"/api/v1/events/{env['eid']}/guests/{mateo.id}/rsvp"
    assert client.post(url, json={"action": "CONFIRM", "dish": "VEGANO"}, headers=env["h"]).json()["pass_not_sent"] == "NO_PHONE"
    assert env["jobs"] == []  # sin teléfono no hay a quién mandarlo

    def full(path, payload, timeout=30):
        env["jobs"].append(payload)
        return httpx.Response(429, json={"detail": {"code": "QUOTA_EXCEEDED", "message": "Llegaste al límite"}},
                              request=httpx.Request("POST", "http://broker" + path))

    monkeypatch.setattr(events_router, "_signed_post", full)
    lopez = guests[LOPEZ]["id"]
    r = client.post(f"/api/v1/events/{env['eid']}/guests/{lopez}/rsvp", json={"action": "CONFIRM", "dish": "RES"}, headers=env["h"])
    assert (r.status_code, r.json()["rsvp_status"], r.json()["pass_not_sent"]) == (200, "CONFIRMED", "QUOTA_EXCEEDED")  # confirmada igual
    assert sorted(without_pass(client, env)) == ["Familia López", "Mateo Aréchiga"]
    resend = f"/api/v1/events/{env['eid']}/guests/{lopez}/pass"
    assert client.post(resend, headers=env["h"]).status_code == 429  # sigue sin cupo: el portal lo dice
    monkeypatch.setattr(events_router, "_signed_post", lambda path, payload, timeout=30: (
        env["jobs"].append(payload), httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", "http://broker" + path)))[1])
    assert client.post(resend, headers=env["h"]).json() == {"sent": True}
    assert env["jobs"][-1]["action"] == "SEND_GUEST_PASS" and env["jobs"][-1]["phone"] == LOPEZ
    assert client.post(f"/api/v1/events/{env['eid']}/guests/{mateo.id}/pass", headers=env["h"]).status_code == 409  # sin teléfono
    client.post(f"/api/v1/events/{env['eid']}/guests/{lopez}/rsvp", json={"action": "DECLINE"}, headers=env["h"])
    assert client.post(resend, headers=env["h"]).status_code == 409  # declinada: ya no hay pase que mandar


# ---------- invitaciones (Q7) ----------
def test_enviar_pide_datos_del_evento_y_el_modulo(client, env, db, monkeypatch):
    r = client.post(f"/api/v1/events/{env['eid']}/guests/import", files={"file": ("x.xlsx", xlsx([["Ana", "8119998877", None, None, 1]]))},
                    headers=env["h"])
    assert r.status_code == 201
    r = client.post(f"/api/v1/events/{env['eid']}/invitations/send", headers=env["h"])
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "EVENT_DETAILS_INCOMPLETE")
    monkeypatch.setattr(modules, "FEATURES_DISABLED", {"WHATSAPP_INVITADOS"})
    assert client.post(f"/api/v1/events/{env['eid']}/invitations/send", headers=env["h"]).status_code == 403


def test_enviar_crea_las_invitaciones_y_un_solo_trabajo_con_los_pases(client, env, db):
    setup_guests(client, env)
    assert client.post(f"/api/v1/events/{env['eid']}/invitations/send", headers=env["h"]).json() == {"queued": 2}
    (job,) = env["jobs"]
    assert (job["kind"], job["action"], job["event_id"]) == ("GUESTS", "SEND_GUEST_INVITATIONS", env["eid"])
    lopez = next(i for i in job["items"] if i["phone"] == LOPEZ)
    assert lopez["vars"]["party_size"] == 4 and lopez["vars"]["hosts"] == "Camila y Andrés" and lopez["vars"]["location"] == "Salón Gran Imperial"
    assert db.scalar(select(Invitation.qr_code_hash).where(Invitation.id == uuid.UUID(lopez["invitation_id"]))) is None  # sin pase todavía
    # lo que ya salió no se vuelve a mandar
    invs = {i.guest_id: i for i in db.scalars(select(Invitation))}
    for inv in invs.values():
        inv.sent_at = now_utc()
    db.commit()
    assert client.post(f"/api/v1/events/{env['eid']}/invitations/send", headers=env["h"]).json() == {"queued": 0}


def test_q7_un_lote_que_no_cabe_en_el_cupo_se_rechaza_completo(client, env, db):
    setup_guests(client, env)
    tenant = db.get(Tenant, env["tid"])
    tenant.max_whatsapp_month = 5
    db.add(UsageEvent(tenant_id=env["tid"], kind=UsageKind.WHATSAPP_MESSAGE, quantity=4))
    db.commit()
    r = client.post(f"/api/v1/events/{env['eid']}/invitations/send", headers=env["h"])
    assert r.status_code == 429
    assert {k: r.json()["detail"][k] for k in ("code", "requested", "remaining", "missing")} == {
        "code": "QUOTA_EXCEEDED", "requested": 2, "remaining": 1, "missing": 1}
    assert env["jobs"] == [] and db.scalar(select(Invitation.id)) is None


# ---------- authorize-send con kind = GUESTS (§8.3) ----------
def authorize(client, env, invitation_id, purpose, **extra):
    return internal(client, "authorize-send", tenant_id=str(env["tid"]), kind="GUESTS",
                    guest={"invitation_id": str(invitation_id), "purpose": purpose, **extra})


def test_r3b_sent_at_se_escribe_al_autorizar_la_invitacion(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    assert inv.sent_at is None
    assert authorize(client, env, inv.id, "INVITATION").status_code == 200
    assert invitation_of(db, str(inv.guest_id)).sent_at is not None
    assert db.scalar(select(UsageEvent.quantity).where(UsageEvent.tenant_id == env["tid"])) == 1


def test_r3_un_evento_que_no_acepta_mensajes_no_autoriza_nada(client, env, db):
    """R3 · camino de §8.3: Enviar → el ADMIN cancela → sale la invitación. La autorización revisa el evento en cada mensaje."""
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    env["ev"].status, env["ev"].cancelled_at = EventStatus.CANCELLED, now_utc()
    db.commit()
    r = authorize(client, env, inv.id, "INVITATION")
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "EVENT_NOT_OPEN")
    assert invitation_of(db, str(inv.guest_id)).sent_at is None


def test_r1_authorize_del_pase_pide_confirmado_y_el_hash_actual(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    assert authorize(client, env, inv.id, "PASS", qr_code_hash="0" * 64).json()["detail"]["code"] == "PASS_NOT_VALID"
    tap(client, env, LOPEZ, f"rsvp:plato:{inv.id}:RES")
    current = invitation_of(db, str(inv.guest_id)).qr_code_hash
    assert authorize(client, env, inv.id, "PASS", qr_code_hash=current).status_code == 200
    tap(client, env, LOPEZ, f"rsvp:no:{inv.id}")
    assert authorize(client, env, inv.id, "PASS", qr_code_hash=current).status_code == 403  # declinó: el pase en camino no sale
    r = internal(client, "authorize-send", tenant_id=str(uuid.uuid4()), kind="GUESTS", guest={"invitation_id": str(inv.id), "purpose": "ANSWER"})
    assert r.status_code == 404  # una invitación de otro tenant no existe


# ---------- RSVP por la ruta interna (2 toques) ----------
def test_rsvp_en_dos_toques_emite_el_pase_con_imagen_y_ubicacion(client, env, db, bucket):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    first = tap(client, env, LOPEZ, f"rsvp:si:{inv.id}").json()
    assert first["kind"] == "SHOW_DISHES"
    dish_buttons = [b for m in first["messages"] for b in m.get("buttons", [])]
    second = tap(client, env, LOPEZ, dish_buttons[0]["id"]).json()
    assert second["kind"] == "PASS"
    image = next(m["image"] for m in second["messages"] if "image" in m)
    assert image["caption"].startswith("Familia López · 4 pases · Res ×4") and "Mesa 8" in image["caption"]
    assert any(k.startswith(f"passes/{env['tid']}/") for k in bucket)
    location = next(m["location"] for m in second["messages"] if "location" in m)
    assert (round(location["latitude"], 2), round(location["longitude"], 2), location["name"]) == (25.65, -100.4, "Salón Gran Imperial")
    guest = db.get(Guest, inv.guest_id)
    db.refresh(guest)
    saved = invitation_of(db, str(inv.guest_id))
    private = passes.ensure_tenant_keys(db, env["tid"])
    assert (guest.rsvp_status, guest.menu_counts, guest.selected_menu) == (RsvpStatus.CONFIRMED, {"RES": 4}, "RES")
    assert saved.qr_code_hash == passes.qr_hash(passes.sign(private, env["ev"].id, guest.id)) and saved.confirmed_at is not None


def test_q2_declinar_y_volver_a_confirmar_da_el_mismo_hash_y_confirmed_at(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    tap(client, env, LOPEZ, f"rsvp:plato:{inv.id}:RES")
    first = invitation_of(db, str(inv.guest_id)).qr_code_hash
    tap(client, env, LOPEZ, f"rsvp:no:{inv.id}")
    declined = invitation_of(db, str(inv.guest_id))
    assert (declined.qr_code_hash, declined.confirmed_at) == (None, None)
    tap(client, env, LOPEZ, f"rsvp:plato:{inv.id}:SALMON")
    assert invitation_of(db, str(inv.guest_id)).qr_code_hash == first


def test_el_toque_solo_vale_desde_el_telefono_de_la_invitacion(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    assert tap(client, env, MATEO, f"rsvp:si:{inv.id}").status_code == 404
    assert tap(client, env, LOPEZ, "rsvp:si:no-es-uuid").status_code == 422
    r = internal(client, "guests/rsvp", tenant_id=str(uuid.uuid4()), phone=LOPEZ, tap=f"rsvp:si:{inv.id}")
    assert r.status_code == 404


def test_r8b_q3_el_toque_tardio_se_rechaza_se_anota_y_b01_lo_muestra(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[MATEO]
    client.put(f"/api/v1/events/{env['eid']}/details", json={**DETAILS, "rsvp_deadline": (TODAY - timedelta(days=1)).isoformat()}, headers=env["h"])
    r = tap(client, env, MATEO, f"rsvp:no:{inv.id}").json()
    assert (r["kind"], r["reason"], r["messages"]) == ("REFUSED", "RSVP_CLOSED", [{"text": guest_flow.CLOSED_TEXT}])
    guest = db.get(Guest, inv.guest_id)
    db.refresh(guest)
    assert (guest.rsvp_status, guest.late_rsvp_tap.value) == (RsvpStatus.PENDING, "DECLINE") and guest.late_rsvp_at is not None
    late = client.get(f"/api/v1/events/{env['eid']}/rsvp-summary", headers=env["host_h"]).json()["late_attempts"]
    assert [(x["first_name"], x["tap"]) for x in late] == [("Mateo Aréchiga", "DECLINE")]


# ---------- B01: cuenta personas (§6.5) ----------
def test_b01_cuenta_personas_platillos_e_invitaciones_por_fila(client, env, db):
    guests = setup_guests(client, env, [["Familia López", "8112345678", "Familia novia", 8, 4], ["Mateo", "8129817712", None, None, 1],
                                        ["Ana", "8119998877", None, None, 2]])
    invs = send_all(client, env, db)
    authorize(client, env, invs[LOPEZ].id, "INVITATION")
    tap(client, env, LOPEZ, f"rsvp:plato:{invs[LOPEZ].id}:RES")
    tap(client, env, LOPEZ, f"rsvp:mover:{invs[LOPEZ].id}:VEGANO")
    tap(client, env, MATEO, f"rsvp:no:{invs[MATEO].id}")
    internal(client, "guests/notes", tenant_id=str(env["tid"]), phone=LOPEZ, kind="HIGH_CHAIR", detail=None)
    s = client.get(f"/api/v1/events/{env['eid']}/rsvp-summary", headers=env["host_h"]).json()
    assert s["people"] == {"confirmed": 4, "declined": 1, "pending": 2, "total": 7, "without_table": 2}
    assert s["dishes"] == [{"code": "RES", "name": "Medallón de Res al Oporto", "count": 3}, {"code": "SALMON", "name": "Salmón Glaseado Cítrico", "count": 0},
                           {"code": "VEGANO", "name": "Risotto Silvestre Vegano", "count": 1}, {"code": "INFANTIL", "name": "Menú Infantil Especial", "count": 0}]
    assert s["invitations"] == {"rows": 3, "sent": 1, "not_sent": 2}
    assert (s["rows_with_allergies"], s["rows_with_high_chair"]) == (0, 1)
    assert (s["event"]["title"], s["event"]["max_capacity"], s["event"]["location"]) == ("Boda Camila & Andrés", 220, "Salón Gran Imperial")


# ---------- notas, contexto y entrega ----------
def test_notas_agregan_alergias_sin_borrar_y_marcan_la_silla(client, env, db):
    setup_guests(client, env)
    one = internal(client, "guests/notes", tenant_id=str(env["tid"]), phone=LOPEZ, kind="ALLERGY", detail="alergia a nueces").json()
    two = internal(client, "guests/notes", tenant_id=str(env["tid"]), phone=LOPEZ, kind="ALLERGY", detail="alergia a mariscos").json()
    chair = internal(client, "guests/notes", tenant_id=str(env["tid"]), phone=LOPEZ, kind="HIGH_CHAIR", detail=None).json()
    assert (one["saved"], two["saved"], chair["saved"]) == ("alergia a nueces", "alergia a mariscos", "silla para bebé")
    guest = db.scalar(select(Guest).where(Guest.phone == LOPEZ))
    assert (guest.allergies, guest.needs_high_chair) == ("alergia a nueces; alergia a mariscos", True)
    assert internal(client, "guests/notes", tenant_id=str(env["tid"]), phone="+528100000001", kind="ALLERGY", detail="x").status_code == 404


def test_contexto_da_la_mesa_y_el_evento_mas_proximo(client, env, db):
    setup_guests(client, env)
    ctx = internal(client, "guests/context", tenant_id=str(env["tid"]), phone=LOPEZ).json()
    assert (ctx["guest"]["first_name"], ctx["guest"]["table_number"], ctx["event"]["id"], ctx["location"]["id"]) == (
        "Familia López", 8, env["eid"], env["loc"]["id"])
    assert ctx["details"]["dress_code"] == "Etiqueta rigurosa"
    assert ctx["invitation_id"] is None  # sin invitación todavía: el broker lo trata como no invitado
    send_all(client, env, db)
    assert internal(client, "guests/context", tenant_id=str(env["tid"]), phone=LOPEZ).json()["invitation_id"] is not None
    assert internal(client, "guests/context", tenant_id=str(env["tid"]), phone=MATEO).json()["guest"]["table_number"] is None
    # Q9: invitado de dos eventos → el más próximo que todavía no pasa
    sooner = make_event(db, env["tid"], env["loc"]["id"], days=20, title="XV Sofía")
    in_sooner = Guest(event_id=sooner.id, first_name="López en XV", phone=LOPEZ)
    db.add(in_sooner)
    past = make_event(db, env["tid"], env["loc"]["id"], days=-1, title="Ya pasó")
    db.add(Guest(event_id=past.id, first_name="López antes", phone=LOPEZ))
    db.commit()
    context = lambda: internal(client, "guests/context", tenant_id=str(env["tid"]), phone=LOPEZ).json()["event"]["id"]
    assert context() == env["eid"], "#119: estar en otra lista sin invitación no le quita el evento que sí lo invitó"
    db.add(Invitation(guest_id=in_sooner.id))
    db.commit()
    assert context() == str(sooner.id)
    assert internal(client, "guests/context", tenant_id=str(env["tid"]), phone="+528100000001").json() == {"guest": None}


def test_entrega_guarda_el_id_de_whatsapp_y_dead_borra_sent_at(client, env, db):
    setup_guests(client, env)
    invs = send_all(client, env, db)
    for phone in (LOPEZ, MATEO):
        authorize(client, env, invs[phone].id, "INVITATION")
    internal(client, f"guests/invitations/{invs[LOPEZ].id}/delivery", tenant_id=str(env["tid"]), status="SENT", provider_message_id="wamid.X")
    internal(client, f"guests/invitations/{invs[MATEO].id}/delivery", tenant_id=str(env["tid"]), status="DEAD", provider_message_id=None)
    ok, dead = invitation_of(db, str(invs[LOPEZ].guest_id)), invitation_of(db, str(invs[MATEO].guest_id))
    assert (ok.whatsapp_msg_id, ok.sent_at is not None, dead.sent_at) == ("wamid.X", True, None)
    other = internal(client, f"guests/invitations/{invs[LOPEZ].id}/delivery", tenant_id=str(uuid.uuid4()), status="DEAD")
    assert other.status_code == 404


# ---------- RAG: los datos del evento como EVENTO (§6.4) ----------
def test_la_base_de_conocimiento_trae_los_datos_del_evento_como_evento(client, env, db):
    client.put(f"/api/v1/events/{env['eid']}/details", json=DETAILS, headers=env["h"])
    docs = whatsapp.knowledge_docs(db, env["tid"])
    evento = [d for d in docs if d["source_type"] == "EVENTO"]
    assert {d["source_id"] for d in evento} == {env["eid"]}
    # un fragmento por dato: una pregunta corta ("¿cuál es el código de vestimenta?") encuentra su fragmento sin diluirse
    texts = {d["text"] for d in evento}
    assert {"Código de vestimenta: Etiqueta rigurosa.", "Estacionamiento: Valet parking en la entrada principal.",
            "La recepción es a las 19:00."} <= texts
    assert any("Av. Roble 300" in t for t in texts) and any("Medallón de Res al Oporto" in t for t in texts)
