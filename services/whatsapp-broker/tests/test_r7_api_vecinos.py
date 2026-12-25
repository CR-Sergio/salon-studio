"""DECISIONES «Envío que Meta rechaza»: el «failed» de Meta devuelve el cupo de cualquier mensaje autorizado (SRS §6 Fase 3),
también el comercial, la encuesta y el aviso de cancelación."""
import pytest

from app import outbound
from tests.test_r7_invitaciones import CHARGED, failures, meta_status, reported, sent  # noqa: F401
from tests.test_sprint11 import PHONE, approve, say
from tests.test_sprint11b import CANCEL, NOTICE, SURVEY, VARS


def test_failed_de_un_mensaje_comercial_devuelve_el_cupo(client, channel, queue, failures):
    say(client, channel, queue, "Hola")
    host = {"phone": PHONE, "vars": CANCEL}
    approve(channel, "aviso_cancelacion")
    assert outbound.send_host_cancel_notice({"tenant_id": str(channel["tenant_id"]), "host": host}) is None
    pid = sent("template")
    for _ in range(2):
        assert meta_status(client, channel, pid, "failed").status_code == 200
    assert reported(failures) == [(None, CHARGED, pid)]


@pytest.mark.parametrize("send,template,item,guest", [
    (outbound.send_survey, "encuesta_evento", {"survey_id": SURVEY, "vars": VARS}, {"survey_id": SURVEY, "purpose": "SURVEY"}),
    (outbound.send_guest_cancel_notice, "aviso_cancelacion", {"notice_id": NOTICE, "vars": CANCEL},
     {"notice_id": NOTICE, "purpose": "CANCEL_NOTICE"}),
])
def test_failed_de_la_encuesta_y_del_aviso_llega_al_core(client, channel, failures, send, template, item, guest):
    approve(channel, template)
    send({**item, "tenant_id": str(channel["tenant_id"]), "phone": PHONE})
    pid = sent("template")
    assert meta_status(client, channel, pid, "failed").status_code == 200
    assert reported(failures) == [(guest, CHARGED, pid)]
