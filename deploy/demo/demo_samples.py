"""Datos de muestra de la demo (MrM 25/12/2026): invitados, mesas y pases en la boda de Fernanda, y una boda que siempre cae hoy
para probar la recepción. Usa la API, como lo haría Mariana: pasa por las mismas reglas que las pantallas.

Se cargan una sola vez (/data/demo-muestras.json); después no se toca lo que cambien quienes prueban, salvo la boda de hoy: cada
día a las 5:00 vuelve a empezar con la fecha del día.
"""
import io
import json
import logging
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
from openpyxl import Workbook
from sqlalchemy import delete, select, update

from app import clock
from app.db import SessionLocal
from app.models import (CancelNotice, CheckIn, Event, EventDetails, EventStatus, Lead, Payment, PaymentKind, Quotation, SurveyResponse, User)
from app.security import create_token

STATE = Path("/data/demo-muestras.json")
API, BROKER = "http://127.0.0.1:8000/api/v1", "http://127.0.0.1:8003/health"
MANAGER, VENUE = "mariana@salon-studio.example", "Salón Gran Imperial"
STARTS_AT = 5  # la fiesta de anoche sigue abierta de madrugada
RES, SALMON, VEGANO = "RES", "SALMON", "VEGANO"
MENU = [{"code": RES, "name": "Medallón de Res al Oporto", "button": "Res"},
        {"code": SALMON, "name": "Salmón Glaseado Cítrico", "button": "Salmón"},
        {"code": VEGANO, "name": "Risotto de Hongos Silvestres", "button": "Vegano"}]
YES, NO, WAITING = "CONFIRM", "DECLINE", None
log = logging.getLogger("uvicorn.error")

# nombre, grupo, mesa, pases, respuesta, platillo, otros datos de la fila
FERNANDA = [
    ("Familia Garza Lozano", "Familia de la novia", 1, 6, YES, RES, {}),
    ("Abuelos Garza", "Familia de la novia", 1, 2, YES, SALMON, {"allergies": "Mariscos"}),
    ("Familia Garza Villarreal", "Familia de la novia", 2, 5, YES, RES, {"needs_high_chair": True}),
    ("Tía Patricia Lozano", "Familia de la novia", 2, 3, YES, VEGANO, {}),
    ("Familia Sada Treviño", "Familia del novio", 3, 6, YES, RES, {}),
    ("Abuela Consuelo Sada", "Familia del novio", 3, 1, YES, SALMON, {"allergies": "Nuez"}),
    ("Familia Sada Elizondo", "Familia del novio", 4, 4, YES, SALMON, {}),
    ("Ximena Cantú", "Amigas de la novia", 5, 2, YES, VEGANO, {}),
    ("Regina Montemayor", "Amigas de la novia", 5, 2, YES, SALMON, {}),
    ("Paola Guajardo", "Amigas de la novia", 5, 1, WAITING, None, {}),
    ("Diego Zambrano", "Amigos del novio", 6, 2, YES, RES, {}),
    ("Santiago Leal", "Amigos del novio", 6, 2, YES, RES, {}),
    ("Emiliano Garza", "Amigos del novio", 6, 1, NO, None, {}),
    ("Equipo Marketing Alfa", "Trabajo", 7, 8, WAITING, None, {}),
    ("Laura Benavides", "Trabajo", None, 2, YES, VEGANO, {"allergies": "Gluten"}),
    ("Mauricio Páez", "Trabajo", None, 2, WAITING, None, {}),
    ("Familia Elizondo Ríos", "Vecinos", None, 4, YES, RES, {}),
    ("Andrea Salinas", "Vecinos", None, 2, NO, None, {}),
]
TODAY = [
    ("Familia Treviño Garza", "Familia de la novia", 1, 5, YES, RES, {}),
    ("Abuelos Treviño", "Familia de la novia", 1, 2, YES, SALMON, {"allergies": "Mariscos"}),
    ("Familia Cantú Leal", "Familia del novio", 2, 4, YES, RES, {"needs_high_chair": True}),
    ("Tío Ernesto Cantú", "Familia del novio", 2, 2, YES, SALMON, {}),
    ("Valentina Ortiz", "Amigos", 3, 2, YES, VEGANO, {"allergies": "Nuez"}),
    ("Rodrigo Maldonado", "Amigos", 3, 1, YES, RES, {}),
    ("Sofía y Luis Ibarra", "Amigos", 3, 2, YES, SALMON, {}),
    ("Carolina Mireles", "Trabajo", 4, 2, YES, RES, {}),
    ("Jorge Alanís", "Trabajo", 4, 1, WAITING, None, {}),
    ("Familia Peña", "Trabajo", 4, 3, NO, None, {}),
]
ALREADY_IN = {"Abuelos Treviño": 2, "Familia Cantú Leal": 3, "Rodrigo Maldonado": 1}  # llegaron antes de que empiece la prueba
WITH_FRESH_PASS = ("Familia Treviño Garza", "Valentina Ortiz", "Sofía y Luis Ibarra")  # el enlace de la imagen dura 24 h


class Api:
    def __init__(self) -> None:
        with SessionLocal() as db:
            token = create_token(db.scalar(select(User).where(User.email == MANAGER)))
        self.http = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {token}"}, timeout=60)

    def __call__(self, method: str, path: str, **kw):
        r = self.http.request(method, path, **kw)
        if r.is_error:
            raise RuntimeError(f"{method} {path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.content else None


def keep_ready() -> None:
    """Hilo de fondo: carga las muestras cuando ya contestan la API y el broker, y cuida que la boda de hoy siga siendo hoy."""
    while True:
        while not _broker_up():
            time.sleep(3)
        wait = 600
        try:
            state = json.loads(STATE.read_text()) if STATE.exists() else {}
            if not state.get("fernanda"):
                _load_fernanda(Api())
                _save(state, fernanda=True)
            _today(state)
        except Exception:  # la demo sirve sin las muestras: se anota y se vuelve a intentar
            log.exception("Muestras de la demo: no se pudieron preparar; se reintenta en un minuto")
            wait = 60
        time.sleep(wait)


def _broker_up() -> bool:
    try:
        return httpx.get(BROKER, timeout=5).is_success
    except httpx.HTTPError:
        return False


def _save(state: dict, **new) -> None:
    state.update(new)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)


def _party_day(tz) -> date:
    return (clock.now_utc().astimezone(tz) - timedelta(hours=STARTS_AT)).date()


def _load_fernanda(api: Api) -> None:
    event = next((e for e in api("GET", "/events") if e["title"].startswith("Fernanda Garza") and e["status"] == "CONFIRMED"), None)
    if event is None or api("GET", f"/events/{event['id']}/guests"):
        return  # alguien ya trabajó en ella: no se mezcla
    _fill(api, event, "Fernanda y Rodrigo", FERNANDA, 8155550100, tables=8, deadline_days=30)


def _today(state: dict) -> None:
    api = Api()
    with SessionLocal() as db:
        manager = db.scalar(select(User).where(User.email == MANAGER))
        day = _party_day(clock.tenant_zone(db, manager.tenant_id))
    if "today" not in state:
        _save(state, today=_confirmed_wedding(api, day))
    event_id = state["today"]
    if not state.get("today_loaded"):
        event = next(e for e in api("GET", "/events") if e["id"] == event_id)
        if not api("GET", f"/events/{event_id}/guests"):
            _fill(api, event, "Daniela y Emilio", TODAY, 8155550200, tables=5, deadline_days=0)
        _arrive(api, event_id)
        _save(state, today_loaded=True, day=day.isoformat())
    elif state.get("day") != day.isoformat():
        if _restart(uuid.UUID(event_id), day):
            _arrive(api, event_id)
            for guest in api("GET", f"/events/{event_id}/guests"):
                if guest["first_name"] in WITH_FRESH_PASS and guest["rsvp_status"] == "CONFIRMED":
                    api("POST", f"/events/{event_id}/guests/{guest['id']}/pass")
        _save(state, day=day.isoformat())


def _confirmed_wedding(api: Api, day: date) -> str:
    """El camino completo: cliente, cotización enviada y aceptada, y anticipo, que confirma el evento."""
    lead = api("POST", "/crm/leads", json={"first_name": "Daniela Treviño", "last_name": "& Emilio Cantú", "phone": "+528155550199", "event_type": "BODA",
                                           "guest_count": 60, "tentative_date": day.isoformat()})
    venue = next(x for x in api("GET", "/locations") if x["name"] == VENUE)
    items = {x["sku"]: x["id"] for x in api("GET", "/catalog/items")}
    quote = f"/quotations/{api('POST', '/quotations', json={'lead_id': lead['id']})['id']}"
    api("PATCH", quote, json={"event_date": day.isoformat(), "location_id": venue["id"], "guest_count": 60})
    for sku, quantity in (("REN-SGI-01", 1), ("BAN-GAL-04", 60), ("BEB-BLP-08", 60)):
        api("POST", f"{quote}/items", json={"catalog_item_id": items[sku], "quantity": quantity})
    api("POST", f"{quote}/send")
    first = api("POST", f"{quote}/accept")["breakdown"]["payments"][0]
    return api("POST", f"{quote}/payments", json={"kind": "DEPOSIT", "amount": first["amount"]})["event_id"]


def _fill(api: Api, event: dict, hosts: str, rows: list[tuple], first_phone: int, tables: int, deadline_days: int) -> None:
    at = f"/events/{event['id']}"
    api("PUT", f"{at}/details", json={
        "host_names": hosts, "reception_time": "19:00:00", "dress_code": "Formal", "parking": "Valet parking en la entrada principal", "menu_options": MENU,
        "rsvp_deadline": (date.fromisoformat(event["event_date"]) - timedelta(days=deadline_days)).isoformat()})
    api("PUT", f"{at}/layout", json=_floor_plan(tables, api("GET", f"{at}/layout")["version"]))
    api("POST", f"{at}/guests/import", files={"file": ("invitados.xlsx", _sheet(rows, first_phone))})
    api("POST", f"{at}/invitations/send")
    ids = {g["first_name"]: g["id"] for g in api("GET", f"{at}/guests")}
    for name, _, _, _, answer, dish, extra in rows:
        if extra:
            api("PATCH", f"{at}/guests/{ids[name]}", json=extra)
        if answer:
            api("POST", f"{at}/guests/{ids[name]}/rsvp", json={"action": answer, "dish": dish})


def _sheet(rows: list[tuple], first_phone: int) -> bytes:
    book = Workbook()
    book.active.append(["nombre", "teléfono", "grupo", "mesa", "pases"])
    for i, (name, group, table, people, *_) in enumerate(rows):
        book.active.append([name, f"+52{first_phone + i}", group, table, people])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _floor_plan(tables: int, version: int) -> dict:
    """Recinto de 30 × 18 m: mesas redondas a los lados de la pista y mesa de honor al frente."""
    spots = [(x, y) for y in (6, 10, 14) for x in (8.5, 21.5, 4, 26)]
    rounds = [{"number": n, "shape": "ROUND", "x_m": x, "y_m": y, "length_m": 1.8, "width_m": 1.8, "rotation_deg": 0, "seats": 10}
              for n, (x, y) in enumerate(spots[:tables], 1)]
    honor = {"number": tables + 1, "name": "Mesa de honor", "shape": "VIP", "x_m": 15, "y_m": 2, "length_m": 4, "width_m": 1, "rotation_deg": 0, "seats": 12}
    elements = [("DANCE_FLOOR", "Pista de baile", 15, 9, 6, 6), ("STAGE", "Escenario", 15, 15.5, 7, 3),
                ("BAR", "Barra", 27.5, 2, 3, 1), ("ENTRANCE", "Entrada", 2, 17.4, 2.5, 0.6)]
    return {"version": version, "tables": [*rounds, honor], "elements": [
        {"kind": k, "name": name, "x_m": x, "y_m": y, "length_m": length, "width_m": width, "rotation_deg": 0} for k, name, x, y, length, width in elements]}


def _arrive(api: Api, event_id: str) -> None:
    ids = {g["first_name"]: g["id"] for g in api("GET", f"/events/{event_id}/guests")}
    now = datetime.now(timezone.utc).isoformat()
    api("POST", f"/events/{event_id}/check-ins", json={"device_id": str(uuid.uuid4()), "voids": [], "entries": [
        {"id": str(uuid.uuid4()), "guest_id": ids[name], "people": people, "method": "QR", "gate": "Puerta principal", "entered_at": now}
        for name, people in ALREADY_IN.items() if name in ids]})


def _restart(event_id: uuid.UUID, day: date) -> bool:
    """La boda de hoy vuelve a empezar: fecha nueva, abierta y sin entradas, cierre, cancelación ni encuesta. Los pases siguen valiendo."""
    with SessionLocal() as db:
        event = db.scalar(select(Event).where(Event.id == event_id).with_for_update())
        if event is None or db.scalar(select(Event.id).where(Event.id != event.id, Event.location_id == event.location_id, Event.event_date == day,
                                                             Event.status != EventStatus.CANCELLED)):
            log.warning("Muestras de la demo: la boda de hoy no se movió; ya no existe o el salón tiene otro evento este día")
            return False
        for table in (CheckIn, CancelNotice, SurveyResponse):
            db.execute(delete(table).where(table.event_id == event.id))
        for name in ("cancelled_at", "cancelled_by", "cancel_reason", "cancel_days_before", "refund_percentage", "paid_total_at_cancel", "refund_amount",
                     "notify_guests", "closed_at", "closed_by", "closure_json", "survey_due_at", "guest_data_purged_at"):
            setattr(event, name, None)
        event.status, event.event_date = EventStatus.CONFIRMED, day
        db.execute(update(EventDetails).where(EventDetails.event_id == event.id).values(rsvp_deadline=day))
        quote = db.get(Quotation, event.quotation_id)
        quote.event_date = day
        db.execute(update(Lead).where(Lead.id == quote.lead_id).values(tentative_date=day))
        db.execute(delete(Payment).where(Payment.quotation_id == quote.id, Payment.kind == PaymentKind.REFUND))
        db.commit()
        return True
