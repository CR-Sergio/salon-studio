"""Límite de intentos en la autenticación (security-review del Paso 0, DEC 12/11/2026).

shortcut: contador en memoria del proceso; con varios workers o réplicas del core-api, pasarlo a Redis (ya está en el stack).
"""
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()

TRUSTED_PROXIES = {p.strip() for p in os.environ.get("TRUSTED_PROXIES", "127.0.0.1,::1").split(",") if p.strip()}
# Por correo + IP (no solo por correo): un tercero no puede bloquear la cuenta de alguien fallando su contraseña
LOGIN_PER_EMAIL = (10, 300)  # 10 fallos cada 5 minutos por correo desde la misma IP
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


def client_ip(request: Request) -> str:
    """IP del cliente. Detrás del proxy de la web (Next) el socket es el proxy: solo entonces se cree en el último
    X-Forwarded-For (lo agrega el proxy); de cualquier otro origen el encabezado se ignora (se podría falsificar)."""
    peer = request.client.host if request.client else "?"
    forwarded = request.headers.get("x-forwarded-for", "")
    if peer in TRUSTED_PROXIES and forwarded:
        return forwarded.split(",")[-1].strip() or peer
    return peer


def reset() -> None:
    with _lock:
        _hits.clear()
