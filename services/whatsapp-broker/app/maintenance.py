"""Sprint 11b · el tick de mantenimiento (SPRINT11B_DISENO §4.3, §5.5): encuestas C05 por salir y borrado P-45.

Corre en su propio hilo, no en el de la cola: una encuesta de 300 invitados no debe detener las respuestas del bot.
Con dos réplicas no se duplica nada: la encuesta la frena authorize-send (ALREADY_SENT) y borrar dos veces no hace nada.
"""
import logging
import threading
import uuid
from datetime import datetime

from sqlalchemy import delete, func, select

from app import core_client, outbound
from app.config import MAINTENANCE_SECONDS
from app.db import bot_turns, contacts, engine, messages

log = logging.getLogger("broker.maintenance")


def send_surveys() -> None:
    for item in core_client.maintenance("surveys/due")["items"]:
        outbound.send_survey(item)


def send_cancel_notices() -> None:
    for item in core_client.maintenance("cancel-notices/due")["items"]:
        outbound.send_guest_cancel_notice(item)


def forget(tenant_id: str, phone: str | None, cutoff: datetime, contact_id: str | None = None) -> None:
    """P-45 · fase 2: borra la conversación de un teléfono (o del contacto que perdió el suyo) hasta el corte, y el contacto si quedó vacío. Un contacto que se
    volvió lead después de que el core-api eligió se respeta (Q35)."""
    mine = contacts.c.id == uuid.UUID(contact_id) if contact_id else contacts.c.phone == phone
    with engine.begin() as conn:
        rows = conn.execute(select(contacts.c.id).where(contacts.c.tenant_id == uuid.UUID(tenant_id), mine,
                                                        contacts.c.lead_id.is_(None)).with_for_update()).scalars().all()
        for contact_id in rows:
            old = select(messages.c.id).where(messages.c.contact_id == contact_id, messages.c.created_at <= cutoff)
            conn.execute(delete(bot_turns).where(bot_turns.c.message_id.in_(old)))
            conn.execute(delete(messages).where(messages.c.contact_id == contact_id, messages.c.created_at <= cutoff))
            if conn.execute(select(func.count()).select_from(messages).where(messages.c.contact_id == contact_id)).scalar() == 0:
                conn.execute(delete(contacts).where(contacts.c.id == contact_id))


def purge() -> None:
    def purge_event(event: dict) -> None:
        cutoff = datetime.fromisoformat(event["cutoff"])
        for phone in event["phones"]:
            forget(event["tenant_id"], phone, cutoff)
        for contact_id in event.get("contact_ids", []):
            forget(event["tenant_id"], None, cutoff, contact_id)
        core_client.maintenance(f"retention/{event['event_id']}/done")

    for event in core_client.maintenance("retention/due")["events"]:
        attempt(purge_event, event)  # el más viejo, si falla, no detiene a los de otros salones


def attempt(step, *args) -> None:
    try:
        step(*args)
    except Exception as e:  # noqa: BLE001 · el core-api o la base no responden: el siguiente tick empieza de nuevo
        log.warning("mantenimiento %s: %s", step.__name__, type(e).__name__)


def tick() -> None:
    for step in (send_cancel_notices, send_surveys, purge):
        attempt(step)


def run_forever(stop: threading.Event) -> None:
    while not stop.wait(MAINTENANCE_SECONDS):
        tick()
