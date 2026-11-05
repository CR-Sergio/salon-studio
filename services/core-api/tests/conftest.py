import os
from pathlib import Path

# Antes de importar la app: las pruebas usan su propia base (docker/db/init crea salon_test)
os.environ.setdefault("JWT_SECRET", "clave-solo-para-pruebas-0123456789abcdef")
os.environ.setdefault("INTERNAL_SECRET", "secreto-interno-solo-para-pruebas-0123456789")
os.environ.setdefault("AI_CREDENTIALS_KEY", "q8U3t0QpSx7vJkL2m9NcY4rWbZ1aHfE6dGiOuTyRsPw=")  # Fernet, solo pruebas
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://salon:salon@127.0.0.1:5433/salon_test")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, Tenant, User, UserRole  # noqa: E402
from app.security import create_token, hash_password  # noqa: E402
from app.modules import ALL_MODULES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def schema():
    """Base limpia + migración real de Alembic (así también se prueba la migración)."""
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} CASCADE"))


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def make_user(db):
    """Crea tenant + usuario y devuelve (user, headers con token)."""
    counter = iter(range(1000))

    def _make(role: UserRole = UserRole.SALES, tenant: Tenant | None = None, password: str = "secreto123"):
        if tenant is None:
            tenant = Tenant(name=f"Tenant {next(counter)}", modules=ALL_MODULES[1:])  # como los demo: todos los módulos
            db.add(tenant)
            db.flush()
        user = User(tenant_id=tenant.id, email=f"u{next(counter)}-{tenant.id.hex[:6]}@prueba.example",
                    full_name="Usuario Prueba", role=role, password_hash=hash_password(password))
        db.add(user)
        db.commit()
        return user, {"Authorization": f"Bearer {create_token(user)}"}

    return _make
