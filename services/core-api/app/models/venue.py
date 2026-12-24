"""SRS §4 · recintos, fotos, catálogo y renders."""
import enum
import uuid
from datetime import datetime
from decimal import Decimal

from geoalchemy2 import Geography, Geometry
from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, cast, DateTime, Enum, func, Index, Integer, Numeric, or_, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import column_property, Mapped, mapped_column

from app.models.base import Base, fk, Money, pk
from app.models.enums import AiJobStatus, AiProvider, AreaType, CatalogCategory, ChargeUnit, LightingPreset, PhotoStatus

EMBEDDING_DIM = 768  # SigLIP base (google/siglip-base-patch16-224), DEC P-27/P-31


class Location(Base):  # SRS §4 LOCATIONS
    __tablename__ = "locations"
    __table_args__ = (Index("ix_locations_geo_coordinates", "geo_coordinates", postgresql_using="gist"),)
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    geo_coordinates = mapped_column(Geography("POINT", srid=4326, spatial_index=False), nullable=True)
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")  # DEC P-2
    lat = column_property(func.ST_Y(cast(geo_coordinates, Geometry)))
    lng = column_property(func.ST_X(cast(geo_coordinates, Geometry)))
    # DEC: capacidades (Operativo §1.1, §3.1) y medidas métricas reales (Operativo §2.4) · A09
    banquet_capacity: Mapped[int | None] = mapped_column(Integer)
    cocktail_capacity: Mapped[int | None] = mapped_column(Integer)
    area_m2: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    length_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    width_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))


class LocationPhoto(Base):  # SRS §4 LOCATION_PHOTOS
    __tablename__ = "location_photos"
    id: Mapped[uuid.UUID] = pk()
    location_id: Mapped[uuid.UUID] = fk("locations.id")
    area_type: Mapped[AreaType] = mapped_column(Enum(AreaType, name="area_type"))
    raw_photo_url: Mapped[str] = mapped_column(Text)  # s3://bucket/llave (privada; se ve con URL firmada)
    depth_map_url: Mapped[str | None] = mapped_column(Text)  # Z-buffer PNG de 16 bits (SRS §2.3 paso 1)
    # DEC P-27: columnas extra
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    segmentation_url: Mapped[str | None] = mapped_column(Text)  # mapa de etiquetas del paso 2 (Grounding DINO + SAM 2)
    label: Mapped[str | None] = mapped_column(String(120))  # "Cámara: Perspectiva Central 01" (A05)
    status: Mapped[PhotoStatus] = mapped_column(Enum(PhotoStatus, name="photo_status"), default=PhotoStatus.PROCESSING)
    # Plan Fase 2: se archiva (no se borra) si ya se usó en renders
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # DEC 06/11/2026: corrección manual (clases que el ADMIN apagó) y versión de las máscaras (llave de caché del Sprint 6)
    disabled_classes: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    masks_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class DecorationCatalog(Base):  # SRS §4 DECORATION_CATALOG · catálogo de banquetes/servicios (SRS §6, DEC P-7)
    __tablename__ = "decoration_catalog"
    # SKU único entre los insumos vigentes; uno archivado libera su SKU
    __table_args__ = (
        Index("uq_catalog_tenant_sku_active", "tenant_id", "sku", unique=True, postgresql_where=text("archived_at IS NULL")),
    )
    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    category: Mapped[CatalogCategory] = mapped_column(Enum(CatalogCategory, name="catalog_category"))
    item_name: Mapped[str] = mapped_column(String(200))
    texture_sample_url: Mapped[str | None] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    # DEC P-27 (Sprint 6): embedding SigLIP de la textura (pgvector) y su parche guardado en nuestro almacenamiento.
    # texture_source_url = la texture_sample_url que se procesó: si cambia, el parche y el embedding ya no valen.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    texture_patch_url: Mapped[str | None] = mapped_column(Text)
    texture_source_url: Mapped[str | None] = mapped_column(Text)
    texture_color: Mapped[str | None] = mapped_column(String(7))  # color del material (#rrggbb): prompt y verificación del render
    # DEC P-8
    sku: Mapped[str] = mapped_column(String(50))
    charge_unit: Mapped[ChargeUnit] = mapped_column(Enum(ChargeUnit, name="charge_unit"))
    available_in_quoter: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # DEC: borrar = archivar

    @classmethod
    def offered(cls):
        """Los conceptos que trae una plantilla nacen en $0 y ocultos: hasta tener precio, la empresa no los ofrece (DEC 23/12/2026)."""
        return or_(cls.unit_price > 0, cls.available_in_quoter.is_(True))


class RenderLevel(str, enum.Enum):  # DEC P-25 / P-23: campo extra sobre el contrato del SRS §5
    PREVIEW = "PREVIEW"  # SDXL-Lightning (Sprint 6)
    HIGH = "HIGH"  # SDXL completo + upscaling (Sprint 7)


class AIRenderCache(Base):  # SRS §4 AI_RENDER_CACHE
    __tablename__ = "ai_render_cache"
    __table_args__ = (Index("ix_render_cache_tenant_key", "tenant_id", "cache_key"),)
    id: Mapped[uuid.UUID] = pk()
    quotation_id: Mapped[uuid.UUID | None] = fk("quotations.id", nullable=True)  # DEC P-26: opcional hasta adjuntarlo
    selected_items_json: Mapped[dict] = mapped_column(JSONB)  # foto, insumos, luz, nivel y llave de caché
    rendered_image_url: Mapped[str | None] = mapped_column(Text)
    generation_time_ms: Mapped[int | None] = mapped_column(Integer)
    # Sprint 6 (DEC 06/11/2026): aislamiento, estado del trabajo, proveedor que lo hizo y avisos
    tenant_id: Mapped[uuid.UUID] = fk("tenants.id")
    location_photo_id: Mapped[uuid.UUID | None] = fk("location_photos.id", nullable=True)
    cache_key: Mapped[str] = mapped_column(String(64))
    level: Mapped[RenderLevel] = mapped_column(Enum(RenderLevel, name="render_level"), default=RenderLevel.PREVIEW)
    lighting_preset: Mapped[LightingPreset] = mapped_column(Enum(LightingPreset, name="lighting_preset"))
    status: Mapped[AiJobStatus] = mapped_column(Enum(AiJobStatus, name="ai_job_status", create_type=False), default=AiJobStatus.QUEUED)
    provider: Mapped[AiProvider | None] = mapped_column(Enum(AiProvider, name="ai_provider", create_type=False))
    warnings: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
