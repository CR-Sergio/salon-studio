"""Un envío del portal que no sale dice el motivo que dio el core-api, no siempre «tu plan» (#88)."""
import httpx
import pytest
from fastapi import HTTPException

from app import core_client, outbound


@pytest.mark.parametrize("status,code,message,shown", [
    (403, "MODULE_NOT_ENABLED", "Esta función no está incluida en tu plan.", "Esta función no está incluida en tu plan."),
    (403, "FEATURE_IN_DEVELOPMENT", "Esta función todavía está en desarrollo.", "Esta función todavía está en desarrollo."),
    (403, "PASS_NOT_VALID", "El pase ya no es el vigente", "El pase ya no es el vigente"),
    (429, "QUOTA_EXCEEDED", "Llegaste al límite de 10 mensajes", "Llegaste al límite de mensajes de WhatsApp de tu plan")])
def test_el_portal_recibe_el_motivo(monkeypatch, status, code, message, shown):
    monkeypatch.setattr(core_client, "_post", lambda path, body: httpx.Response(status, json={"detail": {"code": code, "message": message}},
                                                                             request=httpx.Request("POST", "http://core/" + path)))
    with pytest.raises(HTTPException) as e, outbound._as_http():
        core_client.authorize_send("t")
    assert (e.value.status_code, e.value.detail) == (status, {"code": code, "message": shown})
