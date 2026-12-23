"""C05 · la encuesta que salió con el módulo de invitados activo se termina de contestar aunque se apague (#88)."""
import uuid

from app.models import Tenant
from tests.test_sprint11 import LOPEZ, env  # noqa: F401
from tests.test_sprint11b import authorize_survey, closed, due, freeze, life, survey_tap  # noqa: F401


def _turn_off(db, tenant_id, *off):
    tenant = db.get(Tenant, uuid.UUID(str(tenant_id)))
    tenant.modules = [m for m in tenant.modules if m not in off]
    db.commit()


def test_la_encuesta_que_ya_salio_se_contesta_sin_el_modulo_de_invitados(client, closed, db):  # noqa: F811
    sid = next(i["survey_id"] for i in due(client) if i["phone"] == LOPEZ)
    _turn_off(db, closed["tid"], "WHATSAPP_INVITADOS")
    assert survey_tap(client, closed, LOPEZ, f"enc:{sid}:salon:5").status_code == 200
    assert authorize_survey(client, closed, sid, "ANSWER").status_code == 200
    assert authorize_survey(client, closed, sid).json()["detail"]["code"] == "MODULE_NOT_ENABLED"  # las que no han salido no salen
    _turn_off(db, closed["tid"], "WHATSAPP_INVITADOS", "WHATSAPP_COMERCIAL")
    assert authorize_survey(client, closed, sid, "ANSWER").status_code == 403
