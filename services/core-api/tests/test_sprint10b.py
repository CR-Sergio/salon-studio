"""Sprint 10b · correcciones del Sprint 10: autor de la bitácora, aceptante de B04 y enlace del anfitrión en la demo."""
import uuid

from app import proposals
from app.models import LeadActivity
from sqlalchemy import select
from tests.test_sprint10 import DAY, _c01, _sent_quotation, env, tool  # noqa: F401  (fixture)


def _rows(db, lead_id):
    return db.scalars(select(LeadActivity).where(LeadActivity.lead_id == uuid.UUID(str(lead_id)))).all()


def test_acciones_del_bot_no_llevan_a_un_usuario_como_autor(client, env, db):
    lead = _c01(client, env)
    tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"])
    rows = _rows(db, lead["lead_id"])
    assert rows and all(r.user_id is None for r in rows), [(r.user_id, r.description) for r in rows]
    assert all(r.description.startswith("Bot de WhatsApp:") for r in rows)
    assert sum("apartó" in r.description.lower() for r in rows) == 1  # un solo renglón del apartado


def test_aceptacion_en_linea_no_lleva_a_un_usuario_como_autor(client, env, db):
    lead, q = _sent_quotation(client, env)
    lead_id = lead["lead_id"]
    before = {r.id for r in _rows(db, lead_id)}
    client.post(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}/accept", json={"accept_terms": True})
    new = [r for r in _rows(db, lead_id) if r.id not in before]
    assert new and all(r.user_id is None for r in new), [(r.user_id, r.description) for r in new]
