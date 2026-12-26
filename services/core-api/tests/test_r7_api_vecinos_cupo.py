"""DECISIONES «Envío que Meta rechaza»: el «failed» de Meta que llega tarde no reabre una encuesta que ya se reenvió."""
from datetime import timedelta

from app import clock
from app.models import SurveyResponse
from tests.test_sprint11b import authorize_survey, closed, due, env, freeze, internal, life  # noqa: F401


def test_un_failed_atrasado_no_reabre_la_encuesta_que_ya_se_reenvio(client, closed, db):
    sid = due(client)[0]["survey_id"]
    charged = authorize_survey(client, closed, sid).json()["charged_at"]
    row = db.get(SurveyResponse, sid)
    row.sent_at = clock.now_utc() + timedelta(minutes=30)  # el reintento ya salió
    db.commit()

    r = internal(client, "send-failed", tenant_id=str(closed["tid"]), charged_at=charged, provider_message_id="wamid.viejo",
                 guest={"survey_id": sid, "purpose": "SURVEY"})

    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(SurveyResponse, sid).sent_at is not None
