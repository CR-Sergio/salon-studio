"""Datos demo para desarrollo local: `python -m app.seed` (solo si la base está vacía).

Dos tenants para probar el aislamiento. Los leads del tenant 1 salen del mockup A02.
Credenciales SOLO de desarrollo (dominio reservado .example):
  mariana@salon-studio.example  (ADMIN · Gerencia General)
  carlos@salon-studio.example   (SALES)
  sofia@salon-studio.example    (SALES)
  admin@hacienda-demo.example   (ADMIN del tenant 2)
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.models import EventType as ET, Lead, LeadSource as LS, LeadStage, Tenant, User, UserRole
from app.security import hash_password

DEV_PASSWORD = "salon2026"


def run() -> None:
    with SessionLocal() as db:
        if db.scalar(select(Tenant.id).limit(1)):
            print("La base ya tiene datos; no se siembra nada.")
            return
        pw = hash_password(DEV_PASSWORD)
        t1 = Tenant(name="Salón Studio · Banquetería & Galas")
        t2 = Tenant(name="Hacienda Demo")
        db.add_all([t1, t2])
        db.flush()
        mariana = User(tenant_id=t1.id, email="mariana@salon-studio.example", full_name="Mariana Garza", role=UserRole.ADMIN, password_hash=pw)
        carlos = User(tenant_id=t1.id, email="carlos@salon-studio.example", full_name="Carlos Treviño", role=UserRole.SALES, password_hash=pw)
        sofia = User(tenant_id=t1.id, email="sofia@salon-studio.example", full_name="Sofía Villarreal", role=UserRole.SALES, password_hash=pw)
        otro = User(tenant_id=t2.id, email="admin@hacienda-demo.example", full_name="Admin Hacienda", role=UserRole.ADMIN, password_hash=pw)
        db.add_all([mariana, carlos, sofia, otro])
        db.flush()

        phones = iter(range(1000))

        def lead(first, last, stage, etype, d, guests, budget, source, resp, score, nxt):
            return Lead(tenant_id=t1.id, first_name=first, last_name=last, phone=f"+52818249{next(phones):04d}", stage=stage,
                        event_type=etype, tentative_date=d, guest_count=guests, budget=Decimal(budget), source=source,
                        assigned_user_id=resp.id, score=score, next_action=nxt)

        db.add_all([
            lead("Fernanda Garza", "& Rodrigo Sada", LeadStage.NEW, ET.BODA, date(2026, 11, 14), 320, 340000, LS.WHATSAPP, mariana, 96, "Enviar brochure preliminar de salones"),
            lead("Gala Anual Banregio Finanzas", None, LeadStage.NEW, ET.CORPORATIVO, date(2026, 12, 5), 180, 95000, LS.WEB, carlos, 88, "Llamada de calificación con compras"),
            lead("Valeria Ramos", "& Mateo Ruiz", LeadStage.CONTACTED, ET.BODA, date(2027, 3, 20), 250, 240000, LS.WHATSAPP, mariana, 94, "Agendar visita técnica con los novios"),
            lead("XV Años Paulina Zambrano", None, LeadStage.CONTACTED, ET.XV_ANOS, date(2027, 4, 17), 300, 140000, LS.REFERIDO, carlos, 89, "Enviar paquete de banquete 4 tiempos"),
            lead("Lucía Canales", "& Andrés Clariond", LeadStage.APPOINTMENT, ET.BODA, date(2026, 12, 12), 400, 420000, LS.REFERIDO, mariana, 98, "Recorrido en Salón Gran Imperial con montaje muestra"),
            lead("Cena de Gala Ternium México", None, LeadStage.APPOINTMENT, ET.CORPORATIVO, date(2026, 12, 18), 280, 200000, LS.WEB, sofia, 91, "Degustación ejecutiva de mixología y canapés"),
            lead("Ana Paula Santos", "& Mauricio Sada", LeadStage.PROPOSAL_SENT, ET.BODA, date(2027, 1, 23), 260, 310000, LS.WHATSAPP, mariana, 95, "Seguimiento de propuesta de menú"),
            lead("Camila Herrera", "& Andrés Mora", LeadStage.QUALIFIED, ET.BODA, date(2027, 3, 20), 220, 380000, LS.WHATSAPP, mariana, 94, "Confirmar degustación"),
            lead("XV Años Regina Leal", None, LeadStage.LOST, ET.XV_ANOS, date(2027, 5, 15), 200, 120000, LS.REDES_SOCIALES, sofia, 60, None),
        ])
        db.add(Lead(tenant_id=t2.id, first_name="Lead privado", last_name="de Hacienda Demo", phone="+523312345678", stage=LeadStage.NEW, budget=Decimal(50000)))
        db.commit()
        print("Datos demo creados. Contraseña de desarrollo en app/seed.py (DEV_PASSWORD).")


if __name__ == "__main__":
    run()
