import re

from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, utcnow


MANIFEST_STATUSES = {"processing", "finalized", "failed"}
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class SourceInspectionManifest(IdMixin, db.Model):
    __tablename__ = "source_inspection_manifests"
    __table_args__ = (
        db.UniqueConstraint(
            "source_id",
            "snapshot_key",
            name="uq_source_inspection_manifests_source_snapshot",
        ),
        db.UniqueConstraint(
            "id",
            "source_id",
            "snapshot_key",
            "total_source_records",
            name="uq_source_inspection_manifests_batch_binding",
        ),
        db.CheckConstraint(
            "status IN ('processing', 'finalized', 'failed')",
            name="ck_source_inspection_manifests_status",
        ),
        db.CheckConstraint(
            "file_size_bytes >= 0 AND total_source_records >= 0 "
            "AND accepted_candidate_count >= 0 AND rejected_candidate_count >= 0",
            name="ck_source_inspection_manifests_nonnegative_counts",
        ),
        db.CheckConstraint(
            "total_source_records = accepted_candidate_count "
            "+ rejected_candidate_count",
            name="ck_source_inspection_manifests_record_accounting",
        ),
        db.CheckConstraint(
            "length(file_sha256) = 64 AND file_sha256 = snapshot_key "
            "AND length(snapshot_key) = 64",
            name="ck_source_inspection_manifests_fingerprint",
        ),
        db.CheckConstraint(
            "status != 'finalized' OR inspected_at IS NOT NULL",
            name="ck_source_inspection_manifests_finalized_timestamp",
        ),
        db.Index(
            "ix_source_inspection_manifests_source_status",
            "source_id",
            "status",
        ),
    )

    source_id = db.Column(
        db.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql"),
        db.ForeignKey(
            "data_sources.id",
            ondelete="RESTRICT",
            name="fk_source_inspection_manifests_source_id_data_sources",
        ),
        nullable=False,
    )
    original_filename = db.Column(db.String(255), nullable=False)
    file_sha256 = db.Column(db.String(64), nullable=False)
    file_size_bytes = db.Column(
        db.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql"),
        nullable=False,
    )
    snapshot_key = db.Column(db.String(64), nullable=False)
    total_source_records = db.Column(db.Integer, nullable=False)
    accepted_candidate_count = db.Column(db.Integer, nullable=False)
    rejected_candidate_count = db.Column(db.Integer, nullable=False)
    parser_version = db.Column(db.String(128), nullable=False)
    adapter_version = db.Column(db.String(128), nullable=False)
    inspected_at = db.Column(db.DateTime)
    status = db.Column(
        db.String(16),
        nullable=False,
        default="processing",
        server_default="processing",
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    source = db.relationship("DataSource", back_populates="inspection_manifests")
    batch = db.relationship(
        "ImportBatch",
        back_populates="inspection_manifest",
        uselist=False,
        foreign_keys="ImportBatch.inspection_manifest_id",
    )

    @validates("original_filename", "parser_version", "adapter_version")
    def validate_required_text(self, key, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be non-empty text.")
        value = value.strip()
        max_length = {
            "original_filename": 255,
            "parser_version": 128,
            "adapter_version": 128,
        }[key]
        if len(value) > max_length:
            raise ValueError(f"{key} cannot exceed {max_length} characters.")
        return value

    @validates("file_sha256", "snapshot_key")
    def validate_fingerprints(self, key, value):
        if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
            raise ValueError(f"{key} must be a lowercase SHA-256 hex digest.")
        return value

    @validates("file_size_bytes", "total_source_records",
               "accepted_candidate_count", "rejected_candidate_count")
    def validate_nonnegative_integer(self, key, value):
        maximum = (
            9_223_372_036_854_775_807
            if key == "file_size_bytes"
            else 2_147_483_647
        )
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
            or value > maximum
        ):
            raise ValueError(f"{key} must be a non-negative integer.")
        return value

    @validates("status")
    def validate_status(self, _key, value):
        if value not in MANIFEST_STATUSES:
            raise ValueError(
                f"Inspection status must be one of: {', '.join(sorted(MANIFEST_STATUSES))}."
            )
        return value
