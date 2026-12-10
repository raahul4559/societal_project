from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, TimestampMixin


class Area(IdMixin, TimestampMixin, db.Model):
    __tablename__ = "areas"
    __table_args__ = (db.UniqueConstraint("code", name="uq_areas_code"),)

    code = db.Column(db.String(40), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    geographical_info = db.Column(db.Text)

    trees = db.relationship("Tree", back_populates="area", passive_deletes="all")

    @validates("code", "name")
    def validate_required_text(self, key, value):
        value = value.strip()
        if not value:
            raise ValueError(f"Area {key} cannot be empty.")
        return value
