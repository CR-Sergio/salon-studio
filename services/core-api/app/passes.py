"""Pase QR del invitado (P-41 · SPRINT11_DISENO §7).

Token `v1.<evento>.<invitado>.<firma>` en base64url sin relleno: firma Ed25519 de `v1.<evento>.<invitado>` con la llave del
tenant. Ed25519 es determinista, así que el mismo invitado siempre recibe el mismo pase (R2, R2b) y nunca hay un segundo
pase válido. La base guarda solo `qr_code_hash` = SHA-256 del token.

En la puerta (Fase 4), un pase vale solo si la firma es buena con la llave PÚBLICA que bajó el escáner, el evento es el
suyo y el hash está en la lista de confirmados de ese evento (R1). Todo eso corre sin red: `validate_at_door` es pura.
"""
import base64
import hashlib
import io
import uuid
from typing import Iterable, Literal

import segno
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ai
from app.branding import DEFAULT_PALETTE
from app.models import Tenant

VERSION = "v1"


class InvalidPass(Exception):
    def __init__(self, reason: Literal["FORMAT", "SIGNATURE", "OTHER_EVENT", "NOT_CONFIRMED"]):
        super().__init__(reason)
        self.reason = reason


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def public_b64(private: Ed25519PrivateKey) -> str:
    return _b64(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


def private_raw_b64(private: Ed25519PrivateKey) -> str:
    return _b64(private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))


def sign(private: Ed25519PrivateKey, event_id: uuid.UUID, guest_id: uuid.UUID) -> str:
    message = f"{VERSION}.{_b64(event_id.bytes)}.{_b64(guest_id.bytes)}"
    return f"{message}.{_b64(private.sign(message.encode()))}"


def qr_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify(public_key: str, token: str, event_id: uuid.UUID) -> uuid.UUID:
    """Formato, firma y evento del escáner. Devuelve el invitado o lanza InvalidPass. Solo la llave pública."""
    parts = (token or "").split(".")
    if len(parts) != 4 or parts[0] != VERSION:
        raise InvalidPass("FORMAT")
    try:
        event, guest, signature = (_unb64(p) for p in parts[1:])
        if len(event) != 16 or len(guest) != 16 or len(signature) != 64:
            raise ValueError
    except ValueError:
        raise InvalidPass("FORMAT")
    try:
        Ed25519PublicKey.from_public_bytes(_unb64(public_key)).verify(signature, ".".join(parts[:3]).encode())
    except (InvalidSignature, ValueError):
        raise InvalidPass("SIGNATURE")
    if uuid.UUID(bytes=event) != event_id:
        raise InvalidPass("OTHER_EVENT")
    return uuid.UUID(bytes=guest)


def door_list(rows: Iterable[dict]) -> dict[str, dict]:
    """La lista del evento que baja el escáner (§7): {qr_code_hash: {name, party_size, table, menu_counts}}, solo CONFIRMED."""
    return {r["qr_code_hash"]: {k: r[k] for k in ("name", "party_size", "table", "menu_counts")} for r in rows if r["qr_code_hash"]}


def validate_at_door(public_key: str, token: str, event_id: uuid.UUID, confirmed: dict[str, dict]) -> dict:
    """Firma buena + evento del escáner + hash en la lista de confirmados (R1). La firma sola no basta: el token es
    determinista y no se puede revocar. Un evento cancelado baja una lista vacía (11b)."""
    verify(public_key, token, event_id)
    entry = confirmed.get(qr_hash(token))
    if entry is None:
        raise InvalidPass("NOT_CONFIRMED")
    return entry


def admits(entry: dict, entered: int) -> bool:
    """R7: un pase de N deja entrar a N como máximo (con un escáner, o varios con red; Q19 para varios sin red)."""
    return entered < entry["party_size"]


def ensure_tenant_keys(db: Session, tenant_id: uuid.UUID) -> Ed25519PrivateKey:
    """La llave del tenant; se crea la primera vez, con FOR UPDATE sobre el tenant (dos confirmaciones no crean dos)."""
    enc = db.scalar(select(Tenant.pass_private_key_enc).where(Tenant.id == tenant_id))
    if enc:  # lo normal: ya existe y no hace falta el candado
        return Ed25519PrivateKey.from_private_bytes(_unb64(ai.decrypt(enc)["ed25519"]))
    tenant = db.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update().execution_options(populate_existing=True))
    if tenant.pass_private_key_enc:
        return Ed25519PrivateKey.from_private_bytes(_unb64(ai.decrypt(tenant.pass_private_key_enc)["ed25519"]))
    private = Ed25519PrivateKey.generate()
    tenant.pass_private_key_enc = ai.encrypt({"ed25519": private_raw_b64(private)})
    tenant.pass_public_key = public_b64(private)
    db.flush()
    return private


# Fuentes con acentos y "×": DejaVu en Docker (fonts-dejavu-core), Arial o Segoe en Windows. La de Pillow no trae "ó".
FONTS = ("DejaVuSans.ttf", "arial.ttf", "segoeui.ttf", "LiberationSans-Regular.ttf")


def _font(size: int) -> ImageFont.ImageFont:
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    """El texto en renglones que caben en `width`; una palabra más ancha que el renglón se parte."""
    lines, line = [], ""
    for word in text.split():
        if line and draw.textlength(f"{line} {word}", font=font) > width:
            lines, line = [*lines, line], ""
        line = f"{line} {word}".strip()
        while draw.textlength(line, font=font) > width:
            cut = next(n for n in range(len(line) - 1, 0, -1) if n == 1 or draw.textlength(line[:n], font=font) <= width)
            lines, line = [*lines, line[:cut]], line[cut:]
    return [*lines, line] if line else lines or [""]


def pass_image(token: str, name: str, party_size: int, counts_text: str, table: str, event_title: str,
               colors: dict[str, str] = DEFAULT_PALETTE) -> bytes:
    """C03: nombre, pases y reparto (Q5), mesa y QR. El QR lleva el token completo (corrección M). La imagen crece con los textos."""
    qr = segno.make(token, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=8, border=4)
    code = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    width = max(code.width + 80, 640)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    pases = "1 pase" if party_size == 1 else f"{party_size} pases"

    def block(text: str, size: int, color: str) -> list[tuple[str, ImageFont.ImageFont, str, int]]:
        font = _font(size)
        return [(line, font, color, round(size * 1.35)) for line in _wrap(measure, text, font, width - 64)]

    title = block(event_title, 30, "white")
    header = 50 + sum(step for *_, step in title)
    body = [block(f"{name} · {pases}", 28, colors["dark"]), block(counts_text, 24, colors["primary"]), block(table, 24, colors["dark"])]
    img = Image.new("RGB", (width, header + 20 + code.height + sum(step for b in body for *_, step in b) + 14 * len(body) + 40), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width, header], fill=colors["dark"])

    def write(lines, y: int) -> int:
        for line, font, color, step in lines:
            draw.text((32, y), line, fill=color, font=font)
            y += step
        return y

    write(title, 25)
    img.paste(code, ((width - code.width) // 2, header + 20))
    y = header + 30 + code.height
    for lines in body:
        y = write(lines, y) + 14
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
