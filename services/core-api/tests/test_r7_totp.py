"""Issue #112 · DEC 12/11/2026 (Paso 0): cambiar el secreto TOTP pide el código actual y el nuevo se confirma enseguida."""
import time

import pyotp

from app import ai
from app.models import User, UserRole
from app.security import create_token, hash_password


def test_el_qr_nuevo_acepta_su_codigo_vigente_y_no_lo_acepta_dos_veces(client, db):
    old = pyotp.random_base32()
    owner = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER,
                 password_hash=hash_password("clave-segura-123"), totp_enabled=True, totp_secret_enc=ai.encrypt({"secret": old}))
    db.add(owner)
    db.commit()
    headers = {"Authorization": f"Bearer {create_token(owner, mfa=True)}"}

    # el código actual es el del paso siguiente (dentro de la tolerancia): así el orden de los pasos no depende del reloj
    r = client.post("/api/v1/auth/totp/setup", headers=headers, json={"current_code": pyotp.TOTP(old).at(int(time.time()) + 30)})
    assert r.status_code == 200, r.text
    code = pyotp.TOTP(r.json()["secret"]).now()
    r = client.post("/api/v1/auth/totp/enable", headers=headers, json={"code": code})
    assert r.status_code == 200, r.text
    assert len(r.json()["backup_codes"]) == 10

    db.refresh(owner)
    mfa = create_token(owner, purpose="mfa")
    assert client.post("/api/v1/auth/login/totp", json={"mfa_token": mfa, "code": code}).status_code == 401
