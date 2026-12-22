"""Datos demo para desarrollo local: `python -m app.seed` (solo si la base está vacía).

Dos tenants para probar el aislamiento. Los leads del tenant 1 salen del mockup A02.
Credenciales SOLO de desarrollo (dominio reservado .example):
  mariana@salon-studio.example  (ADMIN · Gerencia General)
  carlos@salon-studio.example   (SALES)
  sofia@salon-studio.example    (SALES)
  admin@hacienda-demo.example   (ADMIN del tenant 2)
  plataforma@salon-studio.example (PLATFORM_OWNER: panel del super admin, sin salón)
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app.clock import tenant_today
from app.db import SessionLocal
from app.models import (
    Appointment, AppointmentStatus, CatalogCategory, ChargeUnit, DecorationCatalog, EventType as ET, Lead,
    LeadSource as LS, LeadStage, Location, Module, Tenant, User, UserRole, Coupon, Quotation, QuotationItem, QuotationStatus, Payment, PaymentKind,
)
from app.security import hash_password

DEV_PASSWORD = "salon2026"

# Sprint 6 · texturas de los insumos demo: las fotos que el mockup A08 muestra para esos mismos insumos
# (mockups-stitch/mockups/A08-catalogo/screen.html). Insumos sin foto en A08 quedan sin textura: el render lo avisa.
A08_TEXTURES = {
    "INS-SIL-042": "https://lh3.googleusercontent.com/aida-public/AB6AXuBLnSHFp876k83WB2kh2vo_scHco4HYItDzKwXSso5-DETno59lndlDLVeL_8Azu82lkrcfHbrKOhzBxxViPFzLPHNno_pqUzLaiWM4JahbZSbD8bPZihlSfS0Xd5liGyo6Sa17v9Mk8i-BS5TCrapBvlcndJPIkgaChyl60UnUSjZNKw8fbYx9-cq2UKtTd-OCj7gCi1cvV5kt0LMqbwPkT0pEUlTDNIE-XyL4CGx6NwpgJX3rlLAt6ni09pYgu-YbQSa09lsG2qc",  # Detailed architectural photograph of an authenti
    "INS-SIL-008": "https://lh3.googleusercontent.com/aida-public/AB6AXuCiheRCic72ug9mV0K6tmsg4tRTRQD8ZrEXyj0ucQ51RsKgS3xeqxbWPgjyYPwSaMo1O_Q0seSQYXY5kZTTIQXLiOSS-QeRGsuEGkpGsFvqZOP3OTZwralcTGZd3lR1U1645LBXSJGhRDI00fC1BSRk9qz5wdAxL740i0FxRfRDu3kAMfmzxfAd6jWYcUdluyVDSVBPi-iCsuk2Hv6eBjkdmb9tWza-xy0bpUCMqcj90Tzo4vYCFkpZi7l7WctxUv4QzAv7hhDc-3M",  # High-end photograph of classic Tiffany gold banq
    "INS-MAN-019": "https://lh3.googleusercontent.com/aida-public/AB6AXuC-uUNsZf9pmvcZx_EEwta9GUejpWxuyPgdDjhEbr96btyOUYskZmQF8jIsqfMdjHjCJ1h8Y-xXNhCf8iqh8fEWKEq7yo1p3P9LxietG2JNM0nHN2or9IHwUyVpQ9vmYHdoAdQ8fZD90Kg2YCO0K3Q5v5cu5DeiLEWnPah2KmpK8x7c2YRdhUaa4-M2gqhuZdKJunbAINv2KLTQ9WP-eRRAZR_BbQBQLgLWipVWr7xjqugOfLwEHAajJE8a8l1fTxnwdTnbg9kXnZY",  # Editorial still life photograph of rich terracot
    "INS-FLR-008": "https://lh3.googleusercontent.com/aida-public/AB6AXuCSVnCZOX24c4pHME8s95VaCiC0RIoLH2JLes2tW-yYy5KDcs2bKA-4g-p9hoxDUC4huklpFTDEeWmZ3-KGUDUlF0Z0w_sc5mO4WbT4WAhzE46em2fLrQ7UV36-9FOAdCYGZi2r1Y2VKVSodH1wNHoz2XM6uQ2JfBpbReOgPBTDqr1ay8pNJ_xD3uVj9B6BbYiGO_bwP_uZjKqiVxlrCdq7NXQ1oYJ_5yCR4pFBwzZ-uvz-NwevReDdEYkWmvqFkS6pi3U4zpy1xM0",  # Close-up photograph of an elevated grand wedding
    "INS-VAJ-003": "https://lh3.googleusercontent.com/aida-public/AB6AXuA9G59lgjPyT_nQ1Dj2R6wSukuiiaOah2O8_V27KJu6jlmkqo9lw5Fj-yAe6YOfYj4INh_RgxXHQ5R2jcgVi0ON988xu5lrjCep-GIK0NYbMNW3SIFu2EtQfyKb6JgrfT5g3hUeeeP54GtWX5_Jhqra6EjrBo9OCIBZRqGeSrTIoOkZUQHnc0bQX6-4w0Nab7KPFEw3SeUCTWIg_aOgtX0eP83vxfCTXuCcFLJAatiwMHHM9CfB2InC-8mK1YO487Eg49E6g5n9XIk",  # Refined close-up photo of luxury porcelain dinne
}


# DEC 07/11/2026 (modo Vestir): muestras que faltaban en el catálogo demo, con imágenes de licencia libre que permiten
# uso comercial (fuentes y licencias en docs/CATALOGO_DEMO_FUENTES.md). (categoría, nombre, SKU, precio, unidad, textura)
VESTIR_ITEMS = [
    ("MANTELERIA_TEXTILES", "Servilleta de tela con aro metálico", "INS-SER-001", 18, "POR_PIEZA",
     "https://upload.wikimedia.org/wikipedia/commons/5/53/Napkin_ring.jpg"),
    ("VAJILLA_CRISTALERIA", "Cubertería dorada", "INS-CUB-002", 35, "POR_PIEZA",
     "https://live.staticflickr.com/2714/4287595120_199298e9c3_b.jpg"),
    ("VAJILLA_CRISTALERIA", "Copa de cristal con filo de oro", "INS-COP-004", 22, "POR_PIEZA",
     "https://ids.si.edu/ids/deliveryService?id=CHSDM-D0191EED93852-000001"),
    ("DISENO_FLORAL", "Centro bajo cilíndrico con rosas pastel", "INS-FLR-012", 650, "POR_PIEZA",
     "https://live.staticflickr.com/78/164578909_51f245d3fa_b.jpg"),
]


def seed_vestir(db) -> None:
    """Agrega las muestras de VESTIR_ITEMS al catálogo de Mariana si no existen (no toca lo que ya hay)."""
    from decimal import Decimal

    from app.models import CatalogCategory, ChargeUnit

    mariana = db.scalar(select(User).where(User.email == "mariana@salon-studio.example"))
    if mariana is None:
        return
    have = set(db.scalars(select(DecorationCatalog.sku).where(DecorationCatalog.tenant_id == mariana.tenant_id)))
    for cat, name, sku, price, unit, url in VESTIR_ITEMS:
        if sku not in have:
            db.add(DecorationCatalog(tenant_id=mariana.tenant_id, category=CatalogCategory(cat), item_name=name, sku=sku,
                                     unit_price=Decimal(price), charge_unit=ChargeUnit(unit), texture_sample_url=url))
    db.commit()


def seed_sprint6(db) -> None:
    """Pone la textura de A08 a los insumos demo que no tienen una (no pisa lo que el salón haya capturado)."""
    mariana = db.scalar(select(User).where(User.email == "mariana@salon-studio.example"))
    if mariana is None:
        return
    items = db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == mariana.tenant_id,
                                                       DecorationCatalog.sku.in_(A08_TEXTURES), DecorationCatalog.texture_sample_url.is_(None))).all()
    for item in items:
        item.texture_sample_url = A08_TEXTURES[item.sku]
    db.commit()
    print(f"Texturas demo del Sprint 6: {len(items)} insumos con la foto de A08.")


def run() -> None:
    with SessionLocal() as db:
        if db.scalar(select(Tenant.id).limit(1)):
            print("La base ya tiene los datos del Sprint 1.")
        else:
            seed_sprint1(db)
        seed_sprint2(db)
        seed_sprint3(db)
        seed_sprint4(db)
        seed_platform(db)
        seed_sprint6(db)
        seed_vestir(db)


def seed_sprint1(db) -> None:
    pw = hash_password(DEV_PASSWORD)
    all_modules = [m.value for m in Module if m != Module.CORE]  # DEC 06/11/2026: los demo tienen todo
    t1 = Tenant(name="Salón Studio · Banquetería & Galas", modules=all_modules)
    t2 = Tenant(name="Hacienda Demo", modules=all_modules)
    db.add_all([t1, t2])
    db.flush()
    mariana = User(tenant_id=t1.id, email="mariana@salon-studio.example", full_name="Mariana Garza", role=UserRole.ADMIN, password_hash=pw)
    carlos = User(tenant_id=t1.id, email="carlos@salon-studio.example", full_name="Carlos Treviño", role=UserRole.SALES, password_hash=pw)
    sofia = User(tenant_id=t1.id, email="sofia@salon-studio.example", full_name="Sofía Villarreal", role=UserRole.SALES, password_hash=pw)
    otro = User(tenant_id=t2.id, email="admin@hacienda-demo.example", full_name="Admin Hacienda", role=UserRole.ADMIN, password_hash=pw)
    db.add_all([mariana, carlos, sofia, otro])
    db.flush()

    phones = iter(range(1000))
    today = tenant_today(db, t1.id)

    def lead(first, last, stage, etype, d, guests, budget, source, resp, score, nxt):
        return Lead(tenant_id=t1.id, first_name=first, last_name=last, phone=f"+52818249{next(phones):04d}", stage=stage,
                    event_type=etype, tentative_date=d, guest_count=guests, budget=Decimal(budget), source=source,
                    assigned_user_id=resp.id, score=score, next_action=nxt)

    db.add_all([
        lead("Fernanda Garza", "& Rodrigo Sada", LeadStage.NEW, ET.BODA, today + timedelta(days=60), 320, 340000, LS.WHATSAPP, mariana, 96, "Enviar brochure preliminar de salones"),
        lead("Gala Anual Banregio Finanzas", None, LeadStage.NEW, ET.CORPORATIVO, date(2026, 12, 5), 180, 95000, LS.WEB, carlos, 88, "Llamada de calificación con compras"),
        lead("Valeria Ramos", "& Mateo Ruiz", LeadStage.CONTACTED, ET.BODA, date(2027, 3, 20), 250, 240000, LS.WHATSAPP, mariana, 94, "Agendar visita técnica con los novios"),
        lead("XV Años Paulina Zambrano", None, LeadStage.CONTACTED, ET.XV_ANOS, date(2027, 4, 17), 300, 140000, LS.REFERIDO, carlos, 89, "Enviar paquete de banquete 4 tiempos"),
        lead("Lucía Canales", "& Andrés Clariond", LeadStage.APPOINTMENT, ET.BODA, today + timedelta(days=90), 400, 420000, LS.REFERIDO, mariana, 98, "Recorrido en Salón Gran Imperial con montaje muestra"),
        lead("Cena de Gala Ternium México", None, LeadStage.APPOINTMENT, ET.CORPORATIVO, date(2026, 12, 18), 280, 200000, LS.WEB, sofia, 91, "Degustación ejecutiva de mixología y canapés"),
        lead("Ana Paula Santos", "& Mauricio Sada", LeadStage.PROPOSAL_SENT, ET.BODA, today + timedelta(days=45), 260, 310000, LS.WHATSAPP, mariana, 95, "Seguimiento de propuesta de menú"),
        lead("Camila Herrera", "& Andrés Mora", LeadStage.QUALIFIED, ET.BODA, date(2027, 3, 20), 220, 380000, LS.WHATSAPP, mariana, 94, "Confirmar degustación"),
        lead("XV Años Regina Leal", None, LeadStage.LOST, ET.XV_ANOS, date(2027, 5, 15), 200, 120000, LS.REDES_SOCIALES, sofia, 60, None),
    ])
    db.add(Lead(tenant_id=t2.id, first_name="Lead privado", last_name="de Hacienda Demo", phone="+523312345678", stage=LeadStage.NEW, budget=Decimal(50000)))
    db.commit()
    print("Datos demo del Sprint 1 creados. Contraseña de desarrollo en app/seed.py (DEV_PASSWORD).")


def seed_sprint2(db) -> None:
    """Recintos, catálogo (insumos de A06/A08) y citas del tenant demo. Solo si aún no hay recintos."""
    mariana = db.scalar(select(User).where(User.email == "mariana@salon-studio.example"))
    if mariana is None or db.scalar(select(Location.id).where(Location.tenant_id == mariana.tenant_id).limit(1)):
        print("Datos del Sprint 2: ya existen o no hay tenant demo.")
        return
    t = mariana.tenant_id
    point = lambda lat, lng: func.ST_GeogFromText(f"SRID=4326;POINT({lng} {lat})")
    # aforos y medidas de A09
    salon = Location(tenant_id=t, name="Salón Gran Imperial", address="Av. Constitución 1000, Monterrey, N.L.", geo_coordinates=point(25.6714, -100.3093),
                     banquet_capacity=500, cocktail_capacity=650, area_m2=Decimal(540), length_m=Decimal(30), width_m=Decimal(18))
    jardin = Location(tenant_id=t, name="Jardín Principal", address="Carretera Nacional km 268, Monterrey, N.L.", geo_coordinates=point(25.5622, -100.2410),
                      banquet_capacity=350, cocktail_capacity=480, area_m2=Decimal(420))
    db.add_all([salon, jardin])
    db.flush()
    C, U = CatalogCategory, ChargeUnit
    items = [
        (C.RENTA_RECINTO, "Renta exclusiva Salón Gran Imperial & Jardines", "REN-SGI-01", 120000, U.POR_EVENTO),
        (C.BANQUETE, "Menú Gala 4 tiempos (selección personalizada)", "BAN-GAL-04", 650, U.POR_PERSONA),
        (C.BEBIDAS, "Barra libre internacional premium (8 horas)", "BEB-BLP-08", 250, U.POR_PERSONA),
        (C.SILLERIA_MOBILIARIO, "Silla Crossback roble envejecido", "INS-SIL-042", 185, U.POR_PIEZA),
        (C.SILLERIA_MOBILIARIO, "Silla Tiffany Dorada Clásica", "INS-SIL-008", 160, U.POR_PIEZA),
        (C.MANTELERIA_TEXTILES, "Mantel Velvet Terracota", "INS-MAN-019", 490, U.POR_MESA),
        (C.MANTELERIA_TEXTILES, "Mantelería Velvet color champaña", "INS-MAN-021", 490, U.POR_MESA),
        (C.DISENO_FLORAL, "Centro de mesa Imperial Alto", "INS-FLR-008", 1150, U.POR_PIEZA),
        (C.VAJILLA_CRISTALERIA, "Plato base cristal con filo dorado", "INS-VAJ-003", 45, U.POR_PIEZA),
        (C.ILUMINACION, "Techo de luces LED cielo estrellado", "INS-ILU-007", 18000, U.POR_EVENTO),
        (C.PISTA_ESCENARIO, "Pista de acrílico iluminado", "INS-PIS-002", 22000, U.POR_EVENTO),
        (C.LOGISTICA_PERSONAL, "Coordinador ejecutivo de banquete y concierge", "LOG-COO-01", 18000, U.POR_SERVICIO),
        (C.LOGISTICA_PERSONAL, "Valet parking y seguridad privada", "LOG-VAL-01", 15720, U.POR_SERVICIO),
    ]
    db.add_all(DecorationCatalog(tenant_id=t, category=c, item_name=n, sku=sku, unit_price=Decimal(p), charge_unit=u) for c, n, sku, p, u in items)
    leads = {l.first_name: l for l in db.scalars(select(Lead).where(Lead.tenant_id == t))}
    for name in ("Lucía Canales", "Camila Herrera", "Fernanda Garza", "Valeria Ramos"):
        if name in leads:
            leads[name].preferred_location_id = salon.id
    if "Ana Paula Santos" in leads:
        leads["Ana Paula Santos"].preferred_location_id = jardin.id
    mx = timezone(timedelta(hours=-6))  # Monterrey
    def upcoming(days: int, hour: int, minute: int) -> datetime:  # relativas a hoy: la demo siempre tiene citas próximas
        return datetime.combine(date.today() + timedelta(days=days), datetime.min.time(), tzinfo=mx).replace(hour=hour, minute=minute)
    for name, title, when, loc in (
        ("Lucía Canales", "Recorrido con montaje muestra", upcoming(2, 17, 0), salon),
        ("Cena de Gala Ternium México", "Visita técnica directiva", upcoming(5, 11, 30), salon),
        ("Camila Herrera", "Recorrido de salón y degustación", upcoming(12, 11, 0), salon),
    ):
        if name in leads:
            db.add(Appointment(tenant_id=t, lead_id=leads[name].id, title=title, scheduled_at=when, location_id=loc.id,
                               status=AppointmentStatus.CONFIRMED, created_by=mariana.id))
    db.commit()
    print("Datos demo del Sprint 2 creados: 2 recintos, 13 insumos y 3 citas.")



def seed_sprint3(db) -> None:
    """Reglas por defecto, cupones de A07, horas extra (POR_HORA) y una cotización de ejemplo (A06). Solo si no hay cupones."""
    from app.routers.business_rules import get_rules
    from app.routers.quotations import _recalculate

    mariana = db.scalar(select(User).where(User.email == "mariana@salon-studio.example"))
    if mariana is None or db.scalar(select(Coupon.id).where(Coupon.tenant_id == mariana.tenant_id).limit(1)):
        print("Datos del Sprint 3: ya existen o no hay tenant demo.")
        return
    t = mariana.tenant_id
    rules = get_rules(db, t)
    today = tenant_today(db, t)
    db.add_all([  # A07
        Coupon(tenant_id=t, code="BODA-OTONO26", discount_percentage=Decimal(10), valid_until=today + timedelta(days=25), max_uses=15),
        Coupon(tenant_id=t, code="EXPO-GALA", discount_percentage=Decimal(5), valid_until=today + timedelta(days=70), max_uses=30),
    ])
    C, U = CatalogCategory, ChargeUnit
    db.add_all(DecorationCatalog(tenant_id=t, category=c, item_name=n, sku=sku, unit_price=Decimal(p), charge_unit=u) for c, n, sku, p, u in [
        (C.LOGISTICA_PERSONAL, "Hora extra de salón (planta de luz y staff)", "EXT-SAL-01", 12500, U.POR_HORA),  # A07 · Operativo §3.1
        (C.BEBIDAS, "Hora extra de barra libre", "EXT-BAR-01", 4800, U.POR_HORA),
        (C.LOGISTICA_PERSONAL, "Desalojo tardío de proveedores (después de las 03:30)", "EXT-DES-01", 6000, U.POR_EVENTO),
    ])
    db.flush()
    camila = db.scalar(select(Lead).where(Lead.tenant_id == t, Lead.first_name == "Camila Herrera"))
    if camila:
        q = Quotation(tenant_id=t, lead_id=camila.id, quote_number="COT-0001", status=QuotationStatus.DRAFT, event_date=camila.tentative_date,
                      guest_count=camila.guest_count, location_id=camila.preferred_location_id, valid_until=today + timedelta(days=rules.quote_validity_days))
        db.add(q)
        db.flush()
        by_sku = {i.sku: i for i in db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == t))}
        for sku, qty in (("REN-SGI-01", 1), ("BAN-GAL-04", 220), ("BEB-BLP-08", 220), ("INS-SIL-042", 220), ("INS-MAN-021", 22),
                         ("INS-FLR-008", 22), ("LOG-COO-01", 1), ("LOG-VAL-01", 1)):  # conceptos de A06
            i = by_sku.get(sku)
            if i:
                db.add(QuotationItem(quotation_id=q.id, catalog_item_id=i.id, item_name=i.item_name, category=i.category,
                                     charge_unit=i.charge_unit, quantity=Decimal(qty), unit_price=i.unit_price))
        db.flush()
        _recalculate(db, q)
    db.commit()
    print("Datos demo del Sprint 3 creados: reglas, 2 cupones, 3 insumos de horas extra y la cotización COT-0001.")


def seed_platform(db) -> None:
    """Dueño de la plataforma (DEC 06/11/2026). El proveedor LOCAL es el activo por defecto."""
    if db.scalar(select(User.id).where(User.role == UserRole.PLATFORM_OWNER).limit(1)):
        return
    db.add(User(tenant_id=None, email="plataforma@salon-studio.example", full_name="Dueño de la plataforma",
                role=UserRole.PLATFORM_OWNER, password_hash=hash_password(DEV_PASSWORD)))
    db.commit()
    print("Usuario PLATFORM_OWNER de desarrollo creado.")


def seed_sprint4(db) -> None:
    """Ciclo comercial de demo con los mismos endpoints del flujo (Operativo §2.2-§2.3). Solo si no hay pagos."""
    from app.routers import quotations as qr
    from app.schemas import PaymentIn, QuotationCreate, QuotationItemIn

    mariana = db.scalar(select(User).where(User.email == "mariana@salon-studio.example"))
    if mariana is None or db.scalar(select(Payment.id).where(Payment.tenant_id == mariana.tenant_id).limit(1)):
        print("Datos del Sprint 4: ya existen o no hay tenant demo.")
        return
    t = mariana.tenant_id
    by_sku = {i.sku: i for i in db.scalars(select(DecorationCatalog).where(DecorationCatalog.tenant_id == t))}
    leads = {l.first_name: l for l in db.scalars(select(Lead).where(Lead.tenant_id == t))}

    def quote(name: str, guests_items: bool = True):
        q = qr.create_quotation(QuotationCreate(lead_id=leads[name].id), mariana, db)
        for sku, per_guest in (("REN-SGI-01", False), ("BAN-GAL-04", True), ("BEB-BLP-08", True)):
            qty = Decimal(leads[name].guest_count or 1) if per_guest else Decimal(1)
            qr.add_item(q.id, QuotationItemIn(catalog_item_id=by_sku[sku].id, quantity=qty), mariana, db)
        return qr.send_quotation(q.id, mariana, db)

    for name in ("Lucía Canales", "Fernanda Garza"):  # evento confirmado con anticipo
        if name in leads:
            q = quote(name)
            qr.accept_quotation(q.id, None, mariana, db)
            qr.register_payment(q.id, PaymentIn(kind=PaymentKind.DEPOSIT, amount=Decimal(q.breakdown["payments"][0]["amount"])), mariana, db)
    if "Ana Paula Santos" in leads:  # propuesta enviada, esperando respuesta
        quote("Ana Paula Santos")
    print("Datos demo del Sprint 4 creados: 2 eventos confirmados con anticipo y 1 propuesta enviada.")


if __name__ == "__main__":
    run()
