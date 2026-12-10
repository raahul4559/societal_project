"""add immutable source inspection manifests

Revision ID: c0d8c3a9f521
Revises: 4f7c2d8a1b60
Create Date: 2026-12-11 00:04:24.638000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


revision = "c0d8c3a9f521"
down_revision = "4f7c2d8a1b60"
branch_labels = None
depends_on = None


def _id_type():
    return (
        sa.BigInteger()
        .with_variant(mysql.BIGINT(unsigned=True), "mysql")
        .with_variant(sa.Integer(), "sqlite")
    )


def _foreign_id_type():
    return sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


def _size_type():
    return sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")


def _trigger_sql(dialect_name):
    if dialect_name == "sqlite":
        return (
            "CREATE TRIGGER trg_source_inspection_manifests_immutable_update "
            "BEFORE UPDATE ON source_inspection_manifests "
            "WHEN OLD.status = 'finalized' BEGIN "
            "SELECT RAISE(ABORT, 'finalized inspection manifests are immutable'); END",
            "CREATE TRIGGER trg_source_inspection_manifests_immutable_delete "
            "BEFORE DELETE ON source_inspection_manifests "
            "WHEN OLD.status = 'finalized' BEGIN "
            "SELECT RAISE(ABORT, 'finalized inspection manifests cannot be deleted'); END",
        )
    if dialect_name == "mysql":
        return (
            "CREATE TRIGGER trg_source_inspection_manifests_immutable_update "
            "BEFORE UPDATE ON source_inspection_manifests FOR EACH ROW "
            "BEGIN IF OLD.status = 'finalized' THEN "
            "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = "
            "'finalized inspection manifests are immutable'; END IF; END",
            "CREATE TRIGGER trg_source_inspection_manifests_immutable_delete "
            "BEFORE DELETE ON source_inspection_manifests FOR EACH ROW "
            "BEGIN IF OLD.status = 'finalized' THEN "
            "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = "
            "'finalized inspection manifests cannot be deleted'; END IF; END",
        )
    return ()


def upgrade():
    bind = op.get_bind()
    existing_batches = bind.execute(
        sa.text("SELECT COUNT(*) FROM import_batches")
    ).scalar_one()
    if existing_batches:
        raise RuntimeError(
            "Cannot add required inspection bindings while import batches exist. "
            "Create and verify manifests for existing batches before retrying."
        )

    op.create_table(
        "source_inspection_manifests",
        sa.Column("source_id", _foreign_id_type(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", _size_type(), nullable=False),
        sa.Column("snapshot_key", sa.String(length=64), nullable=False),
        sa.Column("total_source_records", sa.Integer(), nullable=False),
        sa.Column("accepted_candidate_count", sa.Integer(), nullable=False),
        sa.Column("rejected_candidate_count", sa.Integer(), nullable=False),
        sa.Column("parser_version", sa.String(length=128), nullable=False),
        sa.Column("adapter_version", sa.String(length=128), nullable=False),
        sa.Column("inspected_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="processing",
                  nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("id", _id_type(), autoincrement=True, nullable=False),
        sa.CheckConstraint(
            "status IN ('processing', 'finalized', 'failed')",
            name="ck_source_inspection_manifests_status",
        ),
        sa.CheckConstraint(
            "file_size_bytes >= 0 AND total_source_records >= 0 "
            "AND accepted_candidate_count >= 0 AND rejected_candidate_count >= 0",
            name="ck_source_inspection_manifests_nonnegative_counts",
        ),
        sa.CheckConstraint(
            "total_source_records = accepted_candidate_count "
            "+ rejected_candidate_count",
            name="ck_source_inspection_manifests_record_accounting",
        ),
        sa.CheckConstraint(
            "length(file_sha256) = 64 AND file_sha256 = snapshot_key "
            "AND length(snapshot_key) = 64",
            name="ck_source_inspection_manifests_fingerprint",
        ),
        sa.CheckConstraint(
            "status != 'finalized' OR inspected_at IS NOT NULL",
            name="ck_source_inspection_manifests_finalized_timestamp",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name="fk_source_inspection_manifests_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_id",
            "snapshot_key",
            name="uq_source_inspection_manifests_source_snapshot",
        ),
        sa.UniqueConstraint(
            "id",
            "source_id",
            "snapshot_key",
            "total_source_records",
            name="uq_source_inspection_manifests_batch_binding",
        ),
    )
    op.create_index(
        "ix_source_inspection_manifests_source_status",
        "source_inspection_manifests",
        ["source_id", "status"],
        unique=False,
    )

    with op.batch_alter_table("import_batches") as batch:
        batch.drop_constraint(
            "ck_import_batches_duplicates_not_over_rejected",
            type_="check",
        )
        batch.add_column(
            sa.Column("inspection_manifest_id", _foreign_id_type(), nullable=False)
        )
        batch.alter_column(
            "snapshot_key",
            existing_type=sa.String(length=64),
            nullable=False,
        )
        batch.add_column(
            sa.Column(
                "version_id",
                sa.Integer(),
                server_default="1",
                nullable=False,
            )
        )
        batch.create_check_constraint(
            "ck_import_batches_version_positive",
            "version_id > 0",
        )
        batch.create_unique_constraint(
            "uq_import_batches_inspection_manifest",
            ["inspection_manifest_id"],
        )
        batch.create_foreign_key(
            "fk_import_batches_inspection_manifest_id_source_inspection_manifests",
            "source_inspection_manifests",
            ["inspection_manifest_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_import_batches_inspection_binding",
            "source_inspection_manifests",
            [
                "inspection_manifest_id",
                "source_id",
                "snapshot_key",
                "expected_record_count",
            ],
            ["id", "source_id", "snapshot_key", "total_source_records"],
            ondelete="RESTRICT",
        )

    with op.batch_alter_table("import_validation_issues") as issues:
        issues.create_check_constraint(
            "ck_import_validation_issues_duplicate_keys",
            "code != 'duplicate_source_record' OR "
            "(source_record_key IS NOT NULL AND duplicate_of_record_key IS NOT NULL "
            "AND source_record_key != duplicate_of_record_key)",
        )
    op.create_index(
        "ix_import_validation_issues_batch_code_key",
        "import_validation_issues",
        ["import_batch_id", "code", "issue_key"],
        unique=False,
    )

    for statement in _trigger_sql(bind.dialect.name):
        op.execute(statement)


def downgrade():
    bind = op.get_bind()
    manifest_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM source_inspection_manifests")
    ).scalar_one()
    if manifest_count:
        raise RuntimeError(
            "Cannot downgrade while source inspection manifests exist; "
            "preserve the immutable source provenance."
        )
    duplicate_mismatches = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM import_batches "
            "WHERE duplicate_count > rejected_record_count"
        )
    ).scalar_one()
    if duplicate_mismatches:
        raise RuntimeError(
            "Cannot downgrade while duplicate_count exceeds rejected_record_count."
        )

    if bind.dialect.name == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_source_inspection_manifests_immutable_delete")
        op.execute("DROP TRIGGER IF EXISTS trg_source_inspection_manifests_immutable_update")
    elif bind.dialect.name == "mysql":
        op.execute("DROP TRIGGER IF EXISTS trg_source_inspection_manifests_immutable_delete")
        op.execute("DROP TRIGGER IF EXISTS trg_source_inspection_manifests_immutable_update")

    op.drop_index(
        "ix_import_validation_issues_batch_code_key",
        table_name="import_validation_issues",
    )
    with op.batch_alter_table("import_validation_issues") as issues:
        issues.drop_constraint(
            "ck_import_validation_issues_duplicate_keys",
            type_="check",
        )

    with op.batch_alter_table("import_batches") as batch:
        batch.drop_constraint(
            "fk_import_batches_inspection_binding",
            type_="foreignkey",
        )
        batch.drop_constraint(
            "fk_import_batches_inspection_manifest_id_source_inspection_manifests",
            type_="foreignkey",
        )
        batch.drop_constraint(
            "uq_import_batches_inspection_manifest",
            type_="unique",
        )
        batch.drop_constraint("ck_import_batches_version_positive", type_="check")
        batch.drop_column("version_id")
        batch.drop_column("inspection_manifest_id")
        batch.alter_column(
            "snapshot_key",
            existing_type=sa.String(length=64),
            nullable=True,
        )
        batch.create_check_constraint(
            "ck_import_batches_duplicates_not_over_rejected",
            "duplicate_count <= rejected_record_count",
        )

    op.drop_index(
        "ix_source_inspection_manifests_source_status",
        table_name="source_inspection_manifests",
    )
    op.drop_table("source_inspection_manifests")
