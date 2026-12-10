from datetime import date

from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, TimestampMixin, utcnow


IMPORT_BATCH_STATUSES = {
    "uploaded",
    "validating",
    "ready_for_confirmation",
    "importing",
    "completed",
    "failed",
}

IMPORT_BATCH_TRANSITIONS = {
    "uploaded": {"validating", "failed"},
    "validating": {"ready_for_confirmation", "failed"},
    "ready_for_confirmation": {"validating", "importing", "failed"},
    "importing": {"completed", "failed"},
    "completed": set(),
    "failed": {"validating"},
}


class ImportBatch(IdMixin, TimestampMixin, db.Model):
    __tablename__ = "import_batches"
    __table_args__ = (
        db.UniqueConstraint(
            "source_id",
            "snapshot_key",
            name="uq_import_batches_source_snapshot",
        ),
        db.UniqueConstraint("storage_key", name="uq_import_batches_storage_key"),
        db.UniqueConstraint(
            "inspection_manifest_id",
            name="uq_import_batches_inspection_manifest",
        ),
        db.ForeignKeyConstraint(
            [
                "inspection_manifest_id",
                "source_id",
                "snapshot_key",
                "expected_record_count",
            ],
            [
                "source_inspection_manifests.id",
                "source_inspection_manifests.source_id",
                "source_inspection_manifests.snapshot_key",
                "source_inspection_manifests.total_source_records",
            ],
            name="fk_import_batches_inspection_binding",
            ondelete="RESTRICT",
        ),
        db.CheckConstraint(
            "status IN ('uploaded', 'validating', 'ready_for_confirmation', "
            "'importing', 'completed', 'failed')",
            name="ck_import_batches_status",
        ),
        db.CheckConstraint(
            "expected_record_count >= 0 AND validated_record_count >= 0 "
            "AND rejected_record_count >= 0 AND duplicate_count >= 0 "
            "AND imported_record_count >= 0",
            name="ck_import_batches_nonnegative_counts",
        ),
        db.CheckConstraint(
            "version_id > 0",
            name="ck_import_batches_version_positive",
        ),
        db.CheckConstraint(
            "validated_record_count <= expected_record_count",
            name="ck_import_batches_validated_not_over_expected",
        ),
        db.CheckConstraint(
            "imported_record_count + rejected_record_count <= "
            "validated_record_count",
            name="ck_import_batches_accounted_not_over_validated",
        ),
        db.CheckConstraint(
            "status != 'completed' OR "
            "(expected_record_count = validated_record_count AND "
            "validated_record_count = imported_record_count + "
            "rejected_record_count)",
            name="ck_import_batches_completed_accounting",
        ),
        db.CheckConstraint(
            "census_start_date IS NULL OR census_end_date IS NULL OR "
            "census_start_date <= census_end_date",
            name="ck_import_batches_census_date_order",
        ),
        db.CheckConstraint(
            "status NOT IN ('ready_for_confirmation', 'importing', 'completed') "
            "OR snapshot_key IS NOT NULL",
            name="ck_import_batches_confirmed_snapshot_key",
        ),
        db.CheckConstraint(
            "status != 'completed' OR completed_at IS NOT NULL",
            name="ck_import_batches_completed_timestamp",
        ),
        db.Index("ix_import_batches_source_status", "source_id", "status"),
    )

    source_id = db.Column(
        db.BigInteger().with_variant(
            mysql.BIGINT(unsigned=True), "mysql"
        ),
        db.ForeignKey(
            "data_sources.id",
            ondelete="RESTRICT",
            name="fk_import_batches_source_id_data_sources",
        ),
        nullable=False,
    )
    uploaded_by_id = db.Column(
        db.BigInteger().with_variant(
            mysql.BIGINT(unsigned=True), "mysql"
        ),
        db.ForeignKey(
            "admins.id",
            ondelete="RESTRICT",
            name="fk_import_batches_uploaded_by_id_admins",
        ),
        nullable=False,
    )
    inspection_manifest_id = db.Column(
        db.BigInteger().with_variant(
            mysql.BIGINT(unsigned=True), "mysql"
        ),
        db.ForeignKey(
            "source_inspection_manifests.id",
            ondelete="RESTRICT",
            name="fk_import_batches_inspection_manifest_id_source_inspection_manifests",
        ),
        nullable=False,
    )
    status = db.Column(
        db.String(32), nullable=False, default="uploaded", server_default="uploaded"
    )
    original_filename = db.Column(db.String(255))
    storage_key = db.Column(db.String(255))
    snapshot_key = db.Column(db.String(64), nullable=False)
    source_version = db.Column(db.String(160))
    source_published_on = db.Column(db.Date)
    census_start_date = db.Column(db.Date)
    census_end_date = db.Column(db.Date)
    source_metadata = db.Column(db.JSON)
    expected_record_count = db.Column(db.Integer, nullable=False, server_default="0")
    validated_record_count = db.Column(
        db.Integer, nullable=False, default=0, server_default="0"
    )
    rejected_record_count = db.Column(
        db.Integer, nullable=False, default=0, server_default="0"
    )
    duplicate_count = db.Column(
        db.Integer, nullable=False, default=0, server_default="0"
    )
    imported_record_count = db.Column(
        db.Integer, nullable=False, default=0, server_default="0"
    )
    started_at = db.Column(db.DateTime)
    confirmed_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    error_summary = db.Column(db.Text)
    version_id = db.Column(db.Integer, nullable=False, default=1, server_default="1")

    __mapper_args__ = {"version_id_col": version_id}

    source = db.relationship("DataSource", back_populates="batches")
    uploaded_by = db.relationship("Admin", back_populates="import_batches")
    inspection_manifest = db.relationship(
        "SourceInspectionManifest",
        back_populates="batch",
        foreign_keys=[inspection_manifest_id],
    )
    records = db.relationship(
        "ImportedTreeRecord",
        back_populates="batch",
        passive_deletes="all",
    )
    issues = db.relationship(
        "ImportValidationIssue",
        back_populates="batch",
        passive_deletes="all",
    )

    @validates("status")
    def validate_status(self, _key, value):
        if value not in IMPORT_BATCH_STATUSES:
            raise ValueError(
                f"Import status must be one of: {', '.join(sorted(IMPORT_BATCH_STATUSES))}."
            )
        return value

    @validates(
        "expected_record_count",
        "validated_record_count",
        "imported_record_count",
        "rejected_record_count",
        "duplicate_count",
    )
    def validate_record_counts(self, key, value):
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
            or value > 2_147_483_647
        ):
            raise ValueError(f"{key} must be a non-negative 32-bit integer.")
        return value

    def transition_to(self, status, *, at=None, _confirmation_verified=False):
        if status not in IMPORT_BATCH_STATUSES:
            raise ValueError(
                f"Import status must be one of: {', '.join(sorted(IMPORT_BATCH_STATUSES))}."
            )
        if status == self.status:
            return
        if status not in IMPORT_BATCH_TRANSITIONS[self.status]:
            raise ValueError(
                f"Import batch cannot transition from {self.status} to {status}."
            )
        if status == "importing" and not _confirmation_verified:
            raise ValueError(
                "Use confirm_import_batch() to verify the inspected file before importing."
            )

        transition_time = at or utcnow()
        if status in {"ready_for_confirmation", "importing", "completed"}:
            if not self.snapshot_key:
                raise ValueError(
                    "A snapshot key is required before confirmation or import."
                )
        if status == "importing":
            self.confirmed_at = transition_time
            if self.started_at is None:
                self.started_at = transition_time
        elif status == "completed":
            from app.services.importing.integrity import assert_batch_complete

            assert_batch_complete(self)
            self.completed_at = transition_time
        trail = getattr(self, "_status_transition_trail", None)
        if trail is None:
            trail = []
            self._status_transition_trail = trail
        trail.append((self.status, status))
        self.status = status

    @validates("snapshot_key")
    def validate_snapshot_key(self, _key, value):
        if value is None:
            return value
        if (
            len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise ValueError("Snapshot key must be a lowercase SHA-256 hex digest.")
        return value

    @validates("source_published_on", "census_start_date", "census_end_date")
    def validate_source_dates(self, _key, value):
        if value is not None and not isinstance(value, date):
            raise ValueError("Source dates must be date values or None.")
        return value
