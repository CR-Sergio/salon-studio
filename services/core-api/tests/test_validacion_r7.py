"""Datos que daban error interno o se aceptaban incompletos · issue #137 · DECISIONES #58 · Operativo §3.1."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import modules
from app.main import app
from app.models import Tenant, User, UserRole
from app.security import create_token, hash_password
from tests.test_quotations import Q, _add, setup  # noqa: F401

NUL = "abc\x00def"
# No son texto que se guarde tal cual: van con hash o cifrados
SECRETS = {"password", "api_key", "access_token", "app_secret", "verify_token", "mfa_token", "current_code", "token"}


def _strings(schema, schemas, path=(), seen=()):
    """Rutas hasta cada texto de un esquema OpenAPI. 0 es un elemento de lista; "NEW", una llave de diccionario."""
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[1]
        if name not in seen:
            yield from _strings(schemas[name], schemas, path, (*seen, name))
        return
    for branch in [*schema.get("anyOf", []), *schema.get("allOf", [])]:
        yield from _strings(branch, schemas, path, seen)
    if schema.get("type") == "string" and not {"format", "enum", "const", "contentMediaType"} & schema.keys():
        yield path
    for key, sub in schema.get("properties", {}).items():
        yield from _strings(sub, schemas, (*path, key), seen)
    if "items" in schema:
        yield from _strings(schema["items"], schemas, (*path, 0), seen)
    if isinstance(schema.get("additionalProperties"), dict):
        yield from _strings(schema["additionalProperties"], schemas, (*path, "NEW"), seen)


def _nest(path):
    if not path:
        return NUL
    head, *rest = path
    return [_nest(rest)] if head == 0 else {head: _nest(rest)}


def _fields():
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    for url, operations in spec["paths"].items():
        for method, op in operations.items():
            for p in op.get("parameters", []):
                if p["in"] == "query" and any(True for _ in _strings(p["schema"], schemas)):
                    yield method, url, "query", (p["name"],)
            for content_type, content in op.get("requestBody", {}).get("content", {}).items():
                where = "data" if content_type.startswith("multipart") else "json"
                for path in dict.fromkeys(_strings(content["schema"], schemas)):
                    yield method, url, where, path


@pytest.fixture
def everyone(client, make_user, db):
    admin, h_admin = make_user(role=UserRole.ADMIN)
    tenant = db.get(Tenant, admin.tenant_id)
    _, h_sales = make_user(tenant=tenant)
    owner = User(tenant_id=None, email="duenio@plataforma.example", full_name="Dueño", role=UserRole.PLATFORM_OWNER,
                 password_hash=hash_password("x" * 10), totp_enabled=True)
    db.add(owner)
    db.commit()
    return [h_admin, h_sales, {"Authorization": f"Bearer {create_token(owner, mfa=True)}"}]


def test_ningun_texto_de_la_api_acepta_el_caracter_nul(everyone, monkeypatch):
    monkeypatch.setattr(modules, "FEATURES_DISABLED", set())  # que WhatsApp también se recorra
    client = TestClient(app, raise_server_exceptions=False)
    fields = [f for f in _fields() if f[3][-1] not in SECRETS]
    assert len(fields) > 50
    bad = []
    for method, url, where, path in fields:
        real = url
        while "{" in real:
            start, end = real.index("{"), real.index("}")
            real = real[:start] + str(uuid.uuid4()) + real[end + 1:]
        kwargs = {"params": {path[0]: NUL}} if where == "query" else {where: _nest(path)}
        for headers in everyone:
            r = client.request(method, real, headers=headers, **kwargs)
            if r.status_code not in (401, 403):
                break
        named = [k for k in path if k != 0]
        detail = r.json().get("detail") if r.status_code == 422 else None
        if not (isinstance(detail, list) and any(set(named) <= set(e["loc"]) for e in detail)):
            bad.append(f"{method.upper()} {url} {'.'.join(map(str, path))} -> {r.status_code}")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("day", ["0001-01-01", "1999-12-31"])
def test_la_fecha_tentativa_tiene_un_ano_minimo(client, make_user, day):
    _, h = make_user()
    body = {"first_name": "Ana", "phone": "8112345699"}
    assert client.post("/api/v1/crm/leads", json={**body, "tentative_date": day}, headers=h).status_code == 422
    lead = client.post("/api/v1/crm/leads", json=body, headers=h).json()
    assert client.patch(f"/api/v1/crm/leads/{lead['id']}", json={"tentative_date": day}, headers=h).status_code == 422


@pytest.mark.parametrize("guests", [None, 0])
def test_no_se_envia_una_propuesta_sin_numero_de_invitados(client, setup, guests):  # noqa: F811
    h = setup["h"]
    qid = client.post(Q, json={"lead_id": setup["lead"]["id"]}, headers=h).json()["id"]
    _add(client, h, qid, setup["items"]["REN"], "1")
    client.patch(f"{Q}/{qid}", json={"guest_count": guests}, headers=h)
    r = client.post(f"{Q}/{qid}/send", headers=h)
    assert r.status_code == 422 and "invitados" in r.json()["detail"]
    assert client.get(f"{Q}/{qid}", headers=h).json()["status"] == "DRAFT"
    client.patch(f"{Q}/{qid}", json={"guest_count": 100}, headers=h)
    assert client.post(f"{Q}/{qid}/send", headers=h).status_code == 200
