"""Límite de intentos en la autenticación (security-review del Paso 0, DEC 12/11/2026).

shortcut: contador en memoria del proceso; con varios workers o réplicas del core-api, pasarlo a Redis (ya está en el stack).
"""
import ipaddress
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()

# Proxies que SOBRESCRIBEN X-Forwarded-For con la IP real (p. ej. nginx con `proxy_set_header X-Forwarded-For
# $remote_addr`). El proxy de Next NO lo hace (reenvía lo que mande el cliente), así que por defecto no se confía en nadie.
TRUSTED_PROXIES = {p.strip() for p in os.environ.get("TRUSTED_PROXIES", "").split(",") if p.strip()}
LOGIN_PER_EMAIL_IP = (10, 300)  # 10 fallos cada 5 min por correo desde la misma IP: un tercero no bloquea al dueño
LOGIN_PER_EMAIL = (50, 900)  # tope global por cuenta (no depende de la IP: falsificar IPs no reinicia el conteo)
LOGIN_PER_IP = (50, 300)  # 50 fallos por IP (varios correos desde el mismo origen)
TOTP_PER_USER = (10, 300)


def check(key: str, limit: tuple[int, int]) -> None:
    """429 si la llave ya juntó `count` fallos en la ventana (los inicios de sesión buenos no cuentan)."""
    count, window = limit
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and q[0] <= now - window:
            q.popleft()
        if len(q) >= count:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                {"code": "RATE_LIMITED", "message": "Demasiados intentos. Espera unos minutos e inténtalo de nuevo."})


def fail(*keys: str) -> None:
    now = time.monotonic()
    with _lock:
        for key in keys:
            _hits[key].append(now)


def _normalize(value: str) -> str | None:
    """IPv4 tal cual; IPv6 por su /64 (un cliente IPv6 controla todo su /64). None si no es una IP."""
    try:
        ip = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


def client_ip(request: Request) -> str:
    """IP del cliente. Solo si el socket es un proxy de confianza se usa el último X-Forwarded-For; de cualquier otro
    origen el encabezado se ignora (se podría falsificar)."""
    peer = request.client.host if request.client else "?"
    forwarded = request.headers.get("x-forwarded-for", "")
    if peer in TRUSTED_PROXIES and forwarded:
        real = _normalize(forwarded.split(",")[-1])
        if real:
            return real
    return _normalize(peer) or peer


# (correo, IP) que completaron el inicio de sesión (contraseña y, si aplica, TOTP): el tope por cuenta no los bloquea.
# Vencen a los 30 días y se borran al cambiar la verificación (cerrar sesión no las borra). Una IP compartida nunca es "conocida".
KNOWN_TTL_S = 30 * 24 * 3600
_known_good: dict[tuple[str, str], float] = {}


def remember_success(email: str, ip: str) -> None:
    if is_shared(ip):
        return
    with _lock:
        _known_good[(email, ip)] = time.monotonic()


def is_known(email: str, ip: str) -> bool:
    with _lock:
        seen = _known_good.get((email, ip))
    return seen is not None and time.monotonic() - seen < KNOWN_TTL_S and not is_shared(ip)


def forget(email: str) -> None:
    with _lock:
        for key in [k for k in _known_good if k[0] == email]:
            del _known_good[key]


def clear_login_failures(email: str) -> None:
    """Definió una contraseña nueva con su enlace: los intentos con la que olvidó ya no lo bloquean (#140)."""
    with _lock:
        for key in [k for k in _hits if k == f"login:email:{email}" or k.startswith(f"login:email-ip:{email}:")]:
            del _hits[key]


def is_shared(ip: str) -> bool:
    """Loopback = el proxy de la web sin IP real (TRUSTED_PROXIES vacío). Lo que no es IP no se trata como compartido."""
    try:
        return ipaddress.ip_network(ip, strict=False).network_address.is_loopback
    except ValueError:
        return False


def reset() -> None:
    with _lock:
        _hits.clear()
        _known_good.clear()
