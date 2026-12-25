"""#120 · El «failed» de Meta deja la invitación o el pase sin enviar y devuelve su cupo una sola vez, aunque el aviso
llegue repetido o después de un reenvío (DECISIONES «Envío que Meta rechaza», #17, #74)."""
from app import modules
from app.models import Guest, Invitation, RsvpStatus, Tenant, UsageKind
from tests.test_sprint11 import LOPEZ, authorize, env, internal, send_all, setup_guests  # noqa: F401


def used(db, env) -> int:
    db.expire_all()
    return modules.usage_this_month(db, db.get(Tenant, env["tid"]), UsageKind.WHATSAPP_MESSAGE)


def meta_failed(client, env, inv_id, purpose, charged_at, provider_message_id):
    r = internal(client, "send-failed", tenant_id=str(env["tid"]), charged_at=charged_at, provider_message_id=provider_message_id,
                 guest={"invitation_id": str(inv_id), "purpose": purpose})
    assert r.status_code == 200, r.text


def invitation(client, env, db):
    setup_guests(client, env)
    return send_all(client, env, db)[LOPEZ]


def charge(client, env, inv_id, purpose="INVITATION", **extra) -> str:
    r = authorize(client, env, inv_id, purpose, **extra)
    assert r.status_code == 200, r.text
    return r.json()["charged_at"]


def test_el_failed_tardio_no_borra_el_reenvio_y_cada_mensaje_se_devuelve_una_vez(client, env, db):
    inv = invitation(client, env, db)
    inv.sent_at = None
    db.commit()
    start = used(db, env)
    first = charge(client, env, inv.id)
    meta_failed(client, env, inv.id, "INVITATION", first, "wamid.1")
    assert (db.get(Invitation, inv.id, populate_existing=True).sent_at, used(db, env)) == (None, start)
    second = charge(client, env, inv.id)
    meta_failed(client, env, inv.id, "INVITATION", first, "wamid.1")
    assert db.get(Invitation, inv.id, populate_existing=True).sent_at is not None and used(db, env) == start + 1
    assert authorize(client, env, inv.id, "INVITATION").status_code == 403  # #17: no sale dos veces
    meta_failed(client, env, inv.id, "INVITATION", second, "wamid.2")
    meta_failed(client, env, inv.id, "INVITATION", second, "wamid.2")
    assert (db.get(Invitation, inv.id, populate_existing=True).sent_at, used(db, env)) == (None, start)


def test_la_ubicacion_no_vuelve_a_marcar_el_pase_y_el_failed_de_la_imagen_lo_quita(client, env, db):
    inv = invitation(client, env, db)
    db.get(Guest, inv.guest_id).rsvp_status = RsvpStatus.CONFIRMED
    inv.qr_code_hash = "h" * 64
    db.commit()
    image = charge(client, env, inv.id, "PASS", qr_code_hash="h" * 64)
    charge(client, env, inv.id, "PASS", qr_code_hash="h" * 64, part="MAP")
    meta_failed(client, env, inv.id, "PASS", image, "wamid.pase")
    assert db.get(Invitation, inv.id, populate_existing=True).pass_sent_at is None
