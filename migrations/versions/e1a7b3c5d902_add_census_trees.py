"""add census trees

Revision ID: e1a7b3c5d902
Revises: c0d8c3a9f521
Create Date: 2026-12-17 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "e1a7b3c5d902"
down_revision = "c0d8c3a9f521"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "census_trees",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("source_tree_id", sa.String(length=64), nullable=False),
        sa.Column("species_name", sa.String(length=160), nullable=False),
        sa.Column("ward", sa.String(length=30), nullable=False),
        sa.Column("status", sa.SmallInteger(), nullable=True),
        sa.Column("latitude", sa.Double(), nullable=False),
        sa.Column("longitude", sa.Double(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_census_trees_coordinates", "census_trees", ["latitude", "longitude"]
    )
    op.create_index("ix_census_trees_species_name", "census_trees", ["species_name"])
    op.create_index("ix_census_trees_ward", "census_trees", ["ward"])


def downgrade():
    op.drop_table("census_trees")
