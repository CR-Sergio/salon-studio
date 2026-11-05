import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://salon:salon@localhost:5433/salon")
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-solo-local-cambiar-en-produccion")
JWT_EXPIRE_MINUTES = int(os.environ.get("JWT_EXPIRE_MINUTES", "720"))
CORS_ORIGINS = [o for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o]
