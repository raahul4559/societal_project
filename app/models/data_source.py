import re

from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, TimestampMixin


SOURCE_TYPES = {"file", "rest"}
REUSE_STATUSES = {"pending", "approved", "denied"}

_NONBLANK_EVIDENCE_SQL = (
    "length(replace(replace(replace(replace(replace(replace("
    "reuse_evidence_reference, char(9), ''), char(10), ''), "
    "char(11), ''), char(12), ''), char(13), ''), char(32), '')) > 0"
)


class DataSource(IdMixin, TimestampMixin, db.Model):
    __tablename__ = "data_sources"
    __table_args__ = (
        db.UniqueConstraint("code", name="uq_data_sources_code"),
        db.CheckConstraint(
            "source_type IN ('file', 'rest')",
            name="ck_data_sources_source_type",
        ),
        db.CheckConstraint(
            "reuse_status IN ('pending', 'approved', 'denied')",
            name="ck_data_sources_reuse_status",
        ),
        db.CheckConstraint(
            "(ingestion_enabled = 0 AND public_display_enabled = 0) OR "
            "(reuse_status = 'approved' AND reuse_verified_at IS NOT NULL "
            "AND reuse_verified_by_id IS NOT NULL "
            f"AND {_NONBLANK_EVIDENCE_SQL})",
            name="ck_data_sources_permission_gate",
        ),
        db.CheckConstraint(
            "reuse_status != 'approved' OR "
            "(reuse_verified_at IS NOT NULL AND reuse_verified_by_id IS NOT NULL "
            f"AND {_NONBLANK_EVIDENCE_SQL})",
            name="ck_data_sources_approved_permission_evidence",
        ),
    )

    code = db.Column(db.String(64), nullable=False)
    name = db.Column(db.String(160), nullable=False)
    source_type = db.Column(db.String(16), nullable=False)
    publisher = db.Column(db.String(200))
    source_url = db.Column(db.Text)
    license_name = db.Column(db.String(200))
    license_url = db.Column(db.Text)
    reuse_evidence_reference = db.Column(db.String(512))
    reuse_status = db.Column(
        db.String(16), nullable=False, default="pending", server_default="pending"
    )
    reuse_verified_at = db.Column(db.DateTime)
    reuse_verified_by_id = db.Column(
        db.BigInteger().with_variant(
            mysql.BIGINT(unsigned=True), "mysql"
        ),
        db.ForeignKey(
            "admins.id",
            ondelete="RESTRICT",
            name="fk_data_sources_reuse_verified_by_id_admins",
        ),
    )
    reuse_notes = db.Column(db.Text)
    ingestion_enabled = db.Column(
        db.Boolean, nullable=False, default=False, server_default="0"
    )
    public_display_enabled = db.Column(
        db.Boolean, nullable=False, default=False, server_default="0"
    )

    batches = db.relationship(
        "ImportBatch",
        back_populates="source",
        passive_deletes="all",
    )
    inspection_manifests = db.relationship(
        "SourceInspectionManifest",
        back_populates="source",
        passive_deletes="all",
    )
    reuse_verified_by = db.relationship(
        "Admin",
        foreign_keys=[reuse_verified_by_id],
        back_populates="verified_data_sources",
    )

    @validates("code", "name")
    def validate_required_text(self, key, value):
        if not isinstance(value, str):
            raise ValueError(f"Data source {key} must be text.")
        value = value.strip()
        if not value:
            raise ValueError(f"Data source {key} cannot be empty.")
        if key == "code":
            value = value.lower()
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", value):
                raise ValueError(
                    "Data source code must use lowercase letters, digits, "
                    "and underscores, and start with a letter."
                )
        return value

    @validates("source_type")
    def validate_source_type(self, _key, value):
        if value not in SOURCE_TYPES:
            raise ValueError("Source type must be 'file' or 'rest'.")
        return value

    @validates("reuse_status")
    def validate_reuse_status(self, _key, value):
        if value not in REUSE_STATUSES:
            raise ValueError(
                f"Reuse status must be one of: {', '.join(sorted(REUSE_STATUSES))}."
            )
        return value

    @validates("reuse_evidence_reference")
    def validate_evidence_reference(self, _key, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Reuse evidence reference must be text or None.")
        return value.strip() or None

    @validates("ingestion_enabled", "public_display_enabled")
    def validate_permission_flags(self, key, value):
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be a boolean.")
        if value and (
            self.reuse_status != "approved"
            or self.reuse_verified_at is None
            or self.reuse_verified_by_id is None
            or not self.reuse_evidence_reference
        ):
            raise ValueError(
                "Ingestion and public display require verified reuse permission."
            )
        return value


def permission_evidence_is_nonblank_expression():
    evidence = DataSource.reuse_evidence_reference
    for codepoint in (9, 10, 11, 12, 13, 32):
        evidence = db.func.replace(evidence, db.func.char(codepoint), "")
    return db.func.length(evidence) > 0
