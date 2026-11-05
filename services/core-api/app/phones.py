"""Teléfonos en E.164 (DEC: México por defecto). Lo necesita el bot de WhatsApp de la Fase 3 (SRS §3)."""
import re

import phonenumbers


def to_e164(raw: str, region: str = "MX") -> str:
    """Normaliza a E.164 o lanza ValueError si el número no es válido."""
    digits = re.sub(r"\D", "", raw)
    # WhatsApp entrega móviles de México con el "1" que se eliminó en 2019: 52 1 + 10 dígitos
    candidate = "+52" + digits[3:] if re.fullmatch(r"521\d{10}", digits) else raw
    try:
        number = phonenumbers.parse(candidate, region)
    except phonenumbers.NumberParseException:
        raise ValueError("Teléfono no válido")
    if not phonenumbers.is_valid_number(number):
        raise ValueError("Teléfono no válido")
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
