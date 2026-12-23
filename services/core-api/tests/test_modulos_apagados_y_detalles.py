"""Módulos apagados (#88), detalles de pantallas que salen del core-api (#89), horas de A04 (#61) y conexiones agotadas (#87)."""
import uuid
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app import modules, passes, proposals
from app.db import engine, get_db
from app.main import app
from app.models import AIRenderCache, BusinessRules, Tenant, UserRole
from tests.test_company_config import P, _config, company, owner  # noqa: F401
from tests.test_sprint10 import _sent_quotation, env  # noqa: F401
from tests.test_sprint11 import LOPEZ, internal
from tests.test_sprint11b import authorize_survey, closed, due, freeze, life, survey_tap  # noqa: F401


def _turn_off(db, tenant_id, *off):
    tenant = db.get(Tenant, uuid.UUID(str(tenant_id)))
    tenant.modules = [m for m in tenant.modules if m not in off]
    db.commit()


# ---------- #88 ----------
def test_la_propuesta_no_muestra_renders_sin_el_modulo_de_ia(client, env, db):  # noqa: F811
    _, q = _sent_quotation(client, env)
    db.add(AIRenderCache(quotation_id=uuid.UUID(q["id"]), selected_items_json={}, rendered_image_url="s3://salon-fotos/r/1.jpg", tenant_id=env["tid"],
                         cache_key="k", lighting_preset="WARM", status="DONE"))
    db.commit()
    token = proposals.sign(uuid.UUID(q["id"]))
    ask = lambda: client.get(f"/api/v1/public/proposals/{token}").json()["renders"]  # noqa: E731
    assert len(ask()) == 1
    _turn_off(db, env["tid"], "AMBIENTACION_IA")
    assert ask() == []


@pytest.mark.parametrize("off", ["contrato", "entorno"])
def test_un_envio_dice_por_que_no_sale(client, env, db, monkeypatch, off):  # noqa: F811
    if off == "contrato":
        _turn_off(db, env["tid"], "WHATSAPP_COMERCIAL")
    else:
        monkeypatch.setattr(modules, "FEATURES_DISABLED", {"WHATSAPP_COMERCIAL"})
    detail = internal(client, "authorize-send", tenant_id=str(env["tid"]), kind="COMMERCIAL").json()["detail"]
    code, words = ("MODULE_NOT_ENABLED", "plan") if off == "contrato" else ("FEATURE_IN_DEVELOPMENT", "desarrollo")
    assert detail["code"] == code and words in detail["message"]


def test_la_encuesta_que_ya_salio_se_contesta_sin_el_modulo_de_invitados(client, closed, db):  # noqa: F811
    sid = next(i["survey_id"] for i in due(client) if i["phone"] == LOPEZ)
    _turn_off(db, closed["tid"], "WHATSAPP_INVITADOS")
    assert survey_tap(client, closed, LOPEZ, f"enc:{sid}:salon:5").status_code == 200
    assert authorize_survey(client, closed, sid, "ANSWER").status_code == 200
    assert authorize_survey(client, closed, sid).status_code == 403  # las que no han salido no salen
    _turn_off(db, closed["tid"], "WHATSAPP_INVITADOS", "WHATSAPP_COMERCIAL")
    assert authorize_survey(client, closed, sid, "ANSWER").status_code == 403


# ---------- #89 ----------
def test_el_pase_no_corta_los_textos_largos(monkeypatch):
    drawn, real = [], passes.ImageDraw.ImageDraw.text

    def text(self, xy, value, *a, font=None, **k):
        drawn.append((value, xy[0] + self.textlength(value, font=font), self.im.size[0]))
        return real(self, xy, value, *a, font=font, **k)

    monkeypatch.setattr(passes.ImageDraw.ImageDraw, "text", text)
    title = "Boda de María Fernanda Villarreal Cantú y Juan Sebastián de la Garza Elizondo"
    name = "Familia Hernández-Montemayor Rodríguez de San Miguel"
    counts = "3 × Filete de res en salsa de vino tinto, 2 × Salmón a las finas hierbas, 4 × Menú infantil con papas"
    png = passes.pass_image("v1.a.b.c", name, 9, counts, "Mesa 12", title)
    said = " ".join(v for v, *_ in drawn)
    for whole in (title, f"{name} · 9 pases", counts, "Mesa 12"):
        assert whole in said
    assert all(right <= width for _, right, width in drawn)
    assert Image.open(BytesIO(png)).size[0] >= 640


def test_el_anfitrion_no_recibe_las_etapas_ni_los_limites(client, make_user, db):
    admin, h_admin = make_user(role=UserRole.ADMIN)
    _, h = make_user(role=UserRole.HOST, tenant=db.get(Tenant, admin.tenant_id))
    host, staff = (client.get("/api/v1/me", headers=x).json()["tenant"] for x in (h, h_admin))
    assert (host["limits"], host["stage_labels"], host["contracted_modules"]) == ({}, {}, [])
    assert host["event_types"] and host["modules"] and host["brand"] and host["timezone"]
    assert staff["limits"] and staff["stage_labels"] and staff["contracted_modules"]


def test_intercambiar_los_sku_de_dos_conceptos(client, owner, company):  # noqa: F811
    tid = company(template="BODAS_GALAS")
    a, b = _config(client, owner, tid)["catalog"][:2]
    r = client.patch(f"{P}/tenants/{tid}/config", headers=owner, json={"catalog": [{"id": a["id"], "sku": b["sku"]}, {"id": b["id"], "sku": a["sku"]}]})
    assert r.status_code == 200, r.text
    after = {i["id"]: i["sku"] for i in r.json()["catalog"]}
    assert (after[a["id"]], after[b["id"]]) == (b["sku"], a["sku"])


def test_la_lista_muestra_el_total_vigente_de_un_borrador(client, env, db):  # noqa: F811
    lead = client.post("/api/v1/crm/leads", json={"first_name": "Eva", "phone": "8112340099"}, headers=env["h"]).json()
    q = client.post("/api/v1/quotations", json={"lead_id": lead["id"]}, headers=env["h"]).json()
    client.patch(f"/api/v1/quotations/{q['id']}", json={"guest_count": 100}, headers=env["h"])
    client.post(f"/api/v1/quotations/{q['id']}/items", json={"catalog_item_id": env["items"][0]["id"], "quantity": 100}, headers=env["h"])
    rules = db.scalar(select(BusinessRules).where(BusinessRules.tenant_id == env["tid"]))
    rules.tax_percentage = 0
    db.commit()
    [row] = client.get("/api/v1/quotations", headers=env["h"]).json()
    assert float(row["total"]) == 8500
    assert row["total"] == client.get(f"/api/v1/quotations/{q['id']}", headers=env["h"]).json()["total"]


# ---------- #61 ----------
def test_el_calendario_trae_las_horas_de_apartado_de_las_reglas(client, env, db):  # noqa: F811
    client.get("/api/v1/business-rules", headers=env["h"])
    rules = db.scalar(select(BusinessRules).where(BusinessRules.tenant_id == env["tid"]))
    rules.tentative_hold_hours = 24
    db.commit()
    assert client.get("/api/v1/calendar?month=2027-03", headers=env["h"]).json()["hold_hours"] == 24


# ---------- #87 ----------
def test_sin_conexiones_libres_contesta_503_y_dice_que_reintente(client, make_user):
    _, h = make_user(role=UserRole.ADMIN)

    def exhausted():
        raise PoolTimeout("QueuePool limit reached")
        yield

    app.dependency_overrides[get_db] = exhausted
    try:
        r = client.get("/api/v1/me", headers=h)
    finally:
        app.dependency_overrides.pop(get_db)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "BUSY" and int(r.headers["Retry-After"]) >= 1


def test_hay_una_conexion_por_cada_hilo_que_atiende_peticiones():
    assert engine.pool.size() + engine.pool._max_overflow >= 40 and engine.pool.timeout() <= 10
