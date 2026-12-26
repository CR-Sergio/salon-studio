"""Motor de reglas de negocio · SRS §1.1, §4 BUSINESS_RULES · Operativo §3.1 · DEC P-9, P-11 · A07.

Operativo §1.1: el Administrador configura las políticas; el Ejecutivo las consulta (las aplica el cotizador).
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock
from app.db import get_db
from app.models import BusinessRules, Coupon, Quotation, QuotationStatus, User
from app.pricing import LEGAL_HOLIDAYS, default_rules, holidays_for, legal_holidays
from app.schemas import BusinessRulesIn, BusinessRulesOut, CouponIn, CouponOut, CouponUpdate, HolidayOut
from app.security import admin_user, crm_user

router = APIRouter(prefix="/api/v1", tags=["Reglas de negocio"])

# Usos de un cupón = cotizaciones vigentes que lo tienen aplicado (sin contador que se desincronice)
COUNTED_STATUSES = (QuotationStatus.DRAFT, QuotationStatus.SENT, QuotationStatus.ACCEPTED)


def get_rules(db: Session, tenant_id: uuid.UUID, lock: bool = False) -> BusinessRules:
    """Reglas del tenant; si no existen se crean con los valores iniciales (pricing.default_rules)."""
    query = select(BusinessRules).where(BusinessRules.tenant_id == tenant_id)
    rules = db.scalar(query.with_for_update() if lock else query)
    if rules is None:
        db.add(BusinessRules(tenant_id=tenant_id, **default_rules()))
        try:
            db.commit()
        except IntegrityError:  # otra petición la creó al mismo tiempo
            db.rollback()
        rules = db.scalar(query.with_for_update() if lock else query)
    return rules


def _overdue(db: Session, tenant_id: uuid.UUID):
    return (Quotation.status == QuotationStatus.SENT) & (Quotation.valid_until < clock.tenant_today(db, tenant_id))


def expire_due_quotations(db: Session, tenant_id: uuid.UUID) -> None:
    """Operativo §2.2: las propuestas SENT fuera de vigencia pasan a EXPIRED antes de listarlas, contar cupones o mandarlas.
    No espera una fila que otra petición tenga bloqueada (se interbloquearía con archivar): la vence la siguiente."""
    due = (select(Quotation.id).where(Quotation.tenant_id == tenant_id, _overdue(db, tenant_id))
           .with_for_update(skip_locked=True, key_share=True))
    db.execute(update(Quotation).where(Quotation.id.in_(due)).values(status=QuotationStatus.EXPIRED))


def coupon_uses(db: Session, coupon_id: uuid.UUID, exclude_quotation: uuid.UUID | None = None) -> int:
    """Solo cuenta si descontó: el que perdió contra el descuento por volumen (P-13) no se gasta (#141).
    Un borrador aún no congela su desglose: descontó si su descuento es el del cupón."""
    tenant_id, percentage = db.execute(select(Coupon.tenant_id, Coupon.discount_percentage).where(Coupon.id == coupon_id)).one()
    drafted = (Quotation.discount_amount > 0) & (Quotation.discount_amount == func.round(Quotation.subtotal * percentage / 100, 2))
    applied = case((Quotation.status == QuotationStatus.DRAFT, drafted), else_=Quotation.breakdown_json["discount_source"].astext == "COUPON")
    query = select(func.count()).select_from(Quotation).where(Quotation.coupon_id == coupon_id, Quotation.status.in_(COUNTED_STATUSES),
                                                              applied, ~_overdue(db, tenant_id))
    if exclude_quotation:
        query = query.where(Quotation.id != exclude_quotation)
    return db.scalar(query)


@router.get("/business-rules", response_model=BusinessRulesOut, summary="Reglas de negocio vigentes del tenant (A07)")
def read_rules(user: User = Depends(crm_user), db: Session = Depends(get_db)):
    return get_rules(db, user.tenant_id)


@router.get("/business-rules/holidays", response_model=list[HolidayOut], summary="Festivos de un año: los de ley y los del salón (A07)")
def list_holidays(year: int = Query(ge=2000, le=2100), user: User = Depends(crm_user), db: Session = Depends(get_db)):
    rules = get_rules(db, user.tenant_id)
    legal = [HolidayOut(date=d, name=LEGAL_HOLIDAYS[k], source="LEY", key=k, excluded=k in rules.excluded_legal_holidays)
             for k, d in legal_holidays(year).items()]
    own = [HolidayOut(date=d, name=name, source="SALON") for d, name in holidays_for(year, rules).items()
           if name.startswith("Fecha del salón")]
    for h in own:  # el valor guardado, para poder quitarlo
        h.key = next(v for v in rules.custom_holidays if v in (h.date.isoformat(), h.date.isoformat()[5:]))
    return sorted(legal + own, key=lambda h: h.date)


@router.put("/business-rules", response_model=BusinessRulesOut, summary="Guarda las reglas de negocio (solo ADMIN)")
def save_rules(body: BusinessRulesIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    rules = get_rules(db, user.tenant_id, lock=True)  # la plataforma edita las mismas (company_config): cada cambio se valida con el anterior
    for key, value in body.model_dump(mode="json").items():  # JSONB: fechas y enums como texto
        setattr(rules, key, value)
    db.commit()
    db.refresh(rules)
    return rules


# ---------- Cupones (DEC P-9 COUPONS · Operativo §2.2) ----------
def _coupon_out(db: Session, coupon: Coupon) -> CouponOut:
    return CouponOut.model_validate(coupon).model_copy(update={"uses": coupon_uses(db, coupon.id)})


@router.get("/coupons", response_model=list[CouponOut], summary="Cupones del tenant")
def list_coupons(user: User = Depends(crm_user), db: Session = Depends(get_db)):
    coupons = db.scalars(select(Coupon).where(Coupon.tenant_id == user.tenant_id).order_by(Coupon.created_at)).all()
    return [_coupon_out(db, c) for c in coupons]


@router.post("/coupons", response_model=CouponOut, status_code=status.HTTP_201_CREATED, summary="Crea un cupón (solo ADMIN)")
def create_coupon(body: CouponIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    coupon = Coupon(**body.model_dump(), tenant_id=user.tenant_id)
    coupon.code = coupon.code.upper()
    db.add(coupon)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un cupón con ese código")
    return _coupon_out(db, coupon)


@router.patch("/coupons/{coupon_id}", response_model=CouponOut, summary="Edita o desactiva un cupón (solo ADMIN)")
def update_coupon(coupon_id: uuid.UUID, body: CouponUpdate, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    coupon = db.scalar(select(Coupon).where(Coupon.id == coupon_id, Coupon.tenant_id == user.tenant_id))
    if coupon is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cupón no encontrado")
    data = body.model_dump(exclude_unset=True)
    if any(data.get(k) is None for k in {"discount_percentage", "active"} & data.keys()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Porcentaje y estado no pueden quedar vacíos")
    for key, value in data.items():
        setattr(coupon, key, value)
    db.commit()
    return _coupon_out(db, coupon)
