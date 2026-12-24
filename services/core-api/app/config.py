import os
from urllib.parse import urlsplit

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://salon:salon@127.0.0.1:5433/salon")
DB_POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "40"))  # conexiones como máximo; caben en las 100 de PostgreSQL junto con el broker
DB_POOL_TIMEOUT = float(os.environ.get("DB_POOL_TIMEOUT", "5"))  # segundos de espera antes de contestar 503
JWT_SECRET = os.environ.get("JWT_SECRET", "")  # obligatorio; se valida al arrancar (app/main.py)
JWT_EXPIRE_MINUTES = int(os.environ.get("JWT_EXPIRE_MINUTES", "720"))
# Cookie de sesión solo por HTTPS; en desarrollo por http://localhost se apaga con COOKIE_SECURE=0
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "1") != "0"
CORS_ORIGINS = [o for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o]
# Fase 3 (P-38, P-39): broker de WhatsApp y simulador. El simulador nunca en producción (MrM 14/11/2026).
APP_ENV = os.environ.get("APP_ENV", "development")
WHATSAPP_BROKER_URL = os.environ.get("WHATSAPP_BROKER_URL", "http://127.0.0.1:8003")
WHATSAPP_SIMULATOR = os.environ.get("WHATSAPP_SIMULATOR", "0") == "1"
if WHATSAPP_SIMULATOR and APP_ENV not in {"development", "test"}:  # lista permitida (security-review Sprint 9)
    raise RuntimeError(f"WHATSAPP_SIMULATOR=1 no se permite con APP_ENV={APP_ENV} (solo development o test)")
# B04 (Sprint 10): base de los enlaces públicos (propuesta firmada, acceso del anfitrión)
WEB_PUBLIC_URL = os.environ.get("WEB_PUBLIC_URL", "http://localhost:3000").rstrip("/")
if APP_ENV == "production" and (not os.environ.get("WEB_PUBLIC_URL") or urlsplit(WEB_PUBLIC_URL).hostname in {"localhost", "127.0.0.1"}):
    raise RuntimeError("Falta WEB_PUBLIC_URL con el dominio público de la web (no localhost): los enlaces de B04 y del anfitrión salen de ahí")
