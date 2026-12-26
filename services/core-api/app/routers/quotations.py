"""Cotizador · SRS §4 QUOTATIONS, §6 Fase 1 · Operativo §2.2 · DEC P-10, P-13, QUOTATION_ITEMS · A06.

Cada cambio recalcula la cotización con las reglas vigentes del tenant (app.pricing). Solo se edita en DRAFT.
Sprint 4 (Operativo §2.2, §2.3 · DEC "Diseño del Sprint 4"): enviar (congela el desglose), vencer, aceptar,
apartar la fecha 48 h, registrar pagos y, al cubrir el anticipo, crear el EVENT y pasar el lead a WON.
"""
import json
import uuid
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock, modules, payments, ratelimit, storage
from app.activity import log
from app.hosts import create_host_access
from app.agenda import active_hold, confirmed_elsewhere, ensure_date_free, lock_lead_holds, release_holds, taken_by_other, taken_by_others
from app.db import get_db
from app.models import (
    AIRenderCache, ChargeUnit, Coupon, DateHold, DecorationCatalog, Event, EventStatus, HoldStatus, Lead, LeadStage, Location, Module, Payment, PaymentKind, Quotation, QuotationItem,
    QuotationStatus, Tenant, User,
)
from app.pdf import quotation_html, to_pdf
from app.pricing import Line, calculate, due_on_acceptance
from app.routers.business_rules import COUNTED_STATUSES, coupon_uses, expire_due_quotations, get_rules
from app.schemas import (
    PaymentIn, PaymentOut, QuotationCreate, QuotationItemIn, QuotationItemOut, QuotationItemUpdate, QuotationOut, QuotationSummary,
    QuotationUpdate,
)
from app.security import crm_user
from app.tenant_settings import brand_of, event_label, public_name, settings_of

router = APIRouter(prefix="/api/v1/quotations", tags=["Cotizador"])


def _reject_archived(db: Session, q: Quotation) -> None:
    if db.scalar(select(Lead.archived_at).where(Lead.id == q.lead_id)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "El lead está archivado")


def _get(db: Session, user: User, quotation_id: uuid.UUID, lock: bool = False, write: bool = False) -> Quotation:
    """`lock`: bloquea la fila hasta el commit, para que dos cambios de estado o pagos simultáneos vayan en fila.
    `write`: el lead archivado solo se consulta (DEC 04/11/2026, borrado de leads = archivado), igual que en leads._editable."""
    query = select(Quotation).where(Quotation.id == quotation_id, Quotation.tenant_id == user.tenant_id)
    q = db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if q is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
    if write:
        _reject_archived(db, q)
    return q


def _draft(q: Quotation) -> Quotation:
    if q.status != QuotationStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se edita una cotización en borrador")
    return q


def _lock_draft(db: Session, user: User, quotation_id: uuid.UUID) -> Quotation:
    get_rules(db, user.tenant_id)  # si faltan las crea con commit: tiene que pasar antes del candado o lo suelta
    return _draft(_get(db, user, quotation_id, lock=True, write=True))


def _items(db: Session, q: Quotation) -> list[QuotationItem]:
    return list(db.scalars(select(QuotationItem).where(QuotationItem.quotation_id == q.id).order_by(QuotationItem.created_at, QuotationItem.id)))


MAX_NUMERIC_12_2 = Decimal("10000000000")


def _recalculate(db: Session, q: Quotation) -> dict:
    """Aplica el motor de reglas y guarda los totales en la cotización (SRS §4: subtotal, discount_amount, total)."""
    rules = get_rules(db, q.tenant_id)
    coupon = db.get(Coupon, q.coupon_id) if q.coupon_id else None
    lines = [Line(i.category.value, i.quantity, i.unit_price) for i in _items(db, q)]
    result = calculate(lines, rules, q.guest_count, q.event_date, coupon.discount_percentage if coupon else None,
                       today=clock.tenant_today(db, q.tenant_id))
    if max(result["subtotal"], result["discount_amount"], result["total"], result["holiday_surcharge"]["amount"], result["tax"]["amount"]) >= MAX_NUMERIC_12_2:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El importe de la cotización excede el máximo permitido")
    q.subtotal, q.discount_amount, q.total = result["subtotal"], result["discount_amount"], result["total"]
    q.surcharge_amount, q.tax_amount = result["holiday_surcharge"]["amount"], result["tax"]["amount"]
    q.breakdown_json = _frozen(result)  # en borrador se reescribe con cada cambio; al enviar queda congelado
    return result


def _event(db: Session, q: Quotation) -> Event | None:
    return db.scalar(select(Event).where(Event.quotation_id == q.id))


def _out(db: Session, q: Quotation, breakdown: dict) -> QuotationOut:
    coupon = db.get(Coupon, q.coupon_id) if q.coupon_id else None
    items = [QuotationItemOut.model_validate(i) for i in _items(db, q)]
    summary = QuotationSummary.model_validate(q).model_dump(exclude={"date_held_by_other"})
    paid = payments.of_quotation(db, q.id)
    event = _event(db, q)
    hold = active_hold(db, q.location_id, q.event_date) if q.location_id and q.event_date and not event else None
    return QuotationOut(
        **summary, coupon_code=coupon.code if coupon else None, surcharge_amount=q.surcharge_amount, tax_amount=q.tax_amount,
        items=items, breakdown=breakdown, sent_at=q.sent_at, accepted_at=q.accepted_at,
        payments=[PaymentOut.model_validate(p) for p in paid], paid_total=payments.paid_total(paid),
        event_id=event.id if event else None, event_status=event.status if event else None,
        refunded_total=payments.refunded_total(paid), refund_amount=event.refund_amount if event else None,
        hold_expires_at=hold.expires_at if hold and hold.lead_id == q.lead_id else None,
        date_held_by_other=not event and taken_by_other(db, q),
        date_confirmed_elsewhere=not event and confirmed_elsewhere(db, q),
    )


def _frozen(breakdown: dict) -> dict:
    """Desglose como JSON (Decimal y fechas a texto, sin perder centavos)."""
    return json.loads(json.dumps(breakdown, default=str))


def _save(db: Session, q: Quotation) -> QuotationOut:
    breakdown = _recalculate(db, q)
    db.commit()
    db.refresh(q)
    return _out(db, q, breakdown)


def _check_location(db: Session, user: User, location_id: uuid.UUID | None) -> None:
    if location_id and not db.scalar(select(Location.id).where(Location.id == location_id, Location.tenant_id == user.tenant_id)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El recinto no existe en este tenant")


@router.post("", response_model=QuotationOut, status_code=status.HTTP_201_CREATED, summary="Crea una cotización en borrador para un lead")
def create_quotation(body: QuotationCreate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    lead = db.scalar(select(Lead).where(Lead.id == body.lead_id, Lead.tenant_id == user.tenant_id))
    if lead is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead no encontrado")
    if lead.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "El lead está archivado")
    rules = get_rules(db, user.tenant_id, lock=True)  # el bloqueo serializa el folio consecutivo del tenant
    count = db.scalar(select(func.count()).select_from(Quotation).where(Quotation.tenant_id == user.tenant_id))
    q = Quotation(
        tenant_id=user.tenant_id, lead_id=lead.id, quote_number=f"COT-{count + 1:04d}", status=QuotationStatus.DRAFT,
        event_date=lead.tentative_date, guest_count=lead.guest_count, location_id=lead.preferred_location_id,
        valid_until=clock.tenant_today(db, user.tenant_id) + timedelta(days=rules.quote_validity_days),  # Operativo §2.2
    )
    db.add(q)
    db.flush()
    log(db, lead, user, "QUOTATION", f"Creó la cotización {q.quote_number}")
    return _save(db, q)


@router.get("", response_model=list[QuotationSummary], summary="Cotizaciones del tenant (opcional: de un lead)")
def list_quotations(lead_id: uuid.UUID | None = None, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    expire_due_quotations(db, user.tenant_id)
    query = select(Quotation).where(Quotation.tenant_id == user.tenant_id)
    if lead_id:
        query = query.where(Quotation.lead_id == lead_id)
    rows = db.scalars(query.order_by(Quotation.created_at.desc())).all()
    current = _current_totals(db, user.tenant_id, [q for q in rows if q.status == QuotationStatus.DRAFT])
    # A03 avisa en la cotización si su fecha ya es de otro (gap B04 "fecha tomada"); solo las que esperan anticipo
    waiting = [q for q in rows if q.status in (QuotationStatus.SENT, QuotationStatus.ACCEPTED)]
    own_event = set(db.scalars(select(Event.quotation_id).where(Event.quotation_id.in_([q.id for q in waiting]))))
    taken = taken_by_others(db, waiting) - own_event
    return [QuotationSummary.model_validate(q).model_copy(update={"date_held_by_other": q.id in taken, **current.get(q.id, {})}) for q in rows]


def _current_totals(db: Session, tenant_id: uuid.UUID, drafts: list[Quotation]) -> dict[uuid.UUID, dict]:
    """A07: el borrador vale lo que dicen las reglas de hoy. Al abrirlo se guarda; en la lista solo se calcula, sin tomar candados."""
    if not drafts:
        return {}
    rules, today, lines = get_rules(db, tenant_id), clock.tenant_today(db, tenant_id), {}
    for i in db.scalars(select(QuotationItem).where(QuotationItem.quotation_id.in_([q.id for q in drafts]))):
        lines.setdefault(i.quotation_id, []).append(Line(i.category.value, i.quantity, i.unit_price))
    coupons = {c.id: c for c in db.scalars(select(Coupon).where(Coupon.id.in_([q.coupon_id for q in drafts if q.coupon_id])))}
    out = {}
    for q in drafts:
        coupon = coupons.get(q.coupon_id)
        result = calculate(lines.get(q.id, []), rules, q.guest_count, q.event_date, coupon.discount_percentage if coupon else None, today=today)
        out[q.id] = {k: result[k] for k in ("subtotal", "discount_amount", "total")}
    return out


@router.get("/{quotation_id}", response_model=QuotationOut, summary="Cotización con desglose y reglas aplicadas (A06)")
def get_quotation(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _get(db, user, quotation_id)
    if q.status == QuotationStatus.DRAFT:
        get_rules(db, user.tenant_id)
        q = _get(db, user, quotation_id, lock=True)
        if q.status == QuotationStatus.DRAFT:
            return _save(db, q)  # A07: los borradores se sincronizan con las reglas vigentes
    if _expire_if_due(db, q):
        db.commit()
    return _out(db, q, q.breakdown_json)  # fuera de borrador: el desglose que se envió


@router.post("/{quotation_id}/calculate", response_model=QuotationOut, summary="Recalcula con las reglas vigentes (Operativo §2.2)")
def recalculate(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return _save(db, _lock_draft(db, user, quotation_id))


def _check_coupon(db: Session, q: Quotation, coupon: Coupon | None) -> None:
    _check_coupon_valid(db, q, coupon)
    _check_coupon_uses(db, q, coupon, COUNTED_STATUSES)


def _check_coupon_valid(db: Session, q: Quotation, coupon: Coupon | None) -> None:
    if coupon is None or not coupon.active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cupón no válido")
    if coupon.valid_until and coupon.valid_until < clock.tenant_today(db, q.tenant_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El cupón ya venció")


def _check_coupon_uses(db: Session, q: Quotation, coupon: Coupon, statuses: tuple) -> None:
    if coupon.max_uses is not None and coupon_uses(db, coupon.id, exclude_quotation=q.id, statuses=statuses) >= coupon.max_uses:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El cupón ya no tiene usos disponibles")


@router.patch("/{quotation_id}", response_model=QuotationOut, summary="Cambia fecha, invitados, recinto o cupón")
def update_quotation(quotation_id: uuid.UUID, body: QuotationUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _lock_draft(db, user, quotation_id)
    data = body.model_dump(exclude_unset=True)
    if "location_id" in data:
        _check_location(db, user, data["location_id"])
    _reject_past_date(db, user.tenant_id, data.get("event_date"))
    for key in ("event_date", "guest_count", "location_id"):
        if key in data:
            setattr(q, key, data[key])
    if "coupon_code" in data:
        code = (data["coupon_code"] or "").strip().upper()
        if not code:
            q.coupon_id = None
        else:
            coupon = db.scalar(select(Coupon).where(Coupon.tenant_id == user.tenant_id, Coupon.code == code))
            _check_coupon(db, q, coupon)
            q.coupon_id = coupon.id
    return _save(db, q)


@router.post("/{quotation_id}/items", response_model=QuotationOut, status_code=status.HTTP_201_CREATED, summary="Agrega un concepto del catálogo")
def add_item(quotation_id: uuid.UUID, body: QuotationItemIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _lock_draft(db, user, quotation_id)
    item = db.scalar(select(DecorationCatalog).where(DecorationCatalog.id == body.catalog_item_id, DecorationCatalog.tenant_id == user.tenant_id))
    # Operativo §2.2: "consumiendo el catálogo activo"
    if item is None or item.archived_at is not None or not item.available_in_quoter:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El insumo no está disponible en el cotizador")
    db.add(QuotationItem(quotation_id=q.id, catalog_item_id=item.id, item_name=item.item_name, category=item.category,
                         charge_unit=item.charge_unit, quantity=body.quantity, unit_price=item.unit_price))
    db.flush()
    return _save(db, q)


def _get_item(db: Session, q: Quotation, item_id: uuid.UUID) -> QuotationItem:
    item = db.scalar(select(QuotationItem).where(QuotationItem.id == item_id, QuotationItem.quotation_id == q.id))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Concepto no encontrado")
    return item


@router.patch("/{quotation_id}/items/{item_id}", response_model=QuotationOut, summary="Cambia la cantidad de un concepto")
def update_item(quotation_id: uuid.UUID, item_id: uuid.UUID, body: QuotationItemUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _lock_draft(db, user, quotation_id)
    _get_item(db, q, item_id).quantity = body.quantity
    db.flush()
    return _save(db, q)


@router.delete("/{quotation_id}/items/{item_id}", response_model=QuotationOut, summary="Quita un concepto")
def delete_item(quotation_id: uuid.UUID, item_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _lock_draft(db, user, quotation_id)
    db.delete(_get_item(db, q, item_id))
    db.flush()
    return _save(db, q)


def suggested_quantity(unit: ChargeUnit, guests: int | None) -> Decimal:
    """P-21: la misma sugerencia que el cotizador web (1 mesa por cada 10 invitados)."""
    if unit in (ChargeUnit.POR_PERSONA, ChargeUnit.POR_PIEZA):
        return Decimal(guests or 1)
    if unit == ChargeUnit.POR_MESA:
        return Decimal(max(1, -(-(guests or 0) // 10)))
    return Decimal(1)


class ImpactIn(BaseModel):
    decoration_ids: list[uuid.UUID] = Field(max_length=100)


@router.post("/{quotation_id}/impact", summary="Impacto en la cotización de una combinación de A05 (SRS §2.4 paso 2), sin guardarla")
def impact(quotation_id: uuid.UUID, body: ImpactIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    """Recalcula con el motor de la Fase 1 (reglas, descuentos, recargos, IVA) como si se agregaran los insumos de la
    combinación que aún no están en la cotización, con la cantidad sugerida (P-21). No cambia nada."""
    q = _get(db, user, quotation_id)
    existing = {i.catalog_item_id for i in _items(db, q)}
    items = db.scalars(select(DecorationCatalog).where(DecorationCatalog.id.in_(body.decoration_ids), DecorationCatalog.tenant_id == user.tenant_id,
                                                       DecorationCatalog.archived_at.is_(None))).all()
    new = [i for i in items if i.id not in existing and i.available_in_quoter]
    rules = get_rules(db, q.tenant_id)
    coupon = db.get(Coupon, q.coupon_id) if q.coupon_id else None
    lines = [Line(i.category.value, i.quantity, i.unit_price) for i in _items(db, q)]
    extra = [Line(i.category.value, suggested_quantity(i.charge_unit, q.guest_count), i.unit_price) for i in new]
    args = (rules, q.guest_count, q.event_date, coupon.discount_percentage if coupon else None)
    today = clock.tenant_today(db, q.tenant_id)
    before, after = calculate(lines, *args, today=today), calculate(lines + extra, *args, today=today)
    return {"current_total": before["total"], "new_total": after["total"], "difference": after["total"] - before["total"],
            "added": [{"catalog_item_id": i.id, "item_name": i.item_name, "quantity": line.quantity, "unit_price": i.unit_price,
                       "charge_unit": i.charge_unit} for i, line in zip(new, extra)],
            "already_in_quotation": [i.id for i in items if i.id in existing],
            "not_in_quoter": [i.id for i in items if i.id not in existing and not i.available_in_quoter]}


# ---------- Sprint 4 · flujo comercial (Operativo §2.2, §2.3 · DEC "Diseño del Sprint 4") ----------
def _expire_if_due(db: Session, q: Quotation) -> bool:
    """Operativo §2.2: una propuesta enviada vence con su vigencia (en el día del tenant)."""
    if q.status == QuotationStatus.SENT and q.valid_until and q.valid_until < clock.tenant_today(db, q.tenant_id):
        q.status = QuotationStatus.EXPIRED
        return True
    return False


@contextmanager
def _commit_or_conflict(db: Session):
    """Dos cotizaciones distintas que apartan o confirman el mismo recinto y día a la vez: la base deja pasar solo una.
    El índice único salta en el flush o en el commit; ambos caen en un 409."""
    try:
        yield
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Otra operación acaba de tomar ese recinto y fecha; vuelve a intentarlo")


def _lead(db: Session, q: Quotation) -> Lead:
    return db.get(Lead, q.lead_id)


def date_passed(db: Session, tenant_id: uuid.UUID, event_date: date | None) -> bool:
    return event_date is not None and event_date < clock.tenant_today(db, tenant_id)


def _reject_past_date(db: Session, tenant_id: uuid.UUID, event_date: date | None) -> None:
    # Operativo §2.3: el anticipo bloquea la fecha de un evento futuro (hoy cuenta, como en el bot)
    if date_passed(db, tenant_id, event_date):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La fecha del evento ya pasó")


@router.post("/{quotation_id}/send", response_model=QuotationOut, summary="Envía la propuesta: congela el desglose y fija la vigencia")
def send_quotation(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _lock_draft(db, user, quotation_id)
    if not _items(db, q):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Agrega al menos un concepto antes de enviar")
    if not q.event_date or not q.location_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Define la fecha del evento y el recinto antes de enviar")
    if not q.guest_count:  # Operativo §3.1: sin aforo contratado el cierre no puede cobrar el excedente
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Define el número de invitados antes de enviar")
    _reject_past_date(db, q.tenant_id, q.event_date)
    breakdown = _recalculate(db, q)
    if q.coupon_id:
        # de dos envíos a la vez, el segundo espera y ya ve el uso del primero; otro borrador no le quita el suyo a quien envía
        coupon = db.get(Coupon, q.coupon_id, with_for_update={"key_share": True}, populate_existing=True)
        _check_coupon_valid(db, q, coupon)
        if breakdown["discount_source"] == "COUPON":  # el que no descuenta no gasta un uso (#141)
            _check_coupon_uses(db, q, coupon, (QuotationStatus.SENT, QuotationStatus.ACCEPTED))
    rules = get_rules(db, q.tenant_id)
    q.status, q.sent_at = QuotationStatus.SENT, clock.now_utc()
    q.valid_until = clock.tenant_today(db, q.tenant_id) + timedelta(days=rules.quote_validity_days)
    lead = _lead(db, q)
    if lead.stage in (LeadStage.NEW, LeadStage.CONTACTED, LeadStage.APPOINTMENT):
        lead.stage = LeadStage.PROPOSAL_SENT
    log(db, lead, user, "QUOTATION", f"Envió la cotización {q.quote_number} (vigente hasta el {q.valid_until:%d/%m/%Y})")
    db.commit()
    db.refresh(q)
    return _out(db, q, q.breakdown_json)


@router.post("/{quotation_id}/accept", response_model=QuotationOut, summary="Registra que el cliente aceptó la propuesta (P-15)")
def accept_quotation(quotation_id: uuid.UUID, request: Request, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _get(db, user, quotation_id, lock=True, write=True)
    if _expire_if_due(db, q):
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, f"La propuesta venció el {q.valid_until:%d/%m/%Y}; crea una nueva")
    if q.status != QuotationStatus.SENT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se acepta una propuesta enviada y vigente")
    _reject_past_date(db, q.tenant_id, q.event_date)
    if confirmed_elsewhere(db, q):
        raise HTTPException(status.HTTP_409_CONFLICT, "La fecha ya está confirmada para este cliente con otra cotización")
    q.status, q.accepted_at = QuotationStatus.ACCEPTED, clock.now_utc()
    q.accepted_by_user_id = user.id  # None si fue el cliente en B04 (SystemActor)
    if request is not None:  # el seed acepta sin petición
        q.accepted_ip, q.accepted_user_agent = ratelimit.client_ip(request)[:64], request.headers.get("user-agent", "")[:300] or None
    accepted_on = clock.tenant_today(db, q.tenant_id)
    q.breakdown_json = {**q.breakdown_json, "payments": due_on_acceptance(q.breakdown_json["payments"], accepted_on)}
    log(db, _lead(db, q), user, "QUOTATION", f"El cliente aceptó la cotización {q.quote_number}")
    db.commit()
    db.refresh(q)
    return _out(db, q, q.breakdown_json)


@router.post("/{quotation_id}/hold", response_model=QuotationOut, summary="Aparta recinto y fecha sin anticipo (apartado tentativo, DEC)")
def hold_date(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _get(db, user, quotation_id, lock=True, write=True)
    if q.status not in (QuotationStatus.DRAFT, QuotationStatus.SENT, QuotationStatus.ACCEPTED) or _event(db, q):
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta cotización ya no puede apartar fecha")
    if not q.event_date or not q.location_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Define la fecha del evento y el recinto")
    _reject_past_date(db, q.tenant_id, q.event_date)
    lock_lead_holds(db, q.lead_id)
    _reject_archived(db, q)  # una cotización creada mientras se archivaba no la detuvo el candado de `_get`
    existing = ensure_date_free(db, q.location_id, q.event_date, q.lead_id)
    with _commit_or_conflict(db):
        if existing is None:
            release_holds(db, _lead(db, q), user, "al apartar otra fecha")
            db.flush()
            hours = get_rules(db, q.tenant_id).tentative_hold_hours
            hold = DateHold(tenant_id=q.tenant_id, location_id=q.location_id, lead_id=q.lead_id, hold_date=q.event_date,
                            expires_at=clock.now_utc() + timedelta(hours=hours))
            db.add(hold)
            db.flush()
            log(db, _lead(db, q), user, "HOLD", f"Apartó el {q.event_date:%d/%m/%Y} por {hours} h sin anticipo")
    return get_quotation(quotation_id, user, db)


@router.get("/{quotation_id}/payments", response_model=list[PaymentOut], summary="Pagos registrados")
def list_payments(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return payments.of_quotation(db, _get(db, user, quotation_id).id)


@router.post("/{quotation_id}/payments", response_model=QuotationOut, status_code=status.HTTP_201_CREATED,
             summary="Registra un pago (P-16). Al cubrir el anticipo se confirma el evento y el lead pasa a WON (Operativo §2.3)")
def register_payment(quotation_id: uuid.UUID, body: PaymentIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _get(db, user, quotation_id, lock=True)  # pagos de la misma cotización en fila: no se pasa del total
    event = _event(db, q)
    if event is None:
        _reject_archived(db, q)  # con el evento confirmado los cobros siguen aunque archiven el lead
    if q.status != QuotationStatus.ACCEPTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Primero registra que el cliente aceptó la propuesta")
    if event is None:
        _reject_past_date(db, q.tenant_id, q.event_date)
    today = clock.tenant_today(db, q.tenant_id)
    if body.paid_at and body.paid_at > today:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La fecha de pago no puede estar en el futuro")
    registered = payments.of_quotation(db, q.id)
    if body.kind == PaymentKind.REFUND or (event and event.status == EventStatus.CANCELLED):
        return _register_refund(db, q, event, body, user, body.paid_at or today, payments.refunded_total(registered))
    paid = payments.paid_total(registered)
    if paid + body.amount > q.total:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"El pago excede el saldo pendiente (${q.total - paid:,.2f} MXN)")
    deposit = Decimal(q.breakdown_json["payments"][0]["amount"])
    if body.kind == PaymentKind.DEPOSIT and paid and paid >= deposit:  # un pago no se puede anular (P-16)
        raise HTTPException(status.HTTP_409_CONFLICT, "El anticipo ya está registrado. Revisa los pagos antes de registrar otro.")
    lead = _lead(db, q)
    host_url = None
    with _commit_or_conflict(db):
        db.add(Payment(tenant_id=q.tenant_id, quotation_id=q.id, kind=body.kind, amount=body.amount,
                       paid_at=body.paid_at or today, notes=body.notes, registered_by=user.id))
        log(db, lead, user, "PAYMENT", f"Registró un pago de ${body.amount:,.2f} MXN ({q.quote_number})")

        if event is None and paid + body.amount >= deposit:
            # Operativo §2.3: el anticipo bloquea la fecha en definitiva → EVENT, apartado CONVERTED, lead WON
            own_hold = ensure_date_free(db, q.location_id, q.event_date, q.lead_id)
            db.add(Event(quotation_id=q.id, tenant_id=q.tenant_id, location_id=q.location_id, event_date=q.event_date,
                         title=" ".join(filter(None, [lead.first_name, lead.last_name])), event_type=lead.event_type, max_capacity=q.guest_count))
            if own_hold:
                own_hold.status = HoldStatus.CONVERTED
            lead.stage = LeadStage.WON
            log(db, lead, user, "EVENT", f"Anticipo cubierto: evento confirmado el {q.event_date:%d/%m/%Y}")
            host_url = create_host_access(db, lead)  # P-43: acceso del anfitrión al pasar a WON
    if host_url:
        from app.routers.whatsapp_portal import notify_host  # diferido: whatsapp_portal importa este módulo
        notify_host(db, lead, host_url)
    db.refresh(q)
    return _out(db, q, q.breakdown_json)


def _register_refund(db: Session, q: Quotation, event: Event | None, body: PaymentIn, user: User, paid_at: date, refunded: Decimal) -> QuotationOut:
    """P-42: el reembolso lo marca quien lo hizo, solo con el evento cancelado y hasta el monto que se congeló al cancelar.
    Con el evento cancelado no entra ningún otro pago (Q38). El candado de la cotización ya lo tomó `register_payment`."""
    if event is None or event.status != EventStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "EVENT_NOT_CANCELLED", "message": "Un reembolso solo se registra con el evento cancelado"})
    if body.kind != PaymentKind.REFUND:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "EVENT_CANCELLED", "message": "El evento está cancelado: solo se registran reembolsos"})
    if refunded + body.amount > event.refund_amount:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "REFUND_EXCEEDED", "message": f"El reembolso excede lo que falta por devolver (${event.refund_amount - refunded:,.2f} MXN)"})
    if paid_at < event.cancelled_at.astimezone(clock.tenant_zone(db, q.tenant_id)).date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El reembolso no puede ser anterior a la cancelación del evento")
    db.add(Payment(tenant_id=q.tenant_id, quotation_id=q.id, kind=PaymentKind.REFUND, amount=body.amount, paid_at=paid_at, notes=body.notes,
                   registered_by=user.id))
    log(db, _lead(db, q), user, "PAYMENT", f"Registró un reembolso de ${body.amount:,.2f} MXN ({q.quote_number})")
    db.commit()
    db.refresh(q)
    return _out(db, q, q.breakdown_json)


def _render_urls(db: Session, tenant: Tenant, quotation_id: uuid.UUID) -> list[str]:
    """Degradación limpia (DEC 06/11/2026): sin AMBIENTACION_IA el PDF sale sin renders; los renders no se borran."""
    if Module.AMBIENTACION_IA.value not in modules.effective(tenant):
        return []
    urls = db.scalars(select(AIRenderCache.rendered_image_url).where(AIRenderCache.quotation_id == quotation_id,
                                                                     AIRenderCache.rendered_image_url.is_not(None)))
    return [storage.presign(storage.key_of(u), "internal", "get", 300) for u in urls]


@router.get("/{quotation_id}/pdf", summary="Cotización en PDF (SRS §6 Fase 1 · Operativo §2.2)",
            responses={200: {"content": {"application/pdf": {}}}, 503: {"description": "Sin motor de PDF en este servidor"}})
def quotation_pdf(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = get_quotation(quotation_id, user, db)
    lead = db.get(Lead, q.lead_id)
    location = db.get(Location, q.location_id) if q.location_id else None
    tenant = db.get(Tenant, user.tenant_id)
    settings = settings_of(db, tenant.id)
    brand = brand_of(tenant, settings)
    html = quotation_html(q, public_name(tenant, settings), " ".join(filter(None, [lead.first_name, lead.last_name])),
                          event_label(settings, lead.event_type.value) if lead.event_type else None, location.name if location else None,
                          get_rules(db, user.tenant_id).cancellation_policy_json or [], renders=_render_urls(db, tenant, q.id),
                          brand=brand, logo=settings.logo_png)
    try:
        content = to_pdf(html)
    except OSError:  # WeasyPrint sin Pango (p. ej. Windows sin GTK): corre en la imagen Docker
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El servidor no tiene el motor de PDF; usa la API en Docker")
    return Response(content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{q.quote_number}.pdf"'})
