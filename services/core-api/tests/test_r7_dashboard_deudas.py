"""Issue 101 · A01 (DEC "Diseño del Sprint 4" · Operativo §3.1): el Dashboard no esconde deudas ni eventos."""
import uuid
from datetime import timedelta

from app.models import Event, Quotation
from tests.test_commercial_flow import Q, env  # noqa: F401  (fixture)
from tests.test_dashboard import D, _confirm, hoy


def _alerts(client, h):
    return [(a["event_title"], a["installment"], a["amount_due"], a["overdue"]) for a in client.get(D, headers=h).json()["payment_alerts"]]


def test_avisa_cada_parcialidad_pendiente_que_ya_vence(client, env):  # noqa: F811
    h = env["h"]
    _, q = env["quotation"]("Ana", (hoy() + timedelta(days=10)).isoformat())
    _confirm(client, h, q)
    assert _alerts(client, h) == [("Ana", "2.º pago", "46400.00", False), ("Ana", "Liquidación", "34800.00", False)]
    client.post(f"{Q}/{q['id']}/payments", json={"kind": "SECOND", "amount": "10000"}, headers=h)
    assert _alerts(client, h) == [("Ana", "2.º pago", "36400.00", False), ("Ana", "Liquidación", "34800.00", False)]


def test_una_deuda_no_caduca_a_los_60_dias(client, env, db):  # noqa: F811
    h = env["h"]
    past = hoy() - timedelta(days=75)
    for days, name in ((10, "Debe"), (11, "Pagado")):
        _, q = env["quotation"](name, (hoy() + timedelta(days=days)).isoformat())
        _confirm(client, h, q)
        if name == "Pagado":
            client.post(f"{Q}/{q['id']}/payments", json={"kind": "FINAL", "amount": "81200"}, headers=h)
        quotation = db.get(Quotation, uuid.UUID(q["id"]))
        payments = [{**p, "due_date": past.isoformat() if p["due_date"] else None} for p in quotation.breakdown_json["payments"]]
        quotation.breakdown_json = {**quotation.breakdown_json, "payments": payments}
        stored = db.query(Event).filter(Event.quotation_id == quotation.id).one()
        stored.event_date = past + timedelta(days=days)
    db.commit()
    assert _alerts(client, h) == [("Debe", "2.º pago", "46400.00", True), ("Debe", "Liquidación", "34800.00", True)]


def test_el_total_de_proximos_eventos_no_se_corta_en_8(client, env):  # noqa: F811
    h = env["h"]
    for i in range(9):
        _, q = env["quotation"](f"Evento {i}", (hoy() + timedelta(days=100 + i)).isoformat())
        _confirm(client, h, q)
    r = client.get(D, headers=h).json()
    assert (len(r["upcoming_events"]), r.get("upcoming_total")) == (8, 9)
