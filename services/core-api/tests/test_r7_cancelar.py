"""Issue 99: cancelar y cerrar guardan el monto que se confirmó en pantalla (Operativo §2.6, §3.1 · P-42)."""
from app.models import CancelNotice, Event, EventStatus
from sqlalchemy import func, select
from tests.test_sprint11 import env  # noqa: F401 · fixture
from tests.test_sprint11b import at, cancel, fresh, freeze, life, url  # noqa: F401 · fixtures


def seen(client, life):
    quote = client.get(url(life, "cancellation"), headers=life["h"]).json()
    return {"paid_total": quote["paid_total"], "refund_amount": quote["refund_amount"]}


def rejected_cancel(client, life, db, shown):
    r = cancel(client, life, shown=shown, notify_guests=True)
    assert (r.status_code, r.json().get("detail", {}).get("code")) == (409, "REFUND_CHANGED"), r.json()
    assert fresh(db, Event, life["eid"]).status == EventStatus.CONFIRMED
    assert life["cancel_jobs"] == [] and db.scalar(select(func.count()).select_from(CancelNotice)) == 0


def test_no_cancela_si_entro_un_pago_despues_de_mostrar_el_reembolso(client, life, db):
    shown = seen(client, life)
    assert client.post(f"/api/v1/quotations/{life['q']}/payments", json={"kind": "FINAL", "amount": "30000"}, headers=life["h"]).status_code == 201
    rejected_cancel(client, life, db, shown)
    now = seen(client, life)
    r = cancel(client, life, shown=now)
    assert r.status_code == 200 and r.json()["refund_amount"] == now["refund_amount"] != shown["refund_amount"]


def test_no_cancela_si_cambio_la_politica(client, life, db):
    shown = seen(client, life)
    rules = client.get("/api/v1/business-rules", headers=life["h"]).json()
    rules.pop("updated_at")
    rules["cancellation_policy_json"] = [{"min_days_before": 0, "refund_percentage": "0"}]
    assert client.put("/api/v1/business-rules", json=rules, headers=life["h"]).status_code == 200
    rejected_cancel(client, life, db, shown)


def test_no_cierra_con_un_total_distinto_del_mostrado(client, life, db, freeze):  # noqa: F811
    freeze(at(life["day"], 22))
    item = client.post("/api/v1/catalog/items", json={"category": "BEBIDAS", "item_name": "Hora extra", "sku": "R7H", "charge_unit": "POR_HORA",
                                                      "unit_price": "1000"}, headers=life["h"]).json()
    extras = [{"catalog_item_id": item["id"], "quantity": "3"}]

    def preview():
        return client.post(url(life, "closure/preview"), json={"attendance": 100, "extras": extras}, headers=life["h"]).json()["total"]

    def confirm(total):
        return client.post(url(life, "close"), json={"attendance": 100, "extras": extras, "total": total}, headers=life["h"])

    shown = preview()
    assert client.patch(f"/api/v1/catalog/items/{item['id']}", json={"unit_price": "9000"}, headers=life["h"]).status_code == 200
    r = confirm(shown)
    assert (r.status_code, r.json().get("detail", {}).get("code")) == (409, "TOTAL_CHANGED"), r.json()
    assert fresh(db, Event, life["eid"]).status == EventStatus.CONFIRMED
    now = preview()
    r = confirm(now)
    assert r.status_code == 200 and r.json()["closure"]["total"] == now != shown
