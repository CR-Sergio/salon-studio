"""Dashboard A01 · definiciones de DEC "Diseño del Sprint 4"."""
import uuid
from datetime import date, timedelta

from sqlalchemy.orm.attributes import flag_modified

from app.clock import DEFAULT_TIMEZONE, today_in
from app.models import Quotation, UserRole
from tests.test_commercial_flow import Q, env  # noqa: F401  (fixture)

D = "/api/v1/dashboard/summary"

def hoy():
    return today_in(DEFAULT_TIMEZONE)  # el hoy del tenant (México), no el del sistema


def _confirm(client, h, q, amount="34800", paid_at=None):
    client.post(f"{Q}/{q['id']}/accept", headers=h)
    body = {"kind": "DEPOSIT", "amount": amount, **({"paid_at": paid_at} if paid_at else {})}
    return client.post(f"{Q}/{q['id']}/payments", json=body, headers=h).json()


def test_resumen_del_dashboard(client, env, db, make_user):  # noqa: F811
    h = env["h"]
    far = (hoy() + timedelta(days=200)).isoformat()
    near = (hoy() + timedelta(days=20)).isoformat()
    _, qa = env["quotation"]("Ana", far)
    _, qb = env["quotation"]("Beto", near)
    lead_c, _ = env["quotation"]("Carla", (hoy() + timedelta(days=300)).isoformat())
    client.patch(f"/api/v1/crm/leads/{lead_c['id']}/stage", json={"stage": "LOST"}, headers=h)
    env["quotation"]("Diego", (hoy() + timedelta(days=400)).isoformat(), send=False)  # sigue activo

    _confirm(client, h, qa)
    last_month = (hoy().replace(day=1) - timedelta(days=1)).isoformat()
    _confirm(client, h, qb, paid_at=last_month)

    r = client.get(D, headers=h).json()
    assert (r["leads_active"], r["won"], r["lost"]) == (1, 2, 1)
    assert r["leads_new_7d"] == 4
    assert r["conversion_rate"] == "66.7"  # 2 / (2 + 1)
    assert (r["deposits_month"], r["deposits_prev_month"]) == ("34800.00", "34800.00")
    assert [e["title"] for e in r["upcoming_events"]] == ["Beto", "Ana"]  # por fecha
    assert {e["payment_status"] for e in r["upcoming_events"]} == {"Anticipo recibido"}

    # Beto (evento en 20 días): su 2.º pago venció "hoy" al cotizar → alerta del 2.º pago (40% de 116,000)
    alert = next(a for a in r["payment_alerts"] if a["event_title"] == "Beto")
    assert (alert["installment"], alert["amount_due"], alert["overdue"], alert["days"]) == ("2.º pago", "46400.00", False, 0)
    assert all(a["event_title"] != "Ana" for a in r["payment_alerts"])  # su 2.º pago aún no se acerca

    # si ya pasó la fecha, la alerta es de pago vencido
    q = db.get(Quotation, uuid.UUID(qb["id"]))
    q.breakdown_json["payments"][1]["due_date"] = (hoy() - timedelta(days=3)).isoformat()
    flag_modified(q, "breakdown_json")
    db.commit()
    alert = next(a for a in client.get(D, headers=h).json()["payment_alerts"] if a["event_title"] == "Beto")
    assert (alert["overdue"], alert["days"]) == (True, 3)

    # pagar el 2.º pago quita la alerta y cambia el estado
    client.post(f"{Q}/{qb['id']}/payments", json={"kind": "SECOND", "amount": "46400"}, headers=h)
    r = client.get(D, headers=h).json()
    beto_alerts = [a for a in r["payment_alerts"] if a["event_title"] == "Beto"]
    assert all(a["installment"] == "Liquidación" for a in beto_alerts)  # solo queda la liquidación (vence en 5 días)
    assert next(e for e in r["upcoming_events"] if e["title"] == "Beto")["payment_status"] == "2.º pago recibido"

    # eventos del mes pedido, por tipo
    month = near[:7]
    r = client.get(f"{D}?month={month}", headers=h).json()
    assert r["events_month"] >= 1 and r["events_month_by_type"].get("BODA", 0) >= 1

    # aislamiento y validación
    _, h_other = make_user(role=UserRole.ADMIN)
    other = client.get(D, headers=h_other).json()
    assert (other["leads_active"], other["upcoming_events"], other["deposits_month"]) == (0, [], "0")
    assert client.get(f"{D}?month=2026-13", headers=h).status_code == 422
    assert client.get(f"{D}?month=noviembre", headers=h).status_code == 422


def test_el_recinto_activo_filtra_los_kpi(client, env, make_user):  # noqa: F811
    """A01 respeta el "Recinto activo" de la barra: leads por recinto preferido; eventos, anticipos y alertas por recinto."""
    from tests.test_leads import NEW_LEAD
    h = env["h"]
    _, qa = env["quotation"]("Ana", (hoy() + timedelta(days=20)).isoformat())
    _confirm(client, h, qa)
    jardin = client.post("/api/v1/locations", json={"name": "Jardín"}, headers=env["h_admin"]).json()
    client.post("/api/v1/crm/leads", json={**NEW_LEAD, "phone": "8187654321", "preferred_location_id": jardin["id"]}, headers=h)

    todo = client.get(D, headers=h).json()
    salon = client.get(D, params={"location_id": env["loc"]["id"]}, headers=h).json()
    solo_jardin = client.get(D, params={"location_id": jardin["id"]}, headers=h).json()
    assert (todo["leads_active"], todo["won"], len(todo["upcoming_events"])) == (1, 1, 1)
    assert (salon["leads_active"], salon["won"], len(salon["upcoming_events"]), salon["deposits_month"]) == (0, 1, 1, todo["deposits_month"])
    assert (solo_jardin["leads_active"], solo_jardin["won"], solo_jardin["events_month"], solo_jardin["upcoming_events"]) == (1, 0, 0, [])
    assert solo_jardin["deposits_month"] in ("0", "0.00")
    _, h_otro = make_user()
    assert client.get(D, params={"location_id": jardin["id"]}, headers=h_otro).status_code == 404  # recinto de otro salón
