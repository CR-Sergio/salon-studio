"""DEC 05/11/2026: zona horaria por tenant. A las 23:30 en México (05:30 UTC del día siguiente) sigue siendo "hoy" en México."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app import clock
from app.models import Quotation, Tenant
from tests.test_commercial_flow import Q, env  # noqa: F401  (fixture)

MX_2330 = datetime(2026, 11, 6, 5, 30, tzinfo=timezone.utc)  # = 05/11/2026 23:30 en America/Mexico_City
HOY_MX = date(2026, 11, 5)


@pytest.fixture
def a_las_2330(monkeypatch):
    monkeypatch.setattr(clock, "now_utc", lambda: MX_2330)


def test_hoy_del_tenant_no_es_el_de_utc(a_las_2330, db):
    assert MX_2330.date() == date(2026, 11, 6)  # en UTC ya es mañana…
    assert clock.today_in("America/Mexico_City") == HOY_MX  # …en México todavía no
    t = Tenant(name="T", timezone="America/Tijuana")
    db.add(t)
    db.commit()
    assert clock.tenant_today(db, t.id) == HOY_MX  # 21:30 en Tijuana


def test_vigencia_pagos_y_cupones_a_las_2330(a_las_2330, client, env, db):  # noqa: F811
    h, h_admin = env["h"], env["h_admin"]
    lead, q = env["quotation"](day="2027-03-20", send=False)
    assert q["valid_until"] == "2026-11-12"  # 05/11 + 7 días, no 06/11 + 7

    # un cupón que vence "hoy" en México sigue siendo válido a las 23:30
    client.post("/api/v1/coupons", json={"code": "HOY", "discount_percentage": "5", "valid_until": "2026-11-05"}, headers=h_admin)
    assert client.patch(f"{Q}/{q['id']}", json={"coupon_code": "HOY"}, headers=h).status_code == 200

    q = client.post(f"{Q}/{q['id']}/send", headers=h).json()
    assert q["valid_until"] == "2026-11-12"

    # una propuesta que vence hoy no está vencida a las 23:30
    row = db.get(Quotation, __import__("uuid").UUID(q["id"]))
    row.valid_until = HOY_MX
    db.commit()
    assert client.post(f"{Q}/{q['id']}/accept", headers=h).json()["status"] == "ACCEPTED"

    # pago sin fecha: hoy en México; mañana (aunque en UTC ya sea mañana): rechazado
    r = client.post(f"{Q}/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": "100", "paid_at": "2026-11-06"}, headers=h)
    assert r.status_code == 422 and "futuro" in r.json()["detail"]
    q = client.post(f"{Q}/{q['id']}/payments", json={"kind": "DEPOSIT", "amount": "100"}, headers=h).json()
    assert q["payments"][0]["paid_at"] == "2026-11-05"


def test_esquema_de_pagos_usa_el_hoy_del_tenant(a_las_2330, client, env):  # noqa: F811
    """El 2.º pago que vence justo 'hoy' en México no se recorre a 'mañana' UTC."""
    _, q = env["quotation"](day=(HOY_MX + timedelta(days=90)).isoformat())
    second = q["breakdown"]["payments"][1]
    assert (second["due_date"], second["due_adjusted"]) == ("2026-11-05", False)


def test_dashboard_usa_el_mes_del_tenant(monkeypatch, client, env):  # noqa: F811
    # 30/11/2026 23:30 en México = 01/12/2026 05:30 UTC: el mes por defecto sigue siendo noviembre
    monkeypatch.setattr(clock, "now_utc", lambda: datetime(2026, 12, 1, 5, 30, tzinfo=timezone.utc))
    assert client.get("/api/v1/dashboard/summary", headers=env["h"]).json()["month"] == "2026-11"


def test_la_bitacora_dice_la_hora_del_salon_no_utc(client, make_user):
    """La hora que ve el usuario (A03) es la del salón: 18:00 en México son las 00:00 UTC del día siguiente."""
    from tests.test_leads import NEW_LEAD
    _, h = make_user()
    lead = client.post("/api/v1/crm/leads", json=NEW_LEAD, headers=h).json()
    when = datetime(2027, 1, 16, 0, 0, tzinfo=timezone.utc)  # 15/01/2027 18:00 en America/Mexico_City
    client.post(f"/api/v1/crm/leads/{lead['id']}/appointments", json={"title": "Recorrido", "scheduled_at": when.isoformat()}, headers=h)
    text = next(a["description"] for a in client.get(f"/api/v1/crm/leads/{lead['id']}/activity", headers=h).json()
                if a["kind"] == "APPOINTMENT")
    assert "15/01/2027 18:00" in text and "UTC" not in text


def _code_nodes():
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    for path in [*(root / "app").rglob("*.py"), *(root.parent / "whatsapp-broker" / "app").rglob("*.py")]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                and n.body and isinstance(n.body[0], ast.Expr)}
        for node in ast.walk(tree):
            yield path.relative_to(root.parent), node, id(node) in docs


def test_ningun_texto_para_el_usuario_dice_utc_ni_usa_la_zona_del_servidor():
    """Lo que ve el usuario (bitácora, mensajes del bot, errores) va en la zona del salón: clock.tenant_zone."""
    import ast
    import re
    found = [f"{p}:{n.lineno}: {n.value!r}" for p, n, doc in _code_nodes()
             if isinstance(n, ast.Constant) and isinstance(n.value, str) and not doc and re.search(r"\bUTC\b", n.value)]
    found += [f"{p}:{n.lineno}: .astimezone() sin zona (es la del servidor)" for p, n, _ in _code_nodes()
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "astimezone" and not n.args]
    assert found == [], "Convierte con clock.tenant_zone(db, tenant_id):\n" + "\n".join(found)
