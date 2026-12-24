"""Valores cerrados · SRS §4, §5 + DEC."""
import enum


class AreaType(str, enum.Enum):  # SRS §4 LOCATION_PHOTOS (MESAS/ENTRADA/PISTA) + DEC P-28 (JARDIN)
    MESAS = "MESAS"
    ENTRADA = "ENTRADA"
    PISTA = "PISTA"
    JARDIN = "JARDIN"  # P-28: "Jardines y Zonas Exteriores" (SRS §2.1, A05 "Jardín")


class PhotoStatus(str, enum.Enum):  # DEC P-27: pre-proceso de la foto (Plan Fase 2, Sprint 5)
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


class LeadStage(str, enum.Enum):  # SRS §4 LEADS (NEW/QUALIFIED/WON) + DEC "Etapas del CRM"
    NEW = "NEW"
    CONTACTED = "CONTACTED"
    APPOINTMENT = "APPOINTMENT"
    PROPOSAL_SENT = "PROPOSAL_SENT"
    QUALIFIED = "QUALIFIED"
    WON = "WON"
    LOST = "LOST"


class LightingPreset(str, enum.Enum):  # SRS §5 /ai/render-decoration
    WARM = "WARM"
    AMBER = "AMBER"
    RGB_PARTY = "RGB_PARTY"
    NATURAL_DAY = "NATURAL_DAY"


class UserRole(str, enum.Enum):  # Operativo §1.1 · DEC P-3
    ADMIN = "ADMIN"  # Administrador del Salón / Gerente
    SALES = "SALES"  # Ejecutivo de Ventas / Planner
    HOST = "HOST"  # Anfitrión (Cliente Final)
    WORKER = "WORKER"  # MrM 24/12/2026: trabajador de recepción, solo la app de la puerta y el evento del día
    PLATFORM_OWNER = "PLATFORM_OWNER"  # DEC 06/11/2026: dueño de la plataforma, sin salón


class Module(str, enum.Enum):  # DEC 06/11/2026 "Módulos contratables" · fases del SRS §6
    CORE = "CORE"  # Fase 1, siempre activo
    AMBIENTACION_IA = "AMBIENTACION_IA"  # Fase 2
    WHATSAPP_COMERCIAL = "WHATSAPP_COMERCIAL"  # Fase 3
    WHATSAPP_INVITADOS = "WHATSAPP_INVITADOS"  # Fases 3-4: invitaciones, RSVP, bot de dudas, pase QR
    CROQUIS_2D = "CROQUIS_2D"  # Fase 4
    CHECKIN_QR = "CHECKIN_QR"  # Fase 4


class AiProvider(str, enum.Enum):  # DEC P-22: procesamientos de IA intercambiables
    LOCAL = "LOCAL"
    CLOUD_RUNPOD = "CLOUD_RUNPOD"


class AiJobKind(str, enum.Enum):
    PREPROCESS = "PREPROCESS"  # pasos 1 y 2 del SRS §2.3 al subir una foto
    RENDER_PREVIEW = "RENDER_PREVIEW"  # vista previa (P-23, Sprint 6)
    RENDER_HIGH = "RENDER_HIGH"  # alta calidad (Sprint 7)
    EMBED_ITEM = "EMBED_ITEM"  # textura de un insumo: parche + embedding (Sprint 6, P-27)
    TEST = "TEST"  # "Probar conexión" del panel
    BENCHMARK = "BENCHMARK"  # "Benchmark" del panel


class AiJobStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


class UsageKind(str, enum.Enum):  # DEC: consumo por tenant para cobrar
    RENDER = "RENDER"
    WHATSAPP_MESSAGE = "WHATSAPP_MESSAGE"


class EventType(str, enum.Enum):  # DEC "Listas cerradas" · LEADS y EVENTS (SRS §4 EVENTS.event_type)
    BODA = "BODA"
    XV_ANOS = "XV_ANOS"
    CORPORATIVO = "CORPORATIVO"
    ANIVERSARIO = "ANIVERSARIO"
    OTRO = "OTRO"


class LeadSource(str, enum.Enum):  # DEC "Listas cerradas" · Operativo §2.1 + extensión
    WHATSAPP = "WHATSAPP"
    WEB = "WEB"
    REDES_SOCIALES = "REDES_SOCIALES"
    REFERIDO = "REFERIDO"
    MANUAL = "MANUAL"


class CatalogCategory(str, enum.Enum):  # DEC "Diseño del Sprint 2" · SRS §2.1, §2.2, P-7
    MANTELERIA_TEXTILES = "MANTELERIA_TEXTILES"
    SILLERIA_MOBILIARIO = "SILLERIA_MOBILIARIO"
    VAJILLA_CRISTALERIA = "VAJILLA_CRISTALERIA"
    DISENO_FLORAL = "DISENO_FLORAL"
    ILUMINACION = "ILUMINACION"
    PISTA_ESCENARIO = "PISTA_ESCENARIO"
    ENTRADA_RECEPCION = "ENTRADA_RECEPCION"
    EXTERIORES = "EXTERIORES"
    RENTA_RECINTO = "RENTA_RECINTO"
    BANQUETE = "BANQUETE"
    BEBIDAS = "BEBIDAS"
    LOGISTICA_PERSONAL = "LOGISTICA_PERSONAL"


class ChargeUnit(str, enum.Enum):  # DEC P-8 + "Unidades de cobro: 6" · A06/A08 · Operativo §3.1
    POR_EVENTO = "POR_EVENTO"
    POR_PERSONA = "POR_PERSONA"
    POR_PIEZA = "POR_PIEZA"
    POR_SERVICIO = "POR_SERVICIO"
    POR_HORA = "POR_HORA"  # horas extra de salón, personal y barra libre
    POR_MESA = "POR_MESA"  # mantelería por mesa


class AppointmentStatus(str, enum.Enum):  # DEC "Diseño del Sprint 2" · Operativo §2.1
    SCHEDULED = "SCHEDULED"
    CONFIRMED = "CONFIRMED"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class PaymentKind(str, enum.Enum):  # DEC "Diseño del Sprint 4" · Operativo §3.1
    DEPOSIT = "DEPOSIT"  # anticipo
    SECOND = "SECOND"  # 2.º pago
    FINAL = "FINAL"  # liquidación
    REFUND = "REFUND"  # P-42: reembolso de un evento cancelado; nunca suma a lo pagado (app.payments)


class EventStatus(str, enum.Enum):  # Q1 (MrM 21/11/2026) · P-42 · Operativo §2.6
    CONFIRMED = "CONFIRMED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class RsvpStatus(str, enum.Enum):  # P-47 · SRS §4 GUESTS.rsvp_status
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    DECLINED = "DECLINED"


class LateTap(str, enum.Enum):  # Q3 · qué tocó el invitado después de la fecha límite (B01 lo muestra)
    CONFIRM = "CONFIRM"
    DECLINE = "DECLINE"
    DISH = "DISH"
    MOVE = "MOVE"


class TableShape(str, enum.Enum):  # Operativo §2.4 "mesas (circulares, rectangulares, VIP)"
    ROUND = "ROUND"
    RECTANGULAR = "RECTANGULAR"
    VIP = "VIP"


class CheckInMethod(str, enum.Enum):  # Fase 4 · D01 (escaneo) y D03 ("Registrar entrada manual")
    QR = "QR"
    MANUAL = "MANUAL"


class HoldStatus(str, enum.Enum):  # DEC "DATE_HOLDS"
    ACTIVE = "ACTIVE"  # fecha apartada sin anticipo
    RELEASED = "RELEASED"  # liberada a mano
    CONVERTED = "CONVERTED"  # se pagó el anticipo: ya es EVENT (Operativo §2.3)
    EXPIRED = "EXPIRED"  # venció sin anticipo


class QuotationStatus(str, enum.Enum):  # DEC P-10
    DRAFT = "DRAFT"
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
