"""Table definitions.

Columns marked EXTRAS come from migration 0002 (not in the 2 Dec team schema).
"""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

ASSET_TYPES = ("data_center", "gpu_cluster", "cloud_region")
ROLES = ("owner", "user", "provider")
CONFIDENCE_LEVELS = ("confident", "likely", "speculative")
PRECISIONS = ("exact", "address", "city", "area", "country")

data_centers = Table(
    "data_centers",
    metadata,
    Column("data_center_id", BigInteger, Identity(), primary_key=True),
    Column("name", String(255), nullable=False),
    Column("country", String(64)),
    Column("city", String(255)),
    Column("latitude", Numeric(9, 6)),
    Column("longitude", Numeric(9, 6)),
    Column("status", String(32)),
    # EXTRAS
    Column("asset_type", String(20), nullable=False, server_default="data_center"),
    Column("address", Text),
    Column("coordinate_precision", String(10)),
    Column("h100_equivalents", Numeric),
    Column("power_mw", Numeric),
    Column("chip_types", Text),
    Column("chip_count", BigInteger),
    Column("capital_cost_usd_bn", Numeric),
    Column("first_operational_date", Date),
    CheckConstraint(
        "asset_type IN ('data_center', 'gpu_cluster', 'cloud_region')",
        name="ck_data_centers_asset_type",
    ),
    Index("ix_data_centers_lat_lon", "latitude", "longitude"),
    Index("ix_data_centers_country", "country"),
    Index("ix_data_centers_asset_type", "asset_type"),
)

organizations = Table(
    "organizations",
    metadata,
    Column("organization_id", BigInteger, Identity(), primary_key=True),
    Column("name", String(255), nullable=False),
    Column("website", Text),
    Column("country", String(64)),
    Column(
        "parent_organization_id",
        BigInteger,
        ForeignKey("organizations.organization_id", ondelete="SET NULL"),
    ),
    # EXTRAS
    UniqueConstraint("name", name="uq_organizations_name"),
)

entity_organizations = Table(
    "entity_organizations",
    metadata,
    Column("entity_organization_id", BigInteger, Identity(), primary_key=True),
    Column(
        "data_center_id",
        BigInteger,
        ForeignKey("data_centers.data_center_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "organization_id",
        BigInteger,
        ForeignKey("organizations.organization_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("role", String(50), nullable=False),
    # EXTRAS
    Column("confidence", String(16)),
    UniqueConstraint(
        "data_center_id", "organization_id", "role", name="uq_entity_organizations_link"
    ),
    Index("ix_entity_organizations_organization", "organization_id"),
)

sources = Table(
    "sources",
    metadata,
    Column("source_id", BigInteger, Identity(), primary_key=True),
    Column("name", String(255), nullable=False),
    Column("source_url", Text),
    Column("license", String(100)),
    Column("source_type", String(50)),
    Column("last_updated", Date),
    # EXTRAS
    Column("citation", Text),
    UniqueConstraint("name", name="uq_sources_name"),
)

source_records = Table(
    "source_records",
    metadata,
    Column("source_record_id", BigInteger, Identity(), primary_key=True),
    Column(
        "source_id",
        BigInteger,
        ForeignKey("sources.source_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("external_id", String(255)),
    Column(
        "data_center_id",
        BigInteger,
        ForeignKey("data_centers.data_center_id", ondelete="SET NULL"),
    ),
    Column(
        "organization_id",
        BigInteger,
        ForeignKey("organizations.organization_id", ondelete="SET NULL"),
    ),
    Column("source_record_url", Text),
    Column("raw_record", JSONB),
    Column("retrieved_at", DateTime(timezone=True)),
    # EXTRAS
    Column("last_seen_at", DateTime(timezone=True)),
    Index("ix_source_records_lookup", "source_id", "external_id", "retrieved_at"),
    Index("ix_source_records_data_center", "data_center_id"),
    Index("ix_source_records_organization", "organization_id"),
)
