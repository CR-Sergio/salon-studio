"""Capa 3 de módulos en el broker de WhatsApp (DEC 06/11/2026)."""
import hashlib
import hmac
import json
import os
import time

os.environ["INTERNAL_SECRET"] = "secreto-interno-solo-para-pruebas-0123456789"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def send(**job):
    raw = json.dumps({"exp": int(time.time()) + 60, **job}).encode()
    sig = hmac.new(os.environ["INTERNAL_SECRET"].encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/internal/jobs", content=raw, headers={"X-Signature": sig})


def test_sin_modulo_se_rechaza():
    r = send(kind="GUESTS", modules=["CORE", "WHATSAPP_COMERCIAL"])
    assert r.status_code == 403 and r.json()["detail"]["code"] == "MODULE_NOT_ENABLED"
    assert send(kind="COMMERCIAL", modules=["CORE"]).json()["detail"]["module"] == "WHATSAPP_COMERCIAL"


def test_con_modulo_pasa_la_proteccion():
    r = send(kind="COMMERCIAL", modules=["CORE", "WHATSAPP_COMERCIAL"], action="SEND_TEXT", tenant_id=str(__import__("uuid").uuid4()),
             phone="+528112345678", text="hola")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "NO_CHANNEL"  # pasó la capa 3; el salón no tiene número


def test_firma_y_vencimiento():
    assert client.post("/internal/jobs", content=b"{}", headers={"X-Signature": "x"}).status_code == 401
    assert send(kind="GUESTS", modules=["WHATSAPP_INVITADOS"], exp=1).status_code == 403
