from decimal import Decimal, InvalidOperation

from sqlalchemy.dialects import mysql
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, utcnow


HEALTH_STATUSES = {"not_assessed", "healthy", "fair", "poor", "critical", "dead"}


class TreeObservation(IdMixin, db.Model):
    __tablename__ = "tree_observations"
    __table_args__ = (
        db.CheckConstraint(
            "height_m IS NULL OR height_m >= 0",
            name="ck_tree_observations_height_nonnegative",
        ),
        db.CheckConstraint(
            "dbh_cm IS NULL OR dbh_cm >= 0",
            name="ck_tree_observations_dbh_nonnegative",
        ),
        db.CheckConstraint(
            "health_status IN "
            "('not_assessed', 'healthy', 'fair', 'poor', 'critical', 'dead')",
            name="ck_tree_observations_health_status",
        ),
        db.Index("ix_tree_observations_tree_observed", "tree_id", "observed_at"),
    )

    tree_id = db.Column(
        mysql.BIGINT(unsigned=True),
        db.ForeignKey(
            "trees.id", ondelete="CASCADE", name="fk_tree_observations_tree_id_trees"
        ),
        nullable=False,
    )
    recorded_by = db.Column(
        mysql.BIGINT(unsigned=True),
        db.ForeignKey(
            "admins.id",
            ondelete="RESTRICT",
            name="fk_tree_observations_recorded_by_admins",
        ),
        nullable=False,
    )
    observed_at = db.Column(db.DateTime, nullable=False)
    height_m = db.Column(db.Numeric(6, 2))
    dbh_cm = db.Column(db.Numeric(6, 2))
    health_status = db.Column(
        db.String(20),
        nullable=False,
        default="not_assessed",
        server_default="not_assessed",
    )
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    tree = db.relationship("Tree", back_populates="observations")
    admin = db.relationship("Admin", back_populates="observations")

    @validates("height_m", "dbh_cm")
    def validate_measurement(self, key, value):
        if value is None:
            return value
        try:
            measurement = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as error:
            raise ValueError(f"{key} must be a valid number.") from error
        if not measurement.is_finite() or measurement < 0:
            raise ValueError(f"{key} must be a non-negative number.")
        return measurement

    @validates("health_status")
    def validate_health_status(self, _key, value):
        if value not in HEALTH_STATUSES:
            raise ValueError(
                f"Health status must be one of: {', '.join(sorted(HEALTH_STATUSES))}."
            )
        return value
