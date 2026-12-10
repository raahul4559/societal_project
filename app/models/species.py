from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, TimestampMixin


class Species(IdMixin, TimestampMixin, db.Model):
    __tablename__ = "species"
    __table_args__ = (
        db.UniqueConstraint("scientific_name", name="uq_species_scientific_name"),
    )

    scientific_name = db.Column(db.String(160), nullable=False)
    common_name = db.Column(db.String(160))
    family = db.Column(db.String(120))
    description = db.Column(db.Text)

    trees = db.relationship("Tree", back_populates="species", passive_deletes="all")

    @validates("scientific_name")
    def validate_scientific_name(self, _key, value):
        value = value.strip()
        if not value:
            raise ValueError("Species scientific name cannot be empty.")
        return value
