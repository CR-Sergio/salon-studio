"""Plantillas por giro (DEC 23/12/2026): una empresa nueva arranca con todo lleno y solo se corrige lo distinto.

Las reglas parten de pricing.default_rules (Operativo §2.2, §3.1). El catálogo base entra sin precio y fuera del
cotizador: ningún precio inventado puede llegar a un cliente.
"""
from app.models import CatalogCategory as C, ChargeUnit as U, EventType as ET, Module as M

BASE_CATALOG = [
    (C.RENTA_RECINTO, "Renta del recinto", "REN-001", U.POR_EVENTO),
    (C.BANQUETE, "Banquete 3 tiempos", "BAN-001", U.POR_PERSONA),
    (C.BANQUETE, "Banquete 4 tiempos", "BAN-002", U.POR_PERSONA),
    (C.BEBIDAS, "Barra libre nacional", "BEB-001", U.POR_PERSONA),
    (C.BEBIDAS, "Refrescos y aguas", "BEB-002", U.POR_PERSONA),
    (C.SILLERIA_MOBILIARIO, "Silla", "SIL-001", U.POR_PIEZA),
    (C.MANTELERIA_TEXTILES, "Mantel para mesa redonda", "MAN-001", U.POR_PIEZA),
    (C.LOGISTICA_PERSONAL, "Hora extra de salón", "EXT-001", U.POR_HORA),
]

TEMPLATES = {
    "BODAS_GALAS": {
        "name": "Salón de bodas y galas", "description": "Bodas, XV años y aniversarios con banquete propio.", "icon": "favorite",
        "brand": {"primary_color": "#7B5811", "dark_color": "#121C2A"},
        "modules": [M.AMBIENTACION_IA, M.WHATSAPP_COMERCIAL, M.WHATSAPP_INVITADOS, M.CROQUIS_2D, M.CHECKIN_QR],
        "event_types": {},
        "stage_labels": {},
        "rules": {},
        "catalog": [*BASE_CATALOG, (C.DISENO_FLORAL, "Centro de mesa floral", "FLR-001", U.POR_PIEZA),
                    (C.PISTA_ESCENARIO, "Pista de baile", "PIS-001", U.POR_EVENTO)],
    },
    "JARDIN_HACIENDA": {
        "name": "Jardín o hacienda", "description": "Eventos al aire libre, con renta de exteriores.", "icon": "park",
        "brand": {"primary_color": "#3F6B3A", "dark_color": "#1D2A1E"},
        "modules": [M.AMBIENTACION_IA, M.WHATSAPP_COMERCIAL, M.WHATSAPP_INVITADOS, M.CROQUIS_2D, M.CHECKIN_QR],
        "event_types": {},
        "stage_labels": {"APPOINTMENT": "Recorrido agendado"},
        "rules": {},
        "catalog": [*BASE_CATALOG, (C.EXTERIORES, "Carpa", "EXT-002", U.POR_EVENTO),
                    (C.ILUMINACION, "Iluminación de jardín", "ILU-001", U.POR_EVENTO)],
    },
    "CORPORATIVO": {
        "name": "Centro de convenciones", "description": "Congresos, juntas y cenas de empresa.", "icon": "business_center",
        "brand": {"primary_color": "#1F5C99", "dark_color": "#14202E"},
        "modules": [M.WHATSAPP_COMERCIAL],
        "event_types": {ET.BODA: {"active": False}, ET.XV_ANOS: {"active": False}, ET.CORPORATIVO: {"label": "Congreso o convención"},
                        ET.ANIVERSARIO: {"label": "Cena de empresa"}},
        "stage_labels": {"APPOINTMENT": "Visita agendada", "WON": "Contratado"},
        "rules": {"second_payment_days_before": 45},
        "catalog": [*BASE_CATALOG, (C.BANQUETE, "Coffee break", "BAN-003", U.POR_PERSONA),
                    (C.LOGISTICA_PERSONAL, "Audio y video", "LOG-001", U.POR_EVENTO)],
    },
    "SOCIAL_FAMILIAR": {
        "name": "Salón social o infantil", "description": "Fiestas familiares, con pagos y plazos más cortos.", "icon": "cake",
        "brand": {"primary_color": "#A2356B", "dark_color": "#2A1730"},
        "modules": [M.WHATSAPP_COMERCIAL],
        "event_types": {ET.BODA: {"active": False}, ET.CORPORATIVO: {"active": False}, ET.ANIVERSARIO: {"label": "Cumpleaños o aniversario"}},
        "stage_labels": {},
        "rules": {"second_payment_days_before": 30, "final_payment_days_before": 7},
        "catalog": [*BASE_CATALOG, (C.LOGISTICA_PERSONAL, "Animador", "LOG-002", U.POR_EVENTO)],
    },
}
