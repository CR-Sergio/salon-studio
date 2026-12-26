"""#103 · Archivar libera los apartados del lead, y ni archivar ni "Perdido" se cruzan con un cobro o un apartado en curso.

Operativo §2.1 (disponibilidad), §2.3 (anticipo) · DEC 04/11/2026 (borrar = archivar), P-6.
"""
import threading
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import DateHold, HoldStatus
from app.routers import leads as leads_router
from app.routers import quotations as quotations_router
from tests.test_commercial_flow import Q, env  # noqa: F401  (fixture)

L = "/api/v1/crm/leads"
ANTICIPO = {"kind": "DEPOSIT", "amount": "34800"}


def cruzar(monkeypatch, modulo, nombre, primera, segunda, antes=None):
    """Detiene a `primera` al llegar a `modulo.nombre`, lanza `segunda` y luego la deja seguir."""
    real = getattr(modulo, nombre)
    llego, sigue = threading.Event(), threading.Event()

    def pausa(*args, **kwargs):
        if not llego.is_set():
            if antes:
                antes(*args)
            llego.set()
            sigue.wait(10)
        return real(*args, **kwargs)

    monkeypatch.setattr(modulo, nombre, pausa)
    respuestas = {}
    hilos = [threading.Thread(target=lambda k=k, f=f: respuestas.__setitem__(k, f(TestClient(app))))
             for k, f in (("primera", primera), ("segunda", segunda))]
    hilos[0].start()
    assert llego.wait(10)
    hilos[1].start()
    hilos[1].join(1.5)
    sigue.set()
    for hilo in hilos:
        hilo.join(20)
    return respuestas["primera"].status_code, respuestas["segunda"].status_code


def apartados(db, lead):
    db.rollback()
    return list(db.scalars(select(DateHold.status).where(DateHold.lead_id == uuid.UUID(lead["id"]))))


def test_archivar_libera_el_apartado_y_otro_cliente_puede_apartar(client, env, db):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    assert client.post(f"{Q}/{q['id']}/hold", headers=env["h"]).status_code == 200
    assert client.delete(f"{L}/{lead['id']}", headers=env["h_admin"]).status_code == 204
    _, otra = env["quotation"]("Beto")
    r = client.post(f"{Q}/{otra['id']}/hold", headers=env["h"])
    assert r.status_code == 200, r.text
    assert apartados(db, lead) == [HoldStatus.RELEASED]
    bitacora = client.get(f"{L}/{lead['id']}/activity", headers=env["h"]).json()
    assert any("Liberó el apartado" in a["description"] for a in bitacora)


def test_archivar_mientras_se_aparta_no_deja_la_fecha_bloqueada(env, db, monkeypatch):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    codigos = cruzar(monkeypatch, quotations_router, "ensure_date_free",
                     lambda c: c.post(f"{Q}/{q['id']}/hold", headers=env["h"]),
                     lambda c: c.delete(f"{L}/{lead['id']}", headers=env["h_admin"]))
    assert codigos == (200, 204)
    assert apartados(db, lead) == [HoldStatus.RELEASED]


def test_archivar_mientras_entra_el_anticipo_espera_al_cobro(client, env, db, monkeypatch):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    client.post(f"{Q}/{q['id']}/hold", headers=env["h"])
    client.post(f"{Q}/{q['id']}/accept", headers=env["h"])
    codigos = cruzar(monkeypatch, quotations_router, "ensure_date_free",
                     lambda c: c.post(f"{Q}/{q['id']}/payments", json=ANTICIPO, headers=env["h"]),
                     lambda c: c.delete(f"{L}/{lead['id']}", headers=env["h_admin"]))
    assert codigos == (201, 204)
    assert apartados(db, lead) == [HoldStatus.CONVERTED]


def test_perdido_mientras_se_guarda_el_anticipo_recibe_409(client, env, monkeypatch):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    client.post(f"{Q}/{q['id']}/accept", headers=env["h"])
    codigos = cruzar(monkeypatch, quotations_router, "create_host_access",
                     lambda c: c.post(f"{Q}/{q['id']}/payments", json=ANTICIPO, headers=env["h"]),
                     lambda c: c.patch(f"{L}/{lead['id']}/stage", json={"stage": "LOST"}, headers=env["h"]),
                     antes=lambda db, _: db.flush())  # el lead ya es WON en la base, falta el commit
    assert codigos == (201, 409)
    assert client.get(f"{L}/{lead['id']}", headers=env["h"]).json()["stage"] == "WON"


def test_anticipo_mientras_se_marca_perdido_deja_al_lead_ganado(client, env, monkeypatch):  # noqa: F811
    lead, q = env["quotation"]("Ana")
    client.post(f"{Q}/{q['id']}/accept", headers=env["h"])
    codigos = cruzar(monkeypatch, leads_router, "stage_labels_of",
                     lambda c: c.patch(f"{L}/{lead['id']}/stage", json={"stage": "LOST"}, headers=env["h"]),
                     lambda c: c.post(f"{Q}/{q['id']}/payments", json=ANTICIPO, headers=env["h"]))
    assert codigos == (200, 201)
    final = client.get(f"{L}/{lead['id']}", headers=env["h"]).json()
    assert (final["stage"], final["event"]["status"]) == ("WON", "CONFIRMED")


def test_apartar_una_cotizacion_nueva_mientras_se_archiva_recibe_409(client, env, db, monkeypatch):  # noqa: F811
    lead, _ = env["quotation"]("Ana")

    def cotizar_y_apartar(c):
        nueva = c.post(Q, json={"lead_id": lead["id"]}, headers=env["h"]).json()
        c.patch(f"{Q}/{nueva['id']}", json={"event_date": "2028-03-04", "location_id": env["loc"]["id"]}, headers=env["h"])
        return c.post(f"{Q}/{nueva['id']}/hold", headers=env["h"])

    codigos = cruzar(monkeypatch, leads_router, "release_holds",
                     lambda c: c.delete(f"{L}/{lead['id']}", headers=env["h_admin"]), cotizar_y_apartar)
    assert codigos == (204, 409)
    assert apartados(db, lead) == []
