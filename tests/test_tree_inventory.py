import re
import secrets
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Admin, Area, Species, Tree, TreeObservation


class TreeTestConfig:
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


class TreeInventoryTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TreeTestConfig)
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
            self.admin = Admin(id=1, username="inventory-admin", display_name="Inventory Admin")
            self.admin.set_password(self.password)
            self.species_one = Species(
                scientific_name="Quercus robur",
                common_name="English oak",
            )
            self.species_two = Species(
                scientific_name="Acer campestre",
                common_name="Field maple",
            )
            self.area_one = Area(code="NORTH", name="North Park")
            self.area_two = Area(code="SOUTH", name="South Park")
            db.session.add_all(
                [
                    self.admin,
                    self.species_one,
                    self.species_two,
                    self.area_one,
                    self.area_two,
                ]
            )
            db.session.commit()
            self.admin_id = self.admin.id
            self.species_one_id = self.species_one.id
            self.species_two_id = self.species_two.id
            self.area_one_id = self.area_one.id
            self.area_two_id = self.area_two.id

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
        token = self.csrf_token("/login")
        response = self.client.post(
            "/login",
            data={
                "csrf_token": token,
                "username": "inventory-admin",
                "password": self.password,
            },
        )
        self.assertEqual(response.status_code, 302)

    def tree_form_data(self, **overrides):
        data = {
            "species_id": str(self.species_one_id),
            "area_id": str(self.area_one_id),
            "location_source": "surveyed",
            "latitude": "40.712800",
            "longitude": "-74.006000",
            "date_recorded": "2026-02-14",
            "description": "First field record",
        }
        data.update(overrides)
        return data

    def test_create_read_update_delete_and_cascade_observations(self):
        token = self.csrf_token("/trees/new")
        response = self.client.post(
            "/trees/new",
            data={"csrf_token": token, **self.tree_form_data()},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/trees/", response.headers["Location"])

        with self.app.app_context():
            tree = db.session.execute(
                db.select(Tree).where(Tree.tree_code.like("TT-%"))
            ).scalar_one()
            tree_id = tree.id
            tree_code = tree.tree_code
            self.assertRegex(tree_code, r"^TT-[A-F0-9]{32}$")
            self.assertEqual(tree.species.common_name, "English oak")
            self.assertEqual(tree.area.name, "North Park")
            self.assertEqual(tree.latitude, Decimal("40.712800"))

        detail_url = f"/trees/{tree_id}"
        detail = self.client.get(detail_url)
        self.assertEqual(detail.status_code, 200)
        self.assertIn(tree_code.encode(), detail.data)
        self.assertIn(b"North Park", detail.data)
        self.assertIn(b"40.712800", detail.data)
        self.assertIn(b"Surveyed", detail.data)

        edit_url = f"/trees/{tree_id}/edit"
        token = self.csrf_token(edit_url)
        updated_data = self.tree_form_data(
            species_id=str(self.species_two_id),
            area_id=str(self.area_two_id),
            location_source="sample",
            latitude="51.507400",
            longitude="-0.127800",
            date_recorded="2026-03-20",
            description="Updated field notes",
        )
        response = self.client.post(
            edit_url,
            data={"csrf_token": token, **updated_data},
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            tree = db.session.get(Tree, tree_id)
            self.assertEqual(tree.tree_code, tree_code)
            self.assertEqual(tree.species.scientific_name, "Acer campestre")
            self.assertEqual(tree.area.code, "SOUTH")
            self.assertEqual(tree.location_source, "sample")
            self.assertEqual(tree.latitude, Decimal("51.507400"))
            self.assertEqual(tree.description, "Updated field notes")
            db.session.add(
                TreeObservation(
                    tree_id=tree_id,
                    recorded_by=self.admin_id,
                    observed_at=datetime(2026, 3, 20, 12, 0),
                    health_status="healthy",
                )
            )
            db.session.commit()

        confirmation_url = f"{detail_url}/delete"
        confirmation = self.client.get(confirmation_url)
        self.assertEqual(confirmation.status_code, 200)
        self.assertIn(b"monitoring observations linked to this tree", confirmation.data)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Tree, tree_id))
        token = self.csrf_token(confirmation_url)
        response = self.client.post(
            f"{detail_url}/delete",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertIsNone(db.session.get(Tree, tree_id))
            self.assertEqual(
                db.session.scalar(
                    db.select(db.func.count()).select_from(TreeObservation)
                ),
                0,
            )

    def test_tree_ids_are_automatically_unique(self):
        codes = set()
        for _ in range(2):
            token = self.csrf_token("/trees/new")
            response = self.client.post(
                "/trees/new",
                data={"csrf_token": token, **self.tree_form_data()},
            )
            self.assertEqual(response.status_code, 302)
            tree_id = int(response.headers["Location"].rsplit("/", 1)[1])
            with self.app.app_context():
                codes.add(db.session.get(Tree, tree_id).tree_code)
        self.assertEqual(len(codes), 2)

    def test_search_filters_pagination_and_sorting(self):
        with self.app.app_context():
            for index in range(25):
                db.session.add(
                    Tree(
                        tree_code=f"TT-TEST-{index:03d}",
                        species_id=(
                            self.species_one_id if index % 2 == 0 else self.species_two_id
                        ),
                        area_id=(
                            self.area_one_id if index % 3 else self.area_two_id
                        ),
                        latitude=40 + Decimal(index) / 100,
                        longitude=-74,
                        date_recorded=date(2026, 1, 1) + timedelta(days=index),
                    )
                )
            db.session.commit()

        first_page = self.client.get("/trees/")
        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(first_page.data.count(b'class="tree-code-link"'), 20)
        self.assertIn(b"Page 1 of 2", first_page.data)

        second_page = self.client.get("/trees/?page=2")
        self.assertEqual(second_page.data.count(b'class="tree-code-link"'), 5)
        self.assertIn(b"Page 2 of 2", second_page.data)

        by_tree_id = self.client.get("/trees/?q=TT-TEST-021")
        self.assertIn(b"TT-TEST-021", by_tree_id.data)
        self.assertNotIn(b"TT-TEST-020", by_tree_id.data)

        by_species_name = self.client.get("/trees/?q=Field+maple")
        self.assertIn(b"12 records", by_species_name.data)

        by_species = self.client.get(f"/trees/?species_id={self.species_two_id}")
        self.assertIn(b"12 records", by_species.data)

        by_area = self.client.get(f"/trees/?area_id={self.area_two_id}")
        self.assertIn(b"9 records", by_area.data)

        sorted_page = self.client.get("/trees/?sort=tree_code&direction=desc")
        self.assertLess(
            sorted_page.data.index(b"TT-TEST-024"),
            sorted_page.data.index(b"TT-TEST-023"),
        )
        self.assertEqual(self.client.get("/trees/?page=invalid").status_code, 400)
        self.assertEqual(
            self.client.get("/trees/?sort=tree_code%20desc").status_code,
            400,
        )

        escaped_search = self.client.get("/trees/?q=%25")
        self.assertIn(b"No trees match these filters", escaped_search.data)

    def test_server_validation_rejects_invalid_coordinates_and_catalog_ids(self):
        token = self.csrf_token("/trees/new")
        response = self.client.post(
            "/trees/new",
            data={
                "csrf_token": token,
                **self.tree_form_data(latitude="91"),
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Latitude must be between -90 and 90.", response.data)

        response = self.client.post(
            "/trees/new",
            data={
                "csrf_token": token,
                **self.tree_form_data(longitude="NaN"),
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Longitude must be between -180 and 180.", response.data)

        response = self.client.post(
            "/trees/new",
            data={
                "csrf_token": token,
                **self.tree_form_data(species_id="999999"),
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Not a valid choice.", response.data)

        response = self.client.post(
            "/trees/new",
            data={
                "csrf_token": token,
                **self.tree_form_data(location_source="unknown"),
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Not a valid choice.", response.data)

        missing_coordinates = self.tree_form_data()
        missing_coordinates.pop("latitude")
        missing_coordinates.pop("longitude")
        response = self.client.post(
            "/trees/new",
            data={"csrf_token": token, **missing_coordinates},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"This field is required.", response.data)

        with self.app.app_context():
            self.assertEqual(db.session.scalar(db.select(db.func.count()).select_from(Tree)), 0)


if __name__ == "__main__":
    unittest.main()
