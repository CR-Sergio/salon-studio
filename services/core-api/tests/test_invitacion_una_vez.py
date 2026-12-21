"""#17 · B03: una invitación autorizada una vez no se autoriza otra (SPRINT11_DISENO R3b)."""
from sqlalchemy import select

from app.models import UsageEvent
from tests.test_sprint11 import LOPEZ, authorize, env, invitation_of, send_all, setup_guests  # noqa: F401


def test_17_segunda_autorizacion_de_la_invitacion_se_rechaza_y_no_cuenta(client, env, db):
    setup_guests(client, env)
    inv = send_all(client, env, db)[LOPEZ]
    assert authorize(client, env, inv.id, "INVITATION").status_code == 200
    first = invitation_of(db, str(inv.guest_id)).sent_at
    r = authorize(client, env, inv.id, "INVITATION")
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ALREADY_SENT")
    assert invitation_of(db, str(inv.guest_id)).sent_at == first
    assert db.scalar(select(UsageEvent.quantity).where(UsageEvent.tenant_id == env["tid"])) == 1
