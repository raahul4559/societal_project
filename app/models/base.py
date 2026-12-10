from datetime import datetime, timezone

from sqlalchemy.dialects import mysql

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class IdMixin:
    id = db.Column(
        db.BigInteger().with_variant(
            mysql.BIGINT(unsigned=True), "mysql"
        ).with_variant(db.Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )


class TimestampMixin:
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
