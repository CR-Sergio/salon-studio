"""B04 · propuesta en línea (Op §2.3, MrM 14/11/2026): enlace firmado, aceptación en línea + apartado de 48 h.

El pago va detrás de `PaymentProvider`. Hoy solo MANUAL (P-16): el anticipo lo registra el ejecutivo en A06 y ahí el
lead pasa a WON y se crea el acceso del anfitrión (P-43). La pasarela (Mercado Pago / Stripe con la cuenta del salón)
queda pendiente antes de producción: no se crean cuentas ni se integra ninguna.
"""
import base64
import hashlib
import hmac
import time
import uuid
from typing import Protocol

from app.config import JWT_SECRET, WEB_PUBLIC_URL

TOKEN_DAYS = 45  # la propuesta vence antes (vigencia de 7 días); el enlace sirve para verla después de aceptarla


def _key() -> bytes:
    return hashlib.sha256(b"propuesta-b04:" + JWT_SECRET.encode()).digest()  # llave propia derivada, no el JWT tal cual


def sign(quotation_id: uuid.UUID, now: float | None = None) -> str:
    exp = int((now or time.time()) + TOKEN_DAYS * 86400)
    payload = base64.urlsafe_b64encode(f"{quotation_id}.{exp}".encode()).decode().rstrip("=")
    mac = hmac.new(_key(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{payload}.{mac}"


def verify(token: str, now: float | None = None) -> uuid.UUID | None:
    try:
        payload, mac = token.rsplit(".", 1)
        if not hmac.compare_digest(hmac.new(_key(), payload.encode(), hashlib.sha256).hexdigest()[:32].encode(), mac.encode()):
            return None
        qid, exp = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode().split(".")
        if int(exp) < (now or time.time()):
            return None
        return uuid.UUID(qid)
    except (ValueError, UnicodeDecodeError):
        return None


def public_url(quotation_id: uuid.UUID) -> str:
    return f"{WEB_PUBLIC_URL}/propuesta/{sign(quotation_id)}"


class PaymentProvider(Protocol):
    """Interfaz de cobro del anticipo (B04). Una pasarela futura implementa `instructions` y su propio flujo."""

    code: str

    def instructions(self, tenant_name: str, whatsapp: bool) -> dict: ...


class ManualPayment:
    """P-16: el cliente paga por transferencia o en el salón y el ejecutivo lo registra en A06."""

    code = "MANUAL"

    def instructions(self, tenant_name: str, whatsapp: bool) -> dict:
        access = "recibes por WhatsApp el acceso a tu panel" if whatsapp else "tu asesor te entrega el acceso a tu panel"
        return {"provider": self.code, "title": "Pago del anticipo con tu asesor",
                "text": f"Tu asesor de {tenant_name} te comparte los datos para transferencia o pago en el salón. "
                        f"Al registrar tu anticipo, la fecha queda confirmada y {access}."}


PAYMENT_PROVIDER: PaymentProvider = ManualPayment()
