"""add import domain tables

Revision ID: 4f7c2d8a1b60
Revises: 96534a9d93b8
Create Date: 2026-12-10 23:32:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision = "4f7c2d8a1b60"
down_revision = "96534a9d93b8"
branch_labels = None
depends_on = None


def _id_type():
    return sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


NONBLANK_EVIDENCE_SQL = (
    "length(replace(replace(replace(replace(replace(replace("
    "reuse_evidence_reference, char(9), ''), char(10), ''), "
    "char(11), ''), char(12), ''), char(13), ''), char(32), '')) > 0"
)

NONBLANK_ISSUE_ROW_KEY_SQL = (
    "length(replace(replace(replace(replace(replace(replace("
    "source_record_key, char(9), ''), char(10), ''), char(11), ''), "
    "char(12), ''), char(13), ''), char(32), '')) > 0"
)


def upgrade():
    op.create_table(
        "data_sources",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("publisher", sa.String(length=200), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("license_name", sa.String(length=200), nullable=True),
        sa.Column("license_url", sa.Text(), nullable=True),
        sa.Column("reuse_evidence_reference", sa.String(length=512), nullable=True),
        sa.Column(
            "reuse_status",
            sa.String(length=16),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("reuse_verified_at", sa.DateTime(), nullable=True),
        sa.Column("reuse_verified_by_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("reuse_notes", sa.Text(), nullable=True),
        sa.Column(
            "ingestion_enabled",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "public_display_enabled",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("id", _id_type(), autoincrement=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('file', 'rest')",
            name="ck_data_sources_source_type",
        ),
        sa.CheckConstraint(
            "reuse_status IN ('pending', 'approved', 'denied')",
            name="ck_data_sources_reuse_status",
        ),
        sa.CheckConstraint(
            "(ingestion_enabled = 0 AND public_display_enabled = 0) OR "
            "(reuse_status = 'approved' AND reuse_verified_at IS NOT NULL "
            "AND reuse_verified_by_id IS NOT NULL "
            f"AND {NONBLANK_EVIDENCE_SQL})",
            name="ck_data_sources_permission_gate",
        ),
        sa.CheckConstraint(
            "reuse_status != 'approved' OR "
            "(reuse_verified_at IS NOT NULL AND reuse_verified_by_id IS NOT NULL "
            f"AND {NONBLANK_EVIDENCE_SQL})",
            name="ck_data_sources_approved_permission_evidence",
        ),
        sa.ForeignKeyConstraint(
            ["reuse_verified_by_id"],
            ["admins.id"],
            name="fk_data_sources_reuse_verified_by_id_admins",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_data_sources_code"),
    )

    op.create_table(
        "import_batches",
        sa.Column("source_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("uploaded_by_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="uploaded",
            nullable=False,
        ),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("storage_key", sa.String(length=255), nullable=True),
        sa.Column("snapshot_key", sa.String(length=64), nullable=True),
        sa.Column("source_version", sa.String(length=160), nullable=True),
        sa.Column("source_published_on", sa.Date(), nullable=True),
        sa.Column("census_start_date", sa.Date(), nullable=True),
        sa.Column("census_end_date", sa.Date(), nullable=True),
        sa.Column("source_metadata", sa.JSON(), nullable=True),
        sa.Column(
            "expected_record_count", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column(
            "validated_record_count", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column(
            "rejected_record_count", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column(
            "duplicate_count", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column(
            "imported_record_count", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("id", _id_type(), autoincrement=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('uploaded', 'validating', 'ready_for_confirmation', "
            "'importing', 'completed', 'failed')",
            name="ck_import_batches_status",
        ),
        sa.CheckConstraint(
            "expected_record_count >= 0 AND validated_record_count >= 0 "
            "AND rejected_record_count >= 0 AND duplicate_count >= 0 "
            "AND imported_record_count >= 0",
            name="ck_import_batches_nonnegative_counts",
        ),
        sa.CheckConstraint(
            "validated_record_count <= expected_record_count",
            name="ck_import_batches_validated_not_over_expected",
        ),
        sa.CheckConstraint(
            "imported_record_count + rejected_record_count <= "
            "validated_record_count",
            name="ck_import_batches_accounted_not_over_validated",
        ),
        sa.CheckConstraint(
            "duplicate_count <= rejected_record_count",
            name="ck_import_batches_duplicates_not_over_rejected",
        ),
        sa.CheckConstraint(
            "status != 'completed' OR "
            "(expected_record_count = validated_record_count AND "
            "validated_record_count = imported_record_count + "
            "rejected_record_count)",
            name="ck_import_batches_completed_accounting",
        ),
        sa.CheckConstraint(
            "census_start_date IS NULL OR census_end_date IS NULL OR "
            "census_start_date <= census_end_date",
            name="ck_import_batches_census_date_order",
        ),
        sa.CheckConstraint(
            "status NOT IN ('ready_for_confirmation', 'importing', 'completed') "
            "OR snapshot_key IS NOT NULL",
            name="ck_import_batches_confirmed_snapshot_key",
        ),
        sa.CheckConstraint(
            "status != 'completed' OR completed_at IS NOT NULL",
            name="ck_import_batches_completed_timestamp",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name="fk_import_batches_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_id"],
            ["admins.id"],
            name="fk_import_batches_uploaded_by_id_admins",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "storage_key",
            name="uq_import_batches_storage_key",
        ),
        sa.UniqueConstraint(
            "source_id",
            "snapshot_key",
            name="uq_import_batches_source_snapshot",
        ),
    )
    op.create_index(
        "ix_import_batches_source_status",
        "import_batches",
        ["source_id", "status"],
        unique=False,
    )

    op.create_table(
        "imported_tree_records",
        sa.Column("import_batch_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("species_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("area_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "source_record_key",
            mysql.VARCHAR(length=512, collation="utf8mb4_bin"),
            nullable=False,
        ),
        sa.Column("identity_key", sa.String(length=64), nullable=False),
        sa.Column("record_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("source_tree_id", sa.String(length=512), nullable=True),
        sa.Column("original_species_name", sa.String(length=500), nullable=True),
        sa.Column("normalized_species_name", sa.String(length=500), nullable=True),
        sa.Column("source_area_code", sa.String(length=255), nullable=True),
        sa.Column("source_area_name", sa.String(length=255), nullable=True),
        sa.Column("source_area_or_zone", sa.String(length=255), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=12, scale=9), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=12, scale=9), nullable=True),
        sa.Column("source_crs", sa.String(length=80), nullable=True),
        sa.Column("source_geometry", sa.JSON(), nullable=True),
        sa.Column("census_date", sa.Date(), nullable=True),
        sa.Column("source_status", sa.String(length=128), nullable=True),
        sa.Column("source_health_status", sa.String(length=128), nullable=True),
        sa.Column("normalized_health_status", sa.String(length=128), nullable=True),
        sa.Column("height_m", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("trunk_girth_cm", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("canopy_type", sa.String(length=128), nullable=True),
        sa.Column("source_attributes", sa.JSON(), nullable=True),
        sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.Column("id", _id_type(), autoincrement=True, nullable=False),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_imported_tree_records_coordinate_pair",
        ),
        sa.CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_imported_tree_records_latitude_range",
        ),
        sa.CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_imported_tree_records_longitude_range",
        ),
        sa.CheckConstraint(
            "(height_m IS NULL OR height_m >= 0) AND "
            "(trunk_girth_cm IS NULL OR trunk_girth_cm >= 0)",
            name="ck_imported_tree_records_nonnegative_measurements",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["import_batches.id"],
            name="fk_imported_tree_records_import_batch_id_import_batches",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["species_id"],
            ["species.id"],
            name="fk_imported_tree_records_species_id_species",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["area_id"],
            ["areas.id"],
            name="fk_imported_tree_records_area_id_areas",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "import_batch_id",
            "source_record_key",
            name="uq_imported_tree_records_batch_source_key",
        ),
        sa.UniqueConstraint(
            "identity_key",
            name="uq_imported_tree_records_identity_key",
        ),
    )
    op.create_index(
        "ix_imported_tree_records_batch",
        "imported_tree_records",
        ["import_batch_id"],
        unique=False,
    )
    op.create_index(
        "ix_imported_tree_records_source_tree_id",
        "imported_tree_records",
        ["source_tree_id"],
        unique=False,
    )
    op.create_index(
        "ix_imported_tree_records_fingerprint",
        "imported_tree_records",
        ["record_fingerprint"],
        unique=False,
    )
    op.create_index(
        "ix_imported_tree_records_species_name",
        "imported_tree_records",
        ["normalized_species_name"],
        unique=False,
    )
    op.create_index(
        "ix_imported_tree_records_area_zone",
        "imported_tree_records",
        ["source_area_or_zone"],
        unique=False,
    )
    op.create_index(
        "ix_imported_tree_records_status",
        "imported_tree_records",
        ["source_status"],
        unique=False,
    )
    op.create_index(
        "ix_imported_tree_records_health",
        "imported_tree_records",
        ["normalized_health_status"],
        unique=False,
    )
    op.create_index(
        "ix_imported_tree_records_coordinates",
        "imported_tree_records",
        ["latitude", "longitude"],
        unique=False,
    )

    op.create_table(
        "import_validation_issues",
        sa.Column("import_batch_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=True),
        sa.Column(
            "source_record_key",
            mysql.VARCHAR(length=512, collation="utf8mb4_bin"),
            nullable=True,
        ),
        sa.Column(
            "duplicate_of_record_key",
            mysql.VARCHAR(length=512, collation="utf8mb4_bin"),
            nullable=True,
        ),
        sa.Column("issue_key", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("field_name", sa.String(length=128), nullable=True),
        sa.Column("message", sa.String(length=1000), nullable=False),
        sa.Column("value_excerpt", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("id", _id_type(), autoincrement=True, nullable=False),
        sa.CheckConstraint(
            "severity IN ('error', 'warning')",
            name="ck_import_validation_issues_severity",
        ),
        sa.CheckConstraint(
            "`row_number` IS NULL OR `row_number` > 0",
            name="ck_import_validation_issues_positive_row_number",
        ),
        sa.CheckConstraint(
            "severity != 'error' OR "
            f"(source_record_key IS NOT NULL AND {NONBLANK_ISSUE_ROW_KEY_SQL})",
            name="ck_import_validation_issues_error_row_key",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["import_batches.id"],
            name="fk_import_validation_issues_import_batch_id_import_batches",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "import_batch_id",
            "issue_key",
            name="uq_import_validation_issues_batch_issue_key",
        ),
    )
    op.create_index(
        "ix_import_validation_issues_batch_severity",
        "import_validation_issues",
        ["import_batch_id", "severity"],
        unique=False,
    )
    op.create_index(
        "ix_import_validation_issues_batch_row",
        "import_validation_issues",
        ["import_batch_id", "row_number"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_import_validation_issues_batch_row",
        table_name="import_validation_issues",
    )
    op.drop_index(
        "ix_import_validation_issues_batch_severity",
        table_name="import_validation_issues",
    )
    op.drop_table("import_validation_issues")

    op.drop_index(
        "ix_imported_tree_records_coordinates",
        table_name="imported_tree_records",
    )
    op.drop_index(
        "ix_imported_tree_records_health",
        table_name="imported_tree_records",
    )
    op.drop_index(
        "ix_imported_tree_records_status",
        table_name="imported_tree_records",
    )
    op.drop_index(
        "ix_imported_tree_records_area_zone",
        table_name="imported_tree_records",
    )
    op.drop_index(
        "ix_imported_tree_records_species_name",
        table_name="imported_tree_records",
    )
    op.drop_index(
        "ix_imported_tree_records_source_tree_id",
        table_name="imported_tree_records",
    )
    op.drop_index(
        "ix_imported_tree_records_fingerprint",
        table_name="imported_tree_records",
    )
    op.drop_index(
        "ix_imported_tree_records_batch",
        table_name="imported_tree_records",
    )
    op.drop_table("imported_tree_records")

    op.drop_index("ix_import_batches_source_status", table_name="import_batches")
    op.drop_table("import_batches")
    op.drop_table("data_sources")
