from decimal import Decimal, InvalidOperation

from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, utcnow


class ImportedTreeRecord(IdMixin, db.Model):
    __tablename__ = "imported_tree_records"
    __table_args__ = (
        db.UniqueConstraint(
            "import_batch_id",
            "source_record_key",
            name="uq_imported_tree_records_batch_source_key",
        ),
        db.UniqueConstraint(
            "identity_key",
            name="uq_imported_tree_records_identity_key",
        ),
        db.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_imported_tree_records_coordinate_pair",
        ),
        db.CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_imported_tree_records_latitude_range",
        ),
        db.CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_imported_tree_records_longitude_range",
        ),
        db.CheckConstraint(
            "(height_m IS NULL OR height_m >= 0) AND "
            "(trunk_girth_cm IS NULL OR trunk_girth_cm >= 0)",
            name="ck_imported_tree_records_nonnegative_measurements",
        ),
        db.Index("ix_imported_tree_records_batch", "import_batch_id"),
        db.Index("ix_imported_tree_records_source_tree_id", "source_tree_id"),
        db.Index(
            "ix_imported_tree_records_fingerprint", "record_fingerprint"
        ),
        db.Index("ix_imported_tree_records_species_name", "normalized_species_name"),
        db.Index("ix_imported_tree_records_area_zone", "source_area_or_zone"),
        db.Index("ix_imported_tree_records_status", "source_status"),
        db.Index("ix_imported_tree_records_health", "normalized_health_status"),
        db.Index("ix_imported_tree_records_coordinates", "latitude", "longitude"),
    )

    import_batch_id = db.Column(
        mysql.BIGINT(unsigned=True),
        db.ForeignKey(
            "import_batches.id",
            ondelete="RESTRICT",
            name="fk_imported_tree_records_import_batch_id_import_batches",
        ),
        nullable=False,
    )
    species_id = db.Column(
        mysql.BIGINT(unsigned=True),
        db.ForeignKey(
            "species.id",
            ondelete="SET NULL",
            name="fk_imported_tree_records_species_id_species",
        ),
    )
    area_id = db.Column(
        mysql.BIGINT(unsigned=True),
        db.ForeignKey(
            "areas.id",
            ondelete="SET NULL",
            name="fk_imported_tree_records_area_id_areas",
        ),
    )
    source_record_key = db.Column(
        db.String(512).with_variant(
            mysql.VARCHAR(512, collation="utf8mb4_bin"), "mysql"
        ),
        nullable=False,
    )
    identity_key = db.Column(db.String(64), nullable=False)
    record_fingerprint = db.Column(db.String(64), nullable=False)
    source_tree_id = db.Column(db.String(512))
    original_species_name = db.Column(db.String(500))
    normalized_species_name = db.Column(db.String(500))
    source_area_code = db.Column(db.String(255))
    source_area_name = db.Column(db.String(255))
    source_area_or_zone = db.Column(db.String(255))
    latitude = db.Column(db.Numeric(12, 9))
    longitude = db.Column(db.Numeric(12, 9))
    source_crs = db.Column(db.String(80))
    source_geometry = db.Column(db.JSON)
    census_date = db.Column(db.Date)
    source_status = db.Column(db.String(128))
    source_health_status = db.Column(db.String(128))
    normalized_health_status = db.Column(db.String(128))
    height_m = db.Column(db.Numeric(10, 3))
    trunk_girth_cm = db.Column(db.Numeric(10, 3))
    canopy_type = db.Column(db.String(128))
    source_attributes = db.Column(db.JSON)
    imported_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    batch = db.relationship("ImportBatch", back_populates="records")
    species = db.relationship("Species")
    area = db.relationship("Area")

    @validates("source_record_key", "identity_key", "record_fingerprint")
    def validate_required_keys(self, key, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} cannot be empty.")
        value = value.strip()
        if key == "source_record_key" and len(value) > 512:
            raise ValueError("source_record_key cannot exceed 512 characters.")
        if key in {"identity_key", "record_fingerprint"} and (
            len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise ValueError(f"{key} must be a lowercase SHA-256 hex digest.")
        return value

    @validates("latitude", "longitude")
    def validate_coordinates(self, key, value):
        if value is None:
            return None
        try:
            coordinate = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as error:
            raise ValueError(f"{key} must be a valid number.") from error
        if not coordinate.is_finite():
            raise ValueError(f"{key} must be a finite number.")
        minimum, maximum = (
            (Decimal("-90"), Decimal("90"))
            if key == "latitude"
            else (Decimal("-180"), Decimal("180"))
        )
        if not minimum <= coordinate <= maximum:
            raise ValueError(f"{key} must be between {minimum} and {maximum}.")
        return coordinate

    @validates("height_m", "trunk_girth_cm")
    def validate_measurements(self, key, value):
        if value is None:
            return None
        try:
            measurement = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as error:
            raise ValueError(f"{key} must be a valid number.") from error
        if not measurement.is_finite() or measurement < 0:
            raise ValueError(f"{key} must be a non-negative number.")
        return measurement
