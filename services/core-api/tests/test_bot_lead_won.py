"""Un lead WON con evento confirmado no cambia por un número suelto en una frase del bot (Operativo §2.3, DEC "Política y LLM")."""
import uuid
from datetime import timedelta

from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import Lead, LeadStage
from tests.test_sprint10 import PHONE, env, tool  # noqa: F401

DAY = (today_in(DEFAULT_TIMEZONE) + timedelta(days=200)).isoformat()
OTHER_DAY = (today_in(DEFAULT_TIMEZONE) + timedelta(days=230)).isoformat()


def test_lead_won_no_cambia_invitados_fecha_ni_presupuesto(client, env, db):
    first = tool(client, "find-or-create-lead", env["tid"], PHONE, first_name="Ana", event_type="BODA", guest_count=150,
                 tentative_date=DAY, budget=400000).json()
    lead = db.get(Lead, uuid.UUID(first["lead_id"]))
    lead.stage = LeadStage.WON
    db.commit()
    out = tool(client, "find-or-create-lead", env["tid"], PHONE, guest_count=20, tentative_date=OTHER_DAY, budget=1000).json()
    assert (out["stage"], out["guest_count"], out["tentative_date"], out["budget"]) == ("WON", 150, DAY, "400000.00")
