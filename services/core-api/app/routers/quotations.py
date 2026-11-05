"""Cotizador · SRS §4 QUOTATIONS, §6 Fase 1 · Operativo §2.2 · DEC P-10, P-13, QUOTATION_ITEMS · A06.

Cada cambio recalcula la cotización con las reglas vigentes del tenant (app.pricing).
Solo se edita en DRAFT; enviar, aceptar y el PDF son del Sprint 4.
"""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.activity import log
from app.db import get_db
from app.models import Coupon, DecorationCatalog, Lead, Location, Quotation, QuotationItem, QuotationStatus, User
from app.pricing import Line, calculate
from app.routers.business_rules import coupon_uses, get_rules
from app.schemas import (
    QuotationCreate, QuotationItemIn, QuotationItemOut, QuotationItemUpdate, QuotationOut, QuotationSummary, QuotationUpdate,
)
from app.security import crm_user

router = APIRouter(prefix="/api/v1/quotations", tags=["Cotizador"])


def _get(db: Session, user: User, quotation_id: uuid.UUID) -> Quotation:
    q = db.scalar(select(Quotation).where(Quotation.id == quotation_id, Quotation.tenant_id == user.tenant_id))
    if q is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cotización no encontrada")
    return q


def _draft(q: Quotation) -> Quotation:
    if q.status != QuotationStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se edita una cotización en borrador")
    return q


def _items(db: Session, q: Quotation) -> list[QuotationItem]:
    return list(db.scalars(select(QuotationItem).where(QuotationItem.quotation_id == q.id).order_by(QuotationItem.created_at, QuotationItem.id)))


def _recalculate(db: Session, q: Quotation) -> dict:
    """Aplica el motor de reglas y guarda los totales en la cotización (SRS §4: subtotal, discount_amount, total)."""
    rules = get_rules(db, q.tenant_id)
    coupon = db.get(Coupon, q.coupon_id) if q.coupon_id else None
    lines = [Line(i.category.value, i.quantity, i.unit_price) for i in _items(db, q)]
    result = calculate(lines, rules, q.guest_count, q.event_date, coupon.discount_percentage if coupon else None)
    q.subtotal, q.discount_amount, q.total = result["subtotal"], result["discount_amount"], result["total"]
    q.surcharge_amount, q.tax_amount = result["holiday_surcharge"]["amount"], result["tax"]["amount"]
    return result


def _out(db: Session, q: Quotation, breakdown: dict) -> QuotationOut:
    coupon = db.get(Coupon, q.coupon_id) if q.coupon_id else None
    items = [QuotationItemOut.model_validate(i) for i in _items(db, q)]
    summary = QuotationSummary.model_validate(q).model_dump()
    return QuotationOut(**summary, coupon_code=coupon.code if coupon else None, surcharge_amount=q.surcharge_amount,
                        tax_amount=q.tax_amount, items=items, breakdown=breakdown)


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
        valid_until=date.today() + timedelta(days=rules.quote_validity_days),  # Operativo §2.2 vigencia parametrizada
    )
    db.add(q)
    db.flush()
    log(db, lead, user, "QUOTATION", f"Creó la cotización {q.quote_number}")
    return _save(db, q)


@router.get("", response_model=list[QuotationSummary], summary="Cotizaciones del tenant (opcional: de un lead)")
def list_quotations(lead_id: uuid.UUID | None = None, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    query = select(Quotation).where(Quotation.tenant_id == user.tenant_id)
    if lead_id:
        query = query.where(Quotation.lead_id == lead_id)
    return db.scalars(query.order_by(Quotation.created_at.desc())).all()


@router.get("/{quotation_id}", response_model=QuotationOut, summary="Cotización con desglose y reglas aplicadas (A06)")
def get_quotation(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _get(db, user, quotation_id)
    if q.status == QuotationStatus.DRAFT:
        return _save(db, q)  # A07: los borradores se sincronizan con las reglas vigentes
    # shortcut: fuera de borrador el desglose se recalcula sin guardar; el Sprint 4 congela el desglose al enviar
    breakdown = _recalculate(db, q)
    db.rollback()
    return _out(db, _get(db, user, quotation_id), breakdown)


@router.post("/{quotation_id}/calculate", response_model=QuotationOut, summary="Recalcula con las reglas vigentes (Operativo §2.2)")
def recalculate(quotation_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return _save(db, _draft(_get(db, user, quotation_id)))


@router.patch("/{quotation_id}", response_model=QuotationOut, summary="Cambia fecha, invitados, recinto o cupón")
def update_quotation(quotation_id: uuid.UUID, body: QuotationUpdate, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _draft(_get(db, user, quotation_id))
    data = body.model_dump(exclude_unset=True)
    if "location_id" in data:
        _check_location(db, user, data["location_id"])
    for key in ("event_date", "guest_count", "location_id"):
        if key in data:
            setattr(q, key, data[key])
    if "coupon_code" in data:
        code = (data["coupon_code"] or "").strip().upper()
        if not code:
            q.coupon_id = None
        else:
            coupon = db.scalar(select(Coupon).where(Coupon.tenant_id == user.tenant_id, Coupon.code == code))
            if coupon is None or not coupon.active:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cupón no válido")
            if coupon.valid_until and coupon.valid_until < date.today():
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El cupón ya venció")
            if coupon.max_uses is not None and coupon_uses(db, coupon.id, exclude_quotation=q.id) >= coupon.max_uses:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El cupón ya no tiene usos disponibles")
            q.coupon_id = coupon.id
    return _save(db, q)


@router.post("/{quotation_id}/items", response_model=QuotationOut, status_code=status.HTTP_201_CREATED, summary="Agrega un concepto del catálogo")
def add_item(quotation_id: uuid.UUID, body: QuotationItemIn, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _draft(_get(db, user, quotation_id))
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
    q = _draft(_get(db, user, quotation_id))
    _get_item(db, q, item_id).quantity = body.quantity
    db.flush()
    return _save(db, q)


@router.delete("/{quotation_id}/items/{item_id}", response_model=QuotationOut, summary="Quita un concepto")
def delete_item(quotation_id: uuid.UUID, item_id: uuid.UUID, user: User = Depends(crm_user), db: Session = Depends(get_db)):
    q = _draft(_get(db, user, quotation_id))
    db.delete(_get_item(db, q, item_id))
    db.flush()
    return _save(db, q)
