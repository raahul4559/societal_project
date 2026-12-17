from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.import_constants import DUPLICATE_ISSUE_CODE
from app.extensions import db
from app.models.base import IdMixin, utcnow


ISSUE_SEVERITIES = {"error", "warning"}
_NONBLANK_SOURCE_KEY_SQL = (
    "length(replace(replace(replace(replace(replace(replace("
    "source_record_key, char(9), ''), char(10), ''), char(11), ''), "
    "char(12), ''), char(13), ''), char(32), '')) > 0"
)


class ImportValidationIssue(IdMixin, db.Model):
    __tablename__ = "import_validation_issues"
    __table_args__ = (
        db.CheckConstraint(
            "severity IN ('error', 'warning')",
            name="ck_import_validation_issues_severity",
        ),
        db.CheckConstraint(
            "`row_number` IS NULL OR `row_number` > 0",
            name="ck_import_validation_issues_positive_row_number",
        ),
        db.CheckConstraint(
            "severity != 'error' OR "
            f"(source_record_key IS NOT NULL AND {_NONBLANK_SOURCE_KEY_SQL})",
            name="ck_import_validation_issues_error_row_key",
        ),
        db.CheckConstraint(
            f"code != '{DUPLICATE_ISSUE_CODE}' OR "
            "(source_record_key IS NOT NULL AND duplicate_of_record_key IS NOT NULL "
            "AND source_record_key != duplicate_of_record_key)",
            name="ck_import_validation_issues_duplicate_keys",
        ),
        db.UniqueConstraint(
            "import_batch_id",
            "issue_key",
            name="uq_import_validation_issues_batch_issue_key",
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
        db.Index(
            "ix_import_validation_issues_batch_code_key",
            "import_batch_id",
            "code",
            "issue_key",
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
    source_record_key = db.Column(
        db.String(512).with_variant(
            mysql.VARCHAR(512, collation="utf8mb4_bin"), "mysql"
        )
    )
    duplicate_of_record_key = db.Column(
        db.String(512).with_variant(
            mysql.VARCHAR(512, collation="utf8mb4_bin"), "mysql"
        )
    )
    issue_key = db.Column(db.String(64), nullable=False)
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
        value = value.strip()
        max_length = 64 if key == "code" else 1000
        if len(value) > max_length:
            raise ValueError(f"{key} cannot exceed {max_length} characters.")
        return value

    @validates("source_record_key", "duplicate_of_record_key")
    def validate_optional_record_key(self, key, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be non-empty text or None.")
        value = value.strip()
        if len(value) > 512:
            raise ValueError(f"{key} cannot exceed 512 characters.")
        return value

    @validates("field_name", "value_excerpt")
    def validate_optional_text(self, key, value):
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{key} must be text or None.")
        max_length = 128 if key == "field_name" else 512
        if value is not None and len(value) > max_length:
            raise ValueError(f"{key} cannot exceed {max_length} characters.")
        return value

    @validates("issue_key")
    def validate_issue_key(self, _key, value):
        if not isinstance(value, str) or len(value) != 64 or any(
            character not in "0123456789abcdef" for character in value
        ):
            raise ValueError("Issue key must be a lowercase SHA-256 hex digest.")
        return value
