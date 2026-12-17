"""Shared setup for the census tests."""

import gzip
import re
import secrets
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from app import create_app
from app.extensions import db
from app.models import Admin


HEADER = "object_id,source_tree_id,species_name,ward,status,latitude,longitude"
# Two trees a few metres apart, one across the city, one complaint, one "Others".
ROWS = (
    "1,GN001,Mangifera Indica L.,110,1,12.965000,77.587000",
    "2,GN001,Mangifera Indica L.,110,1,12.965010,77.587010",
    "3,GN003,Pongamia Pinnata (L.) Pierre,9,,12.914000,77.520000",
    "4,GN004,Pongamia Pinnata (L.) Pierre,9,0,13.050000,77.650000",
    "5,GN005,Others,160,1,13.100000,77.700000",
)


class CensusTestConfig:
    SECRET_KEY = secrets.token_urlsafe(32)
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SESSION_COOKIE_SECURE = False
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    TESTING = True


class CensusTestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.app = create_app(CensusTestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def write_census(self, rows=ROWS, name="census.csv.gz"):
        path = self.directory / name
        text = "\n".join((HEADER, *rows)) + "\n"
        path.write_bytes(gzip.compress(text.encode("utf-8")))
        return path

    def sign_in(self):
        with self.app.app_context():
            admin = Admin(id=1, username="census-admin", display_name="Census Admin")
            password = secrets.token_urlsafe(24)
            admin.set_password(password)
            db.session.add(admin)
            db.session.commit()
        page = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token" type="hidden" value="([^"]+)"', page)
        response = self.client.post(
            "/login",
            data={
                "csrf_token": token.group(1),
                "username": "census-admin",
                "password": password,
            },
        )
        self.assertEqual(response.status_code, 302)
