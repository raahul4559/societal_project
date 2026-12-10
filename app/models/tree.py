from decimal import Decimal, InvalidOperation

from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, TimestampMixin


def _validate_coordinate(value, field, minimum, maximum):
    try:
        coordinate = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError(f"{field} must be a valid number.") from error

    if not coordinate.is_finite() or not minimum <= coordinate <= maximum:
        raise ValueError(f"{field} must be between {minimum} and {maximum}.")
    return coordinate


class Tree(IdMixin, TimestampMixin, db.Model):
    __tablename__ = "trees"
    __table_args__ = (
        db.UniqueConstraint("tree_code", name="uq_trees_tree_code"),
        db.CheckConstraint(
            "latitude >= -90 AND latitude <= 90",
            name="ck_trees_latitude_range",
        ),
        db.CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name="ck_trees_longitude_range",
        ),
        db.CheckConstraint(
            "inventory_status IN ('present', 'removed')",
            name="ck_trees_inventory_status",
        ),
        db.CheckConstraint(
            "location_source IN ('surveyed', 'sample', 'unverified')",
            name="ck_trees_location_source",
        ),
        db.Index("ix_trees_species_id", "species_id"),
        db.Index("ix_trees_area_inventory_status", "area_id", "inventory_status"),
        db.Index("ix_trees_coordinates", "latitude", "longitude"),
    )

    tree_code = db.Column(db.String(60), nullable=False)
    species_id = db.Column(
        mysql.BIGINT(unsigned=True),
        db.ForeignKey(
            "species.id", ondelete="RESTRICT", name="fk_trees_species_id_species"
        ),
        nullable=False,
    )
    area_id = db.Column(
        mysql.BIGINT(unsigned=True),
        db.ForeignKey("areas.id", ondelete="RESTRICT", name="fk_trees_area_id_areas"),
        nullable=False,
    )
    latitude = db.Column(db.Numeric(9, 6), nullable=False)
    longitude = db.Column(db.Numeric(9, 6), nullable=False)
    date_recorded = db.Column(db.Date, nullable=False)
    planted_on = db.Column(db.Date)
    description = db.Column(db.Text)
    inventory_status = db.Column(
        db.String(16),
        nullable=False,
        default="present",
        server_default="present",
    )
    location_source = db.Column(
        db.String(16),
        nullable=False,
        default="unverified",
        server_default="unverified",
    )

    species = db.relationship("Species", back_populates="trees")
    area = db.relationship("Area", back_populates="trees")
    observations = db.relationship(
        "TreeObservation",
        back_populates="tree",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @validates("tree_code")
    def validate_tree_code(self, _key, value):
        value = value.strip()
        if not value:
            raise ValueError("Tree code cannot be empty.")
        return value

    @validates("latitude")
    def validate_latitude(self, _key, value):
        return _validate_coordinate(value, "Latitude", Decimal("-90"), Decimal("90"))

    @validates("longitude")
    def validate_longitude(self, _key, value):
        return _validate_coordinate(
            value, "Longitude", Decimal("-180"), Decimal("180")
        )

    @validates("inventory_status")
    def validate_inventory_status(self, _key, value):
        if value not in {"present", "removed"}:
            raise ValueError("Inventory status must be 'present' or 'removed'.")
        return value

    @validates("location_source")
    def validate_location_source(self, _key, value):
        if value not in {"surveyed", "sample", "unverified"}:
            raise ValueError(
                "Location source must be 'surveyed', 'sample', or 'unverified'."
            )
        return value
