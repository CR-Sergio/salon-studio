"""SRS §4 · eventos, croquis, invitados, puerta y encuesta."""
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, Enum, false, ForeignKey, ForeignKeyConstraint, func, Index, Integer, Numeric,
                        SmallInteger, String, Text, text, Time, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, fk, fk_restrict, Money, pk
from app.models.enums import CheckInMethod, EventStatus, EventType, LateTap, RsvpStatus, TableShape


class Event(Base):  # SRS §4 EVENTS
    __tablename__ = "events"
    __table_args__ = (
        # DEC: un recinto no puede tener dos eventos el mismo día (Operativo §2.1, §2.3); cancelar libera la fecha (P-42)
        Index("uq_events_location_date_active", "location_id", "event_date", unique=True, postgresql_where=text("status <> 'CANCELLED'")),
        Index("ix_events_retention", "status", "event_date", postgresql_where=text("guest_data_purged_at IS NULL")),
        Index("ix_events_survey_due", "survey_due_at", postgresql_where=text("status = 'CLOSED'")),
        CheckConstraint("(status = 'CANCELLED') = (cancelled_at IS NOT NULL)", name="ck_events_cancelled"),
        CheckConstraint("(status = 'CLOSED') = (closed_at IS NOT NULL AND closure_json IS NOT NULL AND survey_due_at IS NOT NULL)",
                        name="ck_events_closed"),
        CheckConstraint("guest_data_purged_at IS NULL OR status <> 'CONFIRMED'", name="ck_events_purged"),
    )
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID] = fk("quotations.id")
    title: Mapped[str] = mapped_column(String(200))
    event_type: Mapped[EventType | None] = mapped_column(Enum(EventType, name="event_type"))
    event_date: Mapped[date] = mapped_column(Date)
    max_capacity: Mapped[int | None] = mapped_column(Integer)
    location_id: Mapped[uuid.UUID] = fk_restrict("locations.id")  # DEC
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")  # DEC
    # Sprint 11b (SPRINT11B_DISENO §4.1)
    status: Mapped[EventStatus] = mapped_column(Enum(EventStatus, name="event_status"), default=EventStatus.CONFIRMED,
                                                server_default=EventStatus.CONFIRMED.value)
    # Cancelación (P-42): las cifras se congelan; el tope del REFUND nunca se recalcula
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    cancel_days_before: Mapped[int | None] = mapped_column(Integer)
    refund_percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    paid_total_at_cancel: Mapped[Decimal | None] = mapped_column(Money)
    refund_amount: Mapped[Decimal | None] = mapped_column(Money)
    notify_guests: Mapped[bool | None] = mapped_column(Boolean)
    # Cierre (Operativo §2.6, Q13, Q14): closure_json es event_lifecycle.Closure
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    closure_json: Mapped[dict | None] = mapped_column(JSONB)
    survey_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    guest_data_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # P-45 · Q16


class EventTable(Base):  # P-44 · mesas del evento; la geometría es de la Fase 4 (Operativo §2.4, B02)
    __tablename__ = "event_tables"
    __table_args__ = (UniqueConstraint("event_id", "number", name="uq_event_tables_event_number"),
                      UniqueConstraint("event_id", "id", name="uq_event_tables_event_id"),
                      CheckConstraint("num_nulls(shape, x_m, y_m, length_m, width_m, rotation_deg, seats) IN (0, 7)", name="ck_event_tables_geometry"),
                      CheckConstraint("seats BETWEEN 1 AND 40", name="ck_event_tables_seats"))
    id: Mapped[uuid.UUID] = pk()
    event_id: Mapped[uuid.UUID] = fk("events.id")
    number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str | None] = mapped_column(String(60))
    # Todo o nada: una mesa que llegó con la lista (B03) no tiene lugar en el plano hasta que alguien la coloca.
    # Metros desde la esquina superior izquierda del recinto (x a lo largo, y a lo ancho) al centro de la mesa.
    shape: Mapped[TableShape | None] = mapped_column(Enum(TableShape, name="table_shape"))
    x_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    y_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    length_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    width_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    rotation_deg: Mapped[int | None] = mapped_column(SmallInteger)
    seats: Mapped[int | None] = mapped_column(SmallInteger)


class EventLayout(Base):  # DEC "Tablas adicionales: TABLES/LAYOUTS" · Fase 4 · B02
    __tablename__ = "event_layouts"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # sube con cada guardado: nadie pisa el croquis de otro
    elements: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")  # lista de LayoutElement (schemas)
    last_save: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))  # {screen, seq, base}: reconoce un guardado repetido por la red
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class EventDetails(Base):  # P-44 · EVENT_DETAILS (dirección y mapa salen de locations)
    __tablename__ = "event_details"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    host_names: Mapped[str] = mapped_column(String(200))
    reception_time: Mapped[time | None] = mapped_column(Time)
    dress_code: Mapped[str | None] = mapped_column(Text)
    parking: Mapped[str | None] = mapped_column(Text)
    menu_options: Mapped[list] = mapped_column(JSONB, server_default="[]")  # lista de MenuOption (schemas)
    rsvp_deadline: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Guest(Base):  # SRS §4 GUESTS
    __tablename__ = "guests"
    __table_args__ = (
        CheckConstraint("party_size BETWEEN 1 AND 20", name="ck_guests_party_size"),  # Q5 · tope Q18
        CheckConstraint("jsonb_typeof(menu_counts) = 'object'", name="ck_guests_menu_counts_object"),
        Index("ix_guests_wa_contact_id", "wa_contact_id", postgresql_where=text("wa_contact_id IS NOT NULL")),
        Index("uq_guests_event_phone", "event_id", "phone", unique=True, postgresql_where=text("phone IS NOT NULL")),
        # 0025: ON DELETE SET NULL (table_id); la base no deja una mesa de otro evento
        ForeignKeyConstraint(["event_id", "table_id"], ["event_tables.event_id", "event_tables.id"], name="fk_guests_event_table"),
    )
    id: Mapped[uuid.UUID] = pk()
    event_id: Mapped[uuid.UUID] = fk("events.id")
    first_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40))  # E.164
    rsvp_status: Mapped[RsvpStatus] = mapped_column(Enum(RsvpStatus, name="rsvp_status"), default=RsvpStatus.PENDING,
                                                    server_default=RsvpStatus.PENDING.value)  # P-47
    selected_menu: Mapped[str | None] = mapped_column(String(100))  # Q5: el platillo del grupo (toque 2)
    table_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # P-44 · Op §2.4
    allergies: Mapped[str | None] = mapped_column(Text)
    needs_high_chair: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    group_name: Mapped[str | None] = mapped_column(String(120))
    # Q5: personas que cubre la fila y su reparto {código: personas}; solo los escriben guest_flow y el PATCH de B03
    party_size: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    menu_counts: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    # Q3: el último toque después de la fecha límite
    late_rsvp_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    late_rsvp_tap: Mapped[LateTap | None] = mapped_column(Enum(LateTap, name="late_tap"))
    # P-38: su número ya es de otra persona y todavía no muestra el nuevo; sigue en esta conversación (wa_contacts, sin FK)
    wa_contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @hybrid_property
    def has_whatsapp(self) -> bool:
        return (self.phone is not None) | (self.wa_contact_id is not None)

    @has_whatsapp.inplace.expression
    @classmethod
    def _has_whatsapp(cls):
        return cls.phone.is_not(None) | cls.wa_contact_id.is_not(None)

    @property
    def address(self) -> dict:
        """A dónde le escribe el broker y, si es a un teléfono, desde cuándo se conoce (whatsapp_portal.dial)."""
        return {"phone": self.phone, "phone_since": self.created_at.isoformat()} if self.phone else {"contact_id": str(self.wa_contact_id)}

    @classmethod
    def writes(cls, sender: dict):
        """Las filas de quien escribe: `sender` es {phone} o {contact_id}."""
        if sender.get("phone"):
            return cls.phone == sender["phone"]
        return cls.wa_contact_id == uuid.UUID(str(sender["contact_id"])) if sender.get("contact_id") else false()


class Invitation(Base):  # SRS §4 INVITATIONS
    __tablename__ = "invitations"
    id: Mapped[uuid.UUID] = pk()
    guest_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("guests.id", ondelete="CASCADE"), unique=True, index=True)  # R2
    qr_code_hash: Mapped[str | None] = mapped_column(String(128), unique=True)  # P-41: NULL hasta que confirma
    whatsapp_msg_id: Mapped[str | None] = mapped_column(String(200))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pass_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Q25: el pase vigente ya salió
    pass_table_number: Mapped[int | None] = mapped_column(Integer)  # la mesa que dice el último pase enviado; None: "Mesa por asignar"
    pass_party_size: Mapped[int | None] = mapped_column(Integer)  # los pases que dice el último pase enviado; None: no se sabe


class CheckIn(Base):  # Fase 4 · Operativo §2.5 · un renglón por cada vez que entran personas de una fila (Q5: N por pase)
    __tablename__ = "check_ins"
    __table_args__ = (CheckConstraint("people BETWEEN 1 AND 20", name="ck_check_ins_people"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)  # lo genera el teléfono: reenviar la cola no duplica
    event_id: Mapped[uuid.UUID] = fk("events.id")
    guest_id: Mapped[uuid.UUID] = fk("guests.id")
    people: Mapped[int] = mapped_column(SmallInteger)
    method: Mapped[CheckInMethod] = mapped_column(Enum(CheckInMethod, name="check_in_method"))
    gate: Mapped[str] = mapped_column(String(60))
    device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # hora del teléfono, que pudo estar sin red
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # MrM 24/12/2026: una entrada por error se anula, no se borra; anulada deja de contar en todas partes
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class OutgoingMixin:
    """Un mensaje que manda el tick del broker (app/outgoing.py)."""
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # al autorizar, como las invitaciones (R3b)
    skipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Q37: no cupo en el plan; no se reintenta
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # fallas del proveedor
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CancelNotice(OutgoingMixin, Base):  # P-42: el aviso de cancelación a cada invitado con invitación enviada
    __tablename__ = "cancel_notices"
    __table_args__ = (Index("ix_cancel_notices_pending", "tenant_id", postgresql_where=text("sent_at IS NULL AND skipped_at IS NULL")),)
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    event_id: Mapped[uuid.UUID] = fk("events.id")
    guest_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("guests.id", ondelete="CASCADE"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SurveyResponse(OutgoingMixin, Base):  # P-46 · Operativo §2.6 · C05: una fila por destinatario
    __tablename__ = "survey_responses"
    __table_args__ = (
        CheckConstraint("salon BETWEEN 1 AND 5", name="ck_survey_salon"),
        CheckConstraint("banquet BETWEEN 1 AND 5", name="ck_survey_banquet"),
        CheckConstraint("service BETWEEN 1 AND 5", name="ck_survey_service"),
        CheckConstraint("length(comment) <= 1000", name="ck_survey_comment"),
        Index("uq_survey_event_guest", "event_id", "guest_id", unique=True, postgresql_where=text("guest_id IS NOT NULL")),
        Index("uq_survey_event_host", "event_id", unique=True, postgresql_where=text("guest_id IS NULL")),
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    event_id: Mapped[uuid.UUID] = fk("events.id")
    guest_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("guests.id", ondelete="CASCADE"), index=True)  # NULL = el anfitrión
    salon: Mapped[int | None] = mapped_column(SmallInteger)
    banquet: Mapped[int | None] = mapped_column(SmallInteger)
    service: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    rated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # la tercera calificación
    comment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
