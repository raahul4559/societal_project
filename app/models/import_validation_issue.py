from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, utcnow


ISSUE_SEVERITIES = {"error", "warning"}


class ImportValidationIssue(IdMixin, db.Model):
    __tablename__ = "import_validation_issues"
    __table_args__ = (
        db.CheckConstraint(
            "severity IN ('error', 'warning')",
            name="ck_import_validation_issues_severity",
        ),
        db.CheckConstraint(
            "row_number IS NULL OR row_number > 0",
            name="ck_import_validation_issues_positive_row_number",
        ),
        db.Index(
            "ix_import_validation_issues_batch_severity",
            "import_batch_id",
            "severity",
        ),
        db.Index(
            "ix_import_validation_issues_batch_row",
            "import_batch_id",
            "row_number",
        ),
    )

    import_batch_id = db.Column(
        db.BigInteger().with_variant(
            mysql.BIGINT(unsigned=True), "mysql"
        ),
        db.ForeignKey(
            "import_batches.id",
            ondelete="RESTRICT",
            name="fk_import_validation_issues_import_batch_id_import_batches",
        ),
        nullable=False,
    )
    row_number = db.Column(db.Integer)
    source_record_key = db.Column(db.String(512))
    duplicate_of_record_key = db.Column(db.String(512))
    severity = db.Column(db.String(16), nullable=False, default="error")
    code = db.Column(db.String(64), nullable=False)
    field_name = db.Column(db.String(128))
    message = db.Column(db.String(1000), nullable=False)
    value_excerpt = db.Column(db.String(512))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    batch = db.relationship("ImportBatch", back_populates="issues")

    @validates("severity")
    def validate_severity(self, _key, value):
        if value not in ISSUE_SEVERITIES:
            raise ValueError("Issue severity must be 'error' or 'warning'.")
        return value

    @validates("code", "message")
    def validate_required_text(self, key, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} cannot be empty.")
        return value.strip()
