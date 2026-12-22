import uuid

from sqlalchemy import func, select

from app.models import Lead, LeadStage, Quotation
from tests.test_sprint10 import DAY, _sent_quotation, env, tool  # noqa: F401  (fixture)


def test_apartar_con_el_lead_en_won_se_rechaza_sin_crear_borrador(client, env, db):  # Operativo §2.3, #42
    lead, _ = _sent_quotation(client, env)
    lead_id = uuid.UUID(lead["lead_id"])
    db.query(Lead).filter(Lead.id == lead_id).update({"stage": LeadStage.WON})
    db.commit()
    total = select(func.count()).select_from(Quotation).where(Quotation.lead_id == lead_id)
    before = db.scalar(total)
    r = tool(client, "hold-date", env["tid"], lead_id=lead["lead_id"], date=DAY, location_id=env["loc"]["id"])
    assert r.status_code == 409, r.text
    db.expire_all()
    assert db.scalar(total) == before
