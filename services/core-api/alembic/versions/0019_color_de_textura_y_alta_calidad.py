"""catálogo: color del material de la textura (revisión de calidad del Sprint 6) · Sprint 7

Los parches anteriores eran el recorte central de la foto de muestra (con todo lo que la rodea): se descartan para que
el siguiente render los vuelva a procesar solo con el insumo (texture.material) y su color.

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-06 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('decoration_catalog', sa.Column('texture_color', sa.String(length=7), nullable=True))
    op.execute("UPDATE decoration_catalog SET texture_source_url = NULL, texture_patch_url = NULL, embedding = NULL")


def downgrade() -> None:
    op.drop_column('decoration_catalog', 'texture_color')
