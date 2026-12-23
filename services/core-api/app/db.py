from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import DATABASE_URL, DB_POOL_SIZE, DB_POOL_TIMEOUT

# Una conexión por cada hilo que atiende peticiones (40 en Starlette): con menos, las que sobran esperan sin necesidad (#87)
engine = create_engine(DATABASE_URL, pool_size=DB_POOL_SIZE // 2, max_overflow=DB_POOL_SIZE - DB_POOL_SIZE // 2, pool_timeout=DB_POOL_TIMEOUT,
                       pool_pre_ping=True, hide_parameters=True)  # los errores no llevan al log teléfonos, alergias ni motivos
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as db:
        yield db
