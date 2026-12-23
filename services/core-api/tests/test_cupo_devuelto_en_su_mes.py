"""P-39 · el mensaje que el proveedor rechaza se devuelve al mes en que se cobró, aunque la falla llegue el mes siguiente · issue #74."""
from datetime import datetime, timezone

from sqlalchemy import select

from app import clock, modules
from app.models import SurveyResponse, UsageEvent
from tests.test_sprint11b import authorize_survey, closed, due, env, freeze, internal, life, send_failed  # noqa: F401

LAST_NIGHT = datetime(2027, 4, 1, 5, 59, tzinfo=timezone.utc)  # 31 de marzo, 23:59 en el salón
NEXT_MONTH = datetime(2027, 4, 1, 6, 1, tzinfo=timezone.utc)


def _refund(db, tenant_id):
    return db.scalar(select(UsageEvent).where(UsageEvent.tenant_id == tenant_id, UsageEvent.quantity == -1))


def test_un_mensaje_del_bot_se_devuelve_al_mes_en_que_se_cobro(client, db, make_user, monkeypatch, freeze):  # noqa: F811
    user, _ = make_user()
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())
    freeze(LAST_NIGHT)
    charged = internal(client, "authorize-send", tenant_id=str(user.tenant_id), kind="COMMERCIAL").json()["charged_at"]
    freeze(NEXT_MONTH)
    assert internal(client, "send-failed", tenant_id=str(user.tenant_id), charged_at=charged).status_code == 200
    assert _refund(db, user.tenant_id).created_at == LAST_NIGHT


def test_la_encuesta_que_falla_se_devuelve_cuando_se_cobro(client, db, closed, freeze):  # noqa: F811
    sid = due(client)[1]["survey_id"]
    assert authorize_survey(client, closed, sid).status_code == 200
    sent_at = db.scalar(select(SurveyResponse.sent_at).where(SurveyResponse.id == sid))
    freeze(clock.now_utc().replace(year=clock.now_utc().year + 1))
    send_failed(client, closed["tid"], survey_id=sid, purpose="SURVEY")
    assert _refund(db, closed["tid"]).created_at == sent_at
