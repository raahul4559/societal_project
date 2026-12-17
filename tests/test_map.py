import re
import secrets
import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Admin, Area, Species, Tree


class MapTestConfig:
    SECRET_KEY = secrets.token_urlsafe(32)
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    SESSION_REFRESH_EACH_REQUEST = True
    WTF_CSRF_ENABLED = True
    TESTING = True


class TreeMapTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(MapTestConfig)
        self.client = self.app.test_client()
        self.password = secrets.token_urlsafe(24)
        with self.app.app_context():
            engine = db.engine

            @event.listens_for(engine, "connect")
            def enable_sqlite_foreign_keys(connection, _record):
                cursor = connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

            db.create_all()
            admin = Admin(id=1, username="map-admin", display_name="Map Admin")
            admin.set_password(self.password)
            self.oak = Species(
                scientific_name="Quercus robur",
                common_name="English oak",
            )
            self.maple = Species(
                scientific_name="Acer campestre",
                common_name="Field maple",
            )
            self.north_area = Area(code="NORTH", name="North Park")
            self.south_area = Area(code="SOUTH", name="South Park")
            db.session.add_all(
                [admin, self.oak, self.maple, self.north_area, self.south_area]
            )
            db.session.flush()
            self.oak_id = self.oak.id
            self.maple_id = self.maple.id
            self.north_area_id = self.north_area.id
            self.south_area_id = self.south_area.id
            self.surveyed_tree = Tree(
                tree_code="TT-MAP-SURVEYED",
                species_id=self.oak_id,
                area_id=self.north_area_id,
                latitude=Decimal("40.712800"),
                longitude=Decimal("-74.006000"),
                date_recorded=date(2026, 1, 15),
                location_source="surveyed",
            )
            self.sample_tree = Tree(
                tree_code="TT-MAP-SAMPLE",
                species_id=self.maple_id,
                area_id=self.south_area_id,
                latitude=Decimal("51.507400"),
                longitude=Decimal("-0.127800"),
                date_recorded=date(2026, 2, 20),
                location_source="sample",
            )
            db.session.add_all([self.surveyed_tree, self.sample_tree])
            db.session.commit()
            self.surveyed_tree_id = self.surveyed_tree.id

        self.sign_in()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def csrf_token(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        match = re.search(
            rb'name="csrf_token"[^>]*value="([^"]+)"',
            response.get_data(),
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def sign_in(self):
        response = self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token("/login"),
                "username": "map-admin",
                "password": self.password,
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_map_page_and_location_picker_render_for_add_and_edit(self):
        response = self.client.get("/map/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-tree-data-url="/map/trees"', response.data)
        self.assertIn(b"leaflet@1.9.4", response.data)
        self.assertIn(b"tree-map.js", response.data)
        map_script = self.client.get("/static/js/tree-map.js")
        self.assertIn(b"openstreetmap.org/copyright", map_script.data)
        self.assertIn(b"const defaultCenter = [12.9716, 77.5946]", map_script.data)
        self.assertIn(b"const defaultZoom = 12", map_script.data)
        map_script.close()
        location_picker_script = self.client.get(
            "/static/js/tree-location-picker.js"
        )
        self.assertIn(b"map.setView([12.9716, 77.5946], 12)", location_picker_script.data)
        location_picker_script.close()
        self.assertIn(b"Surveyed", response.data)
        self.assertIn(b"Sample data", response.data)
        self.assertIn(b"Reset filters", response.data)

        create_form = self.client.get("/trees/new")
        self.assertEqual(create_form.status_code, 200)
        self.assertIn(b'id="tree-location-picker"', create_form.data)
        self.assertIn(b"Choose a location on the map", create_form.data)
        self.assertIn(b"latitude", create_form.data)
        self.assertIn(b"longitude", create_form.data)

        edit_form = self.client.get(f"/trees/{self.surveyed_tree_id}/edit")
        self.assertEqual(edit_form.status_code, 200)
        self.assertIn(b'value="40.712800"', edit_form.data)
        self.assertIn(b'value="-74.006000"', edit_form.data)
        self.assertIn(b'<option selected value="surveyed">', edit_form.data)

    def test_tree_data_returns_real_coordinates_details_and_source(self):
        response = self.client.get("/map/trees")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(len(payload["trees"]), 2)

        sample = next(
            tree for tree in payload["trees"] if tree["tree_id"] == "TT-MAP-SAMPLE"
        )
        self.assertEqual(sample["latitude"], 51.5074)
        self.assertEqual(sample["longitude"], -0.1278)
        self.assertEqual(sample["species_name"], "Field maple")
        self.assertEqual(sample["scientific_name"], "Acer campestre")
        self.assertEqual(sample["area"], "South Park")
        self.assertEqual(sample["date_recorded"], "2026-02-20")
        self.assertEqual(sample["location_source"], "sample")
        self.assertTrue(sample["detail_url"].startswith("/trees/"))

        surveyed = next(
            tree for tree in payload["trees"] if tree["tree_id"] == "TT-MAP-SURVEYED"
        )
        self.assertEqual(surveyed["latitude"], 40.7128)
        self.assertEqual(surveyed["longitude"], -74.006)
        self.assertEqual(surveyed["location_source"], "surveyed")

    def test_species_and_area_filters_and_invalid_filter_responses(self):
        by_species = self.client.get(f"/map/trees?species_id={self.maple_id}")
        self.assertEqual(by_species.status_code, 200)
        self.assertEqual(
            [tree["tree_id"] for tree in by_species.get_json()["trees"]],
            ["TT-MAP-SAMPLE"],
        )

        by_area = self.client.get(f"/map/trees?area_id={self.north_area_id}")
        self.assertEqual(by_area.status_code, 200)
        self.assertEqual(
            [tree["tree_id"] for tree in by_area.get_json()["trees"]],
            ["TT-MAP-SURVEYED"],
        )

        combined = self.client.get(
            f"/map/trees?species_id={self.oak_id}&area_id={self.south_area_id}"
        )
        self.assertEqual(combined.status_code, 200)
        self.assertEqual(combined.get_json()["trees"], [])

        invalid = self.client.get("/map/trees?species_id=invalid")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.get_json()["error"], "Invalid species id filter.")
        invalid = self.client.get("/map/trees?area_id=0")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.get_json()["error"], "Invalid area id filter.")

    def test_map_page_and_data_endpoint_require_authentication(self):
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/map/").status_code, 302)
        self.assertEqual(anonymous.get("/map/trees").status_code, 302)


if __name__ == "__main__":
    unittest.main()
