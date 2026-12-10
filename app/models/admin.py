from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy.orm import validates

from app.extensions import db
from app.models.base import IdMixin, TimestampMixin


class Admin(IdMixin, TimestampMixin, UserMixin, db.Model):
    __tablename__ = "admins"
    __table_args__ = (
        db.UniqueConstraint("username", name="uq_admins_username"),
    )

    username = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(120), nullable=False)
    is_active = db.Column(
        db.Boolean, nullable=False, default=True, server_default="1"
    )

    observations = db.relationship(
        "TreeObservation", back_populates="admin", passive_deletes="all"
    )
    import_batches = db.relationship(
        "ImportBatch", back_populates="uploaded_by", passive_deletes="all"
    )
    verified_data_sources = db.relationship(
        "DataSource",
        back_populates="reuse_verified_by",
        foreign_keys="DataSource.reuse_verified_by_id",
        passive_deletes="all",
    )

    @validates("username")
    def validate_username(self, _key, value):
        value = value.strip()
        if not value:
            raise ValueError("Admin username cannot be empty.")
        return value

    @validates("display_name")
    def validate_display_name(self, _key, value):
        value = value.strip()
        if not value:
            raise ValueError("Admin display name cannot be empty.")
        return value

    def set_password(self, password):
        if not isinstance(password, str) or not 12 <= len(password) <= 128:
            raise ValueError("Password must be between 12 and 128 characters.")
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
