"""Modelo de datos · SRS §4 (Esquema v5.0) + extensiones aprobadas en docs/DECISIONES.md.

Las 10 tablas del SRS conservan exactamente sus claves y atributos.
Lo que se agrega está marcado con la decisión que lo respalda.

Un archivo por tema; todo se importa de aquí: `from app.models import Lead`.
"""
from app.models.base import Base, fk, fk_restrict, Money, Percent, pk
from app.models.enums import (AiJobKind, AiJobStatus, AiProvider, AppointmentStatus, AreaType, CatalogCategory, ChargeUnit, CheckInMethod,
                              EventStatus, EventType, HoldStatus, LateTap, LeadSource, LeadStage, LightingPreset, Module, PaymentKind, PhotoStatus,
                              QuotationStatus, RsvpStatus, TableShape, UsageKind, UserRole)
from app.models.tenancy import HostInvite, Tenant, TenantConfigChange, TenantSettings, User
from app.models.venue import AIRenderCache, DecorationCatalog, EMBEDDING_DIM, Location, LocationPhoto, RenderLevel
from app.models.sales import Appointment, BusinessRules, Coupon, DateHold, Lead, LeadActivity, Payment, Quotation, QuotationItem
from app.models.events import CancelNotice, CheckIn, Event, EventDetails, EventLayout, EventTable, Guest, Invitation, OutgoingMixin, SurveyResponse
from app.models.ai import AiJob, AiProviderChange, AiProviderConfig, AiSettings, UsageEvent
from app.models.whatsapp import BotTurn, KNOWLEDGE_DIM, KnowledgeChunk, WA, WaChannel, WaContact, WaMessage, WaTemplate
