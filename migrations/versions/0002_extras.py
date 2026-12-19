"""Extras on top of the 2 Dec schema, proposed for team review.

- data_centers: asset type, address, coordinate precision, compute/power/chips/cost,
  first operational date
- entity_organizations: confidence of each link, one link per (asset, org, role)
- organizations / sources: unique names so repeated ETL runs reuse rows
- sources: citation text for attribution
- source_records: last_seen_at, so unchanged records are not duplicated on every run
- indexes for map (bounding box), country and lookup queries

Revision ID: 0002_extras
Revises: 0001_core_schema
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_extras"
down_revision: str | None = "0001_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_centers",
        sa.Column("asset_type", sa.String(20), nullable=False, server_default="data_center"),
    )
    op.add_column("data_centers", sa.Column("address", sa.Text))
    op.add_column("data_centers", sa.Column("coordinate_precision", sa.String(10)))
    op.add_column("data_centers", sa.Column("h100_equivalents", sa.Numeric))
    op.add_column("data_centers", sa.Column("power_mw", sa.Numeric))
    op.add_column("data_centers", sa.Column("chip_types", sa.Text))
    op.add_column("data_centers", sa.Column("chip_count", sa.BigInteger))
    op.add_column("data_centers", sa.Column("capital_cost_usd_bn", sa.Numeric))
    op.add_column("data_centers", sa.Column("first_operational_date", sa.Date))
    op.create_check_constraint(
        "ck_data_centers_asset_type",
        "data_centers",
        "asset_type IN ('data_center', 'gpu_cluster', 'cloud_region')",
    )
    op.create_index("ix_data_centers_lat_lon", "data_centers", ["latitude", "longitude"])
    op.create_index("ix_data_centers_country", "data_centers", ["country"])
    op.create_index("ix_data_centers_asset_type", "data_centers", ["asset_type"])

    op.add_column("entity_organizations", sa.Column("confidence", sa.String(16)))
    op.create_unique_constraint(
        "uq_entity_organizations_link",
        "entity_organizations",
        ["data_center_id", "organization_id", "role"],
    )
    op.create_index(
        "ix_entity_organizations_organization", "entity_organizations", ["organization_id"]
    )

    op.create_unique_constraint("uq_organizations_name", "organizations", ["name"])

    op.add_column("sources", sa.Column("citation", sa.Text))
    op.create_unique_constraint("uq_sources_name", "sources", ["name"])

    op.add_column("source_records", sa.Column("last_seen_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_source_records_lookup",
        "source_records",
        ["source_id", "external_id", "retrieved_at"],
    )
    op.create_index("ix_source_records_data_center", "source_records", ["data_center_id"])
    op.create_index("ix_source_records_organization", "source_records", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_source_records_organization", "source_records")
    op.drop_index("ix_source_records_data_center", "source_records")
    op.drop_index("ix_source_records_lookup", "source_records")
    op.drop_column("source_records", "last_seen_at")

    op.drop_constraint("uq_sources_name", "sources")
    op.drop_column("sources", "citation")

    op.drop_constraint("uq_organizations_name", "organizations")

    op.drop_index("ix_entity_organizations_organization", "entity_organizations")
    op.drop_constraint("uq_entity_organizations_link", "entity_organizations")
    op.drop_column("entity_organizations", "confidence")

    op.drop_index("ix_data_centers_asset_type", "data_centers")
    op.drop_index("ix_data_centers_country", "data_centers")
    op.drop_index("ix_data_centers_lat_lon", "data_centers")
    op.drop_constraint("ck_data_centers_asset_type", "data_centers")
    for column in (
        "first_operational_date",
        "capital_cost_usd_bn",
        "chip_count",
        "chip_types",
        "power_mw",
        "h100_equivalents",
        "coordinate_precision",
        "address",
        "asset_type",
    ):
        op.drop_column("data_centers", column)
