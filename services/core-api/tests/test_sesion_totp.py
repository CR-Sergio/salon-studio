"""Paso 0 (DEC 12/11/2026): sesión en cookie httpOnly + CSRF, verificación en dos pasos del PLATFORM_OWNER y las
correcciones del security-review (límite de intentos, revocación, secreto pendiente, bcrypt 72 bytes)."""
import time

import pyotp
import pytest

from app import ai
from app.models import User, UserRole
from app.security import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE, create_token, hash_password

PWD = "clave-segura-123"
NATIVE = {"X-Client-Type": "native"}


def _login(client, email, password=PWD, **kw):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}, **kw)


def _csrf(client):
    return {CSRF_HEADER: client.cookies[CSRF_COOKIE]}


# ---------- cookie + CSRF ----------
def test_login_deja_cookie_httponly_samesite_strict_y_no_entrega_el_token_a_la_web(client, make_user):
    user, _ = make_user(password=PWD)
    r = _login(client, user.email)
    cookies = r.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith(SESSION_COOKIE + "="))
    csrf = next(c for c in cookies if c.startswith(CSRF_COOKIE + "="))
    assert "HttpOnly" in session and "SameSite=strict" in session and "Path=/" in session
    assert "HttpOnly" not in csrf  # la web la lee para repetirla en el encabezado
    assert r.json()["access_token"] is None  # el navegador nunca ve el JWT
    assert _login(client, user.email, headers=NATIVE).json()["access_token"]  # la app móvil sí


def test_cookie_sirve_para_leer_y_para_escribir_solo_con_csrf(client, make_user):
    user, _ = make_user(role=UserRole.ADMIN, password=PWD)
    _login(client, user.email)
    assert client.get("/api/v1/auth/me").status_code == 200  # GET sin CSRF
    lead = {"first_name": "Ana", "phone": "+525512345678"}
    r = client.post("/api/v1/crm/leads", json=lead)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "CSRF_FAILED"
    assert client.post("/api/v1/crm/leads", json=lead, headers={CSRF_HEADER: "a" * 64}).status_code == 403
    assert client.post("/api/v1/crm/leads", json=lead, headers={CSRF_HEADER: "é".encode("latin-1")}).status_code == 403  # no 500
    assert client.post("/api/v1/crm/leads", json=lead, headers=_csrf(client)).status_code == 201


def test_logout_borra_las_cookies_y_revoca_los_tokens(client, make_user):
    user, _ = make_user(password=PWD)
    bearer = {"Authorization": f"Bearer {_login(client, user.email, headers=NATIVE).json()['access_token']}"}
    assert client.post("/api/v1/auth/logout", headers=_csrf(client)).status_code == 204
    assert SESSION_COOKIE not in client.cookies
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers=bearer).status_code == 401  # el JWT robado ya no sirve


# ---------- límites ----------
def test_login_limita_los_intentos_por_correo(client, make_user):
    user, _ = make_user(password=PWD)
    for _ in range(10):
        assert _login(client, user.email, "mala").status_code == 401
    r = _login(client, user.email)  # ni con la buena
    assert r.status_code == 429 and r.json()["detail"]["code"] == "RATE_LIMITED"


def test_contrasena_de_mas_de_72_bytes_no_truena(client, make_user):
    user, _ = make_user(password=PWD)
    assert _login(client, user.email, "ñ" * 100).status_code == 401  # 200 bytes: 401, no 500
    with pytest.raises(ValueError):
        hash_password("x" * 73)


# ---------- TOTP del PLATFORM_OWNER ----------
@pytest.fixture
def owner(db):
    u = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER, password_hash=hash_password(PWD))
    db.add(u)
    db.commit()
    return u


def _enroll(client, owner) -> tuple[str, list[str]]:
    _login(client, owner.email)
    assert client.get("/api/v1/platform/tenants").json()["detail"]["code"] == "TOTP_SETUP_REQUIRED"
    setup = client.post("/api/v1/auth/totp/setup", headers=_csrf(client)).json()
    assert setup["qr_svg"].startswith("<svg") and setup["otpauth_uri"].startswith("otpauth://totp/")
    assert client.post("/api/v1/auth/totp/enable", json={"code": "000000"}, headers=_csrf(client)).status_code == 401
    r = client.post("/api/v1/auth/totp/enable", json={"code": pyotp.TOTP(setup["secret"]).now()}, headers=_csrf(client))
    assert r.status_code == 200
    return setup["secret"], r.json()["backup_codes"]


def test_dueno_activa_totp_y_entra_al_panel(client, owner, db):
    secret, backup = _enroll(client, owner)
    assert len(backup) == 10 and len(set(backup)) == 10
    assert client.get("/api/v1/platform/tenants").status_code == 200  # la sesión de la activación ya está verificada
    db.refresh(owner)
    assert secret not in (owner.totp_secret_enc or "") and ai.decrypt(owner.totp_secret_enc)["secret"] == secret  # cifrado
    assert all(c.replace("-", "") not in str(owner.totp_backup_hashes) for c in backup)


def test_login_con_totp_pide_el_codigo_y_no_repite_el_mismo(client, owner):
    secret, _ = _enroll(client, owner)
    client.cookies.clear()
    first = _login(client, owner.email, headers=NATIVE).json()
    assert first["mfa_required"] and first["access_token"] is None and SESSION_COOKIE not in client.cookies
    # el token intermedio no da acceso
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first['mfa_token']}"}).status_code == 401
    next_code = pyotp.TOTP(secret).at(time.time() + 30)  # el siguiente paso entra (ventana de ±30 s)
    r = client.post("/api/v1/auth/login/totp", json={"mfa_token": first["mfa_token"], "code": next_code})
    assert r.status_code == 200 and client.get("/api/v1/platform/tenants").status_code == 200
    r = client.post("/api/v1/auth/login/totp", json={"mfa_token": first["mfa_token"], "code": next_code})
    assert r.status_code == 401  # repetido


def test_codigo_de_respaldo_es_de_un_solo_uso(client, owner):
    _, backup = _enroll(client, owner)
    client.cookies.clear()
    mfa = _login(client, owner.email).json()["mfa_token"]
    assert client.post("/api/v1/auth/login/totp", json={"mfa_token": mfa, "code": backup[0]}).status_code == 200
    assert client.post("/api/v1/auth/login/totp", json={"mfa_token": mfa, "code": backup[0]}).status_code == 401


def test_bloqueo_tras_cinco_intentos(client, owner):
    _enroll(client, owner)
    client.cookies.clear()
    mfa = _login(client, owner.email).json()["mfa_token"]
    for _ in range(5):
        assert client.post("/api/v1/auth/login/totp", json={"mfa_token": mfa, "code": "zzzzz-zzzzz"}).status_code == 401
    r = client.post("/api/v1/auth/login/totp", json={"mfa_token": mfa, "code": "zzzzz-zzzzz"})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "TOTP_LOCKED"


def test_sesion_sin_codigo_no_entra_al_panel(client, owner, db):
    owner.totp_enabled = True
    db.commit()
    plain = {"Authorization": f"Bearer {create_token(owner)}"}  # sesión que no pasó por el código
    assert client.get("/api/v1/platform/tenants", headers=plain).json()["detail"]["code"] == "TOTP_REQUIRED"
    assert client.post("/api/v1/auth/totp/setup", headers=plain).status_code == 403  # ni cambiar el secreto


def test_cambiar_el_secreto_pide_el_codigo_actual_y_no_apaga_el_activo(client, owner, db):
    secret, backup = _enroll(client, owner)
    assert client.post("/api/v1/auth/totp/setup", headers=_csrf(client)).status_code == 422  # sin código actual
    r = client.post("/api/v1/auth/totp/setup", json={"current_code": backup[0]}, headers=_csrf(client))
    assert r.status_code == 200
    db.refresh(owner)
    assert owner.totp_enabled and ai.decrypt(owner.totp_secret_enc)["secret"] == secret  # el activo sigue hasta confirmar
    client.cookies.clear()
    assert _login(client, owner.email).json()["mfa_required"]  # la contraseña sola no basta en ningún momento


def test_limite_por_correo_e_ip_detras_del_proxy(client, make_user, monkeypatch):
    from app import ratelimit
    user, _ = make_user(password=PWD)
    monkeypatch.setattr(ratelimit, "TRUSTED_PROXIES", {"testclient"})  # el TestClient hace de proxy de Next
    atacante, dueno = {"X-Forwarded-For": "203.0.113.9"}, {"X-Forwarded-For": "198.51.100.7"}
    for _ in range(10):
        _login(client, user.email, "mala", headers=atacante)
    assert _login(client, user.email, headers=atacante).status_code == 429
    assert _login(client, user.email, headers=dueno).status_code == 200  # el dueño de la cuenta sigue entrando


def test_x_forwarded_for_de_origen_no_confiable_se_ignora():
    from types import SimpleNamespace
    from app import ratelimit
    req = SimpleNamespace(client=SimpleNamespace(host="203.0.113.9"), headers={"x-forwarded-for": "1.2.3.4"})
    assert ratelimit.client_ip(req) == "203.0.113.9"


def test_tope_global_por_cuenta_aunque_cambie_la_ip(client, make_user, monkeypatch):
    from app import ratelimit
    user, _ = make_user(password=PWD)
    monkeypatch.setattr(ratelimit, "TRUSTED_PROXIES", {"testclient"})
    for i in range(50):  # IPs falsificadas distintas: el tope por cuenta no se reinicia
        _login(client, user.email, "mala", headers={"X-Forwarded-For": f"203.0.113.{i}"})
    assert _login(client, user.email, headers={"X-Forwarded-For": "198.51.100.7"}).status_code == 429


def test_ipv6_se_agrupa_por_64_y_basura_se_ignora():
    from types import SimpleNamespace
    from app import ratelimit
    ratelimit.TRUSTED_PROXIES.add("10.0.0.1")
    try:
        req = lambda xff: SimpleNamespace(client=SimpleNamespace(host="10.0.0.1"), headers={"x-forwarded-for": xff})  # noqa: E731
        assert ratelimit.client_ip(req("2001:db8:1:2::5")) == ratelimit.client_ip(req("2001:db8:1:2:ffff::9")) == "2001:db8:1:2::/64"
        assert ratelimit.client_ip(req("no-es-ip")) == "10.0.0.1"
    finally:
        ratelimit.TRUSTED_PROXIES.discard("10.0.0.1")


def test_tope_por_cuenta_no_bloquea_al_dueno_desde_su_ip_conocida(client, make_user, monkeypatch):
    from app import ratelimit
    user, _ = make_user(password=PWD)
    monkeypatch.setattr(ratelimit, "TRUSTED_PROXIES", {"testclient"})
    casa = {"X-Forwarded-For": "198.51.100.7"}
    assert _login(client, user.email, headers=casa).status_code == 200  # ya entró desde aquí
    for i in range(50):
        _login(client, user.email, "mala", headers={"X-Forwarded-For": f"203.0.113.{i}"})
    assert _login(client, user.email, headers={"X-Forwarded-For": "192.0.2.1"}).status_code == 429  # IP nueva: tope
    assert _login(client, user.email, headers=casa).status_code == 200  # su IP conocida: entra
