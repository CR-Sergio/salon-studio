"""Límite de intentos en la autenticación (security-review del Paso 0, DEC 12/11/2026).

shortcut: contador en memoria del proceso; con varios workers o réplicas del core-api, pasarlo a Redis (ya está en el stack).
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()

LOGIN_PER_EMAIL = (10, 300)  # 10 fallos cada 5 minutos por correo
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
    return request.client.host if request.client else "?"


def reset() -> None:
    with _lock:
        _hits.clear()
