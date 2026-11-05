from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.config import DATABASE_URL
from app.models import Base

if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

# PostGIS crea tablas propias que no son del proyecto
POSTGIS_TABLES = {"spatial_ref_sys"}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "table" and name in POSTGIS_TABLES)


url = context.config.attributes.get("url", DATABASE_URL)
with create_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()
