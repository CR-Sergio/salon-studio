"""Lo que el portal, B04 y el PDF leen de la personalización de una empresa (DEC 23/12/2026)."""
import re
import unicodedata
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.branding import palette
from app.models import EventType, LeadStage, Tenant, TenantSettings
from app.pdf import EVENT_TYPE

STAGE_LABEL = {
    LeadStage.NEW: "Nuevo", LeadStage.CONTACTED: "Contactado", LeadStage.APPOINTMENT: "Cita agendada",
    LeadStage.PROPOSAL_SENT: "Propuesta enviada", LeadStage.QUALIFIED: "Calificado", LeadStage.WON: "Ganado", LeadStage.LOST: "Perdido",
}


@dataclass(frozen=True)
class Brand:
    name: str
    tagline: str | None
    palette: dict[str, str]
    logo_url: str | None
    contact_phone: str | None
    contact_email: str | None
    website: str | None
    proposal_note: str | None


def settings_of(db: Session, tenant_id: uuid.UUID) -> TenantSettings:
    """La fila guardada, o una vacía sin guardar: quien lee no necesita distinguirlas."""
    return db.get(TenantSettings, tenant_id) or TenantSettings(tenant_id=tenant_id, event_types={}, stage_labels={})


def public_name(tenant: Tenant, s: TenantSettings) -> str:
    """Cómo se presenta la empresa con sus clientes (propuesta, PDF, anfitrión y bot)."""
    return s.brand_name or tenant.name


def brand_of(tenant: Tenant, s: TenantSettings) -> Brand:
    name, _, tagline = (part.strip() for part in tenant.name.partition("·"))
    return Brand(
        name=s.brand_name or name, tagline=(tagline if s.tagline is None else s.tagline) or None, palette=palette(s.primary_color, s.dark_color),
        logo_url=f"/api/v1/public/brand/{tenant.id}/{s.logo_version}" if s.logo_version else None,
        contact_phone=s.contact_phone, contact_email=s.contact_email, website=s.website, proposal_note=s.proposal_note)


def event_types_of(s: TenantSettings) -> list[dict]:
    saved = s.event_types or {}
    return [{"code": t.value, "label": saved.get(t.value, {}).get("label") or EVENT_TYPE[t.value],
             "active": t == EventType.OTRO or saved.get(t.value, {}).get("active", True)} for t in EventType]


def event_label(s: TenantSettings, code: str | None) -> str | None:
    return next((t["label"] for t in event_types_of(s) if t["code"] == code), None)


def own_event_label(s: TenantSettings, event_type: EventType | None) -> str | None:
    """El nombre solo si la empresa puso uno: sin él, el bot usa los suyos ("tu boda", "tu evento corporativo")."""
    label = (s.event_types or {}).get(event_type.value, {}).get("label") if event_type else None
    return label if label and label != EVENT_TYPE[event_type.value] else None


GENERIC = {"evento", "eventos", "fiesta", "otro", "otros", "social"}


def _words(text: str) -> str:
    bare = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return f" {' '.join(re.findall(r'[a-z0-9]+', bare))} "


def event_type_in(s: TenantSettings, text: str, factory_word: str | None = None) -> EventType | None:
    """El tipo que el cliente nombró con las palabras de la empresa («una cena de empresa», «un bautizo»); la más larga gana.
    `factory_word`: la palabra con la que el bot ya reconoció un tipo. Esa manda, salvo que sea parte del nombre propio: en
    «aniversario de bodas» el tipo «Bodas» no le quita el lugar a aniversario; en «boda civil», el tipo «Boda civil» sí."""
    said, found = _words(text), []
    for event_type in EventType:
        for name in re.split(r"\s+[oy]\s+|[/,]", own_event_label(s, event_type) or ""):
            if (words := _words(name)).strip() and words.strip() not in GENERIC and words in said and (factory_word or "").strip() in words:
                found.append((len(words), event_type))
    return max(found, key=lambda f: f[0])[1] if found else None


def stage_labels_of(s: TenantSettings) -> dict[str, str]:
    return {stage.value: (s.stage_labels or {}).get(stage.value) or label for stage, label in STAGE_LABEL.items()}
