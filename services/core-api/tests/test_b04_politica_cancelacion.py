"""Fix #12 · B04: la propuesta pública trae la política de cancelación que el cliente acepta (Operativo §3.1, SRS §4 BUSINESS_RULES)."""
import uuid

from app import proposals
from tests.test_sprint10 import _sent_quotation, env  # noqa: F401  (fixture)


def test_la_propuesta_publica_trae_los_tramos_de_cancelacion_del_tenant(client, env):  # Operativo §3.1
    _, q = _sent_quotation(client, env)
    page = client.get(f"/api/v1/public/proposals/{proposals.sign(uuid.UUID(q['id']))}").json()
    tiers = page["cancellation_policy"]
    assert [(t["min_days_before"], float(t["refund_percentage"])) for t in tiers] == [(91, 80.0), (30, 50.0), (0, 0.0)]
