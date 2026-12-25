"""#120 con #121 · Si Meta rechaza la invitación, la fila no queda «entregada», ni al reenviarla hasta que el proveedor
la acepte otra vez (B03 deja de actualizarse con `delivered`). Y el aviso de otra empresa no toca la invitación."""
from app.models import Invitation, UserRole
from tests.test_r7_invitaciones import charge, invitation, meta_failed
from tests.test_sprint11 import LOPEZ, env, internal  # noqa: F401


def shown(client, env) -> tuple[bool, bool]:
    rows = client.get(f"/api/v1/events/{env['eid']}/guests", headers=env["h"]).json()
    inv = next(x for x in rows if x["phone"] == LOPEZ)["invitation"]
    return inv["sent_at"] is not None, inv["delivered"]


def delivery(client, env, inv_id, status, provider_message_id=None):
    r = internal(client, f"guests/invitations/{inv_id}/delivery", tenant_id=str(env["tid"]), status=status,
                 provider_message_id=provider_message_id)
    assert r.status_code == 200, r.text


def unsent(client, env, db):
    inv = invitation(client, env, db)
    inv.sent_at = None
    db.commit()
    return inv


def test_tras_el_failed_de_meta_no_queda_entregada_ni_al_reenviar(client, env, db):
    inv = unsent(client, env, db)
    first = charge(client, env, inv.id)
    delivery(client, env, inv.id, "SENT", "wamid.1")
    meta_failed(client, env, inv.id, "INVITATION", first, "wamid.1")
    assert shown(client, env) == (False, False)
    charge(client, env, inv.id)
    assert shown(client, env) == (True, False)
    delivery(client, env, inv.id, "SENT", "wamid.2")
    meta_failed(client, env, inv.id, "INVITATION", first, "wamid.1")  # aviso tardío del primero
    assert shown(client, env) == (True, True)


def test_el_failed_que_llega_antes_de_la_entrega_tampoco_la_deja_entregada(client, env, db):
    inv = unsent(client, env, db)
    first = charge(client, env, inv.id)
    meta_failed(client, env, inv.id, "INVITATION", first, "wamid.1")
    delivery(client, env, inv.id, "SENT", "wamid.1")
    assert shown(client, env) == (False, False)
    charge(client, env, inv.id)
    assert shown(client, env) == (True, False)


def test_el_failed_de_otra_empresa_no_borra_la_invitacion(client, env, db, make_user):
    inv = unsent(client, env, db)
    charged_at = charge(client, env, inv.id)
    other, _ = make_user(role=UserRole.ADMIN)
    r = internal(client, "send-failed", tenant_id=str(other.tenant_id), charged_at=charged_at, provider_message_id="wamid.ajeno",
                 guest={"invitation_id": str(inv.id), "purpose": "INVITATION"})
    assert r.status_code == 200, r.text
    assert db.get(Invitation, inv.id, populate_existing=True).sent_at is not None
