"""Core schema as agreed on 2 Dec 2026.

Revision ID: 0001_core_schema
Revises:
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0001_core_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_centers",
        sa.Column("data_center_id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("country", sa.String(64)),
        sa.Column("city", sa.String(255)),
        sa.Column("latitude", sa.Numeric(9, 6)),
        sa.Column("longitude", sa.Numeric(9, 6)),
        sa.Column("status", sa.String(32)),
    )
    op.create_table(
        "organizations",
        sa.Column("organization_id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("website", sa.Text),
        sa.Column("country", sa.String(64)),
        sa.Column(
            "parent_organization_id",
            sa.BigInteger,
            sa.ForeignKey("organizations.organization_id", ondelete="SET NULL"),
        ),
    )
    op.create_table(
        "sources",
        sa.Column("source_id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("source_url", sa.Text),
        sa.Column("license", sa.String(100)),
        sa.Column("source_type", sa.String(50)),
        sa.Column("last_updated", sa.Date),
    )
    op.create_table(
        "entity_organizations",
        sa.Column("entity_organization_id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column(
            "data_center_id",
            sa.BigInteger,
            sa.ForeignKey("data_centers.data_center_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.BigInteger,
            sa.ForeignKey("organizations.organization_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(50), nullable=False),
    )
    op.create_table(
        "source_records",
        sa.Column("source_record_id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column(
            "source_id",
            sa.BigInteger,
            sa.ForeignKey("sources.source_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(255)),
        sa.Column(
            "data_center_id",
            sa.BigInteger,
            sa.ForeignKey("data_centers.data_center_id", ondelete="SET NULL"),
        ),
        sa.Column(
            "organization_id",
            sa.BigInteger,
            sa.ForeignKey("organizations.organization_id", ondelete="SET NULL"),
        ),
        sa.Column("source_record_url", sa.Text),
        sa.Column("raw_record", JSONB),
        sa.Column("retrieved_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("source_records")
    op.drop_table("entity_organizations")
    op.drop_table("sources")
    op.drop_table("organizations")
    op.drop_table("data_centers")
