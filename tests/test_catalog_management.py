import re
import secrets
import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Admin, Area, Species, Tree


class CatalogTestConfig:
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


class CatalogManagementTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(CatalogTestConfig)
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
            admin = Admin(id=1, username="catalog-admin", display_name="Catalog Admin")
            admin.set_password(self.password)
            self.species = Species(
                scientific_name="Quercus robur",
                common_name="English oak",
                family="Fagaceae",
            )
            self.area = Area(
                code="CENTRAL",
                name="Central Park",
                geographical_info="Central district",
            )
            db.session.add_all([admin, self.species, self.area])
            db.session.commit()
            self.species_id = self.species.id
            self.area_id = self.area.id
            self.admin_id = admin.id
        self.sign_in()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def token_from(self, response):
        self.assertEqual(response.status_code, 200)
        match = re.search(
            rb'name="csrf_token"[^>]*value="([^"]+)"',
            response.get_data(),
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def token_for(self, path):
        return self.token_from(self.client.get(path))

    def sign_in(self):
        token = self.token_for("/login")
        response = self.client.post(
            "/login",
            data={
                "csrf_token": token,
                "username": "catalog-admin",
                "password": self.password,
            },
        )
        self.assertEqual(response.status_code, 302)

    def post_form(self, path, data):
        return self.client.post(
            path,
            data={"csrf_token": self.token_for(path), **data},
        )

    def add_tree(self, tree_code, *, species_id=None, area_id=None):
        with self.app.app_context():
            tree = Tree(
                tree_code=tree_code,
                species_id=species_id or self.species_id,
                area_id=area_id or self.area_id,
                latitude=Decimal("40.712800"),
                longitude=Decimal("-74.006000"),
                date_recorded=date(2026, 1, 15),
            )
            db.session.add(tree)
            db.session.commit()
            return tree.id

    def test_species_crud_duplicate_prevention_and_tree_references(self):
        response = self.post_form(
            "/species/new",
            {
                "common_name": "Red maple",
                "scientific_name": "Acer rubrum",
                "description": "A deciduous tree.",
            },
        )
        self.assertEqual(response.status_code, 302)
        species_id = int(response.headers["Location"].rsplit("/", 1)[1])
        tree_id = self.add_tree("TT-CATALOG-SPECIES", species_id=species_id)

        edit_url = f"/species/{species_id}/edit"
        response = self.post_form(
            edit_url,
            {
                "common_name": "Scarlet maple",
                "scientific_name": "Acer rubrum",
                "description": "Updated description.",
            },
        )
        self.assertEqual(response.status_code, 302)
        detail = self.client.get(f"/species/{species_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Species ID", detail.data)
        self.assertIn(str(species_id).encode(), detail.data)
        self.assertIn(b"Scarlet maple", detail.data)
        self.assertIn(b"1 registered tree", detail.data)
        self.assertIn(b"TT-CATALOG-SPECIES", detail.data)

        catalog = self.client.get("/species/")
        self.assertIn(b"Scarlet maple", catalog.data)
        self.assertIn(b">1<", catalog.data)
        duplicate = self.post_form(
            "/species/new",
            {
                "common_name": "Another maple",
                "scientific_name": "ACER RUBRUM",
                "description": "",
            },
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertIn(b"scientific name already exists", duplicate.data)
        with self.app.app_context():
            self.assertEqual(
                db.session.scalar(
                    db.select(db.func.count()).select_from(Species).where(
                        db.func.lower(Species.scientific_name) == "acer rubrum"
                    )
                ),
                1,
            )
            self.assertEqual(db.session.get(Tree, tree_id).species_id, species_id)
            self.assertEqual(
                db.session.get(Species, self.species_id).family,
                "Fagaceae",
            )

        confirmation_url = f"/species/{species_id}/delete"
        blocked_confirmation = self.client.get(confirmation_url)
        self.assertIn(b"Deletion is blocked", blocked_confirmation.data)
        self.assertNotIn(b"Delete species</button>", blocked_confirmation.data)
        token = self.token_for("/species/new")
        blocked_delete = self.client.post(
            confirmation_url,
            data={"csrf_token": token},
            follow_redirects=True,
        )
        self.assertIn(b"registered tree(s) reference this species", blocked_delete.data)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Tree, tree_id))

        with self.app.app_context():
            db.session.delete(db.session.get(Tree, tree_id))
            db.session.commit()
        available_confirmation = self.client.get(confirmation_url)
        self.assertIn(b"No trees reference this species", available_confirmation.data)
        token = self.token_from(available_confirmation)
        deleted = self.client.post(
            confirmation_url,
            data={"csrf_token": token},
        )
        self.assertEqual(deleted.status_code, 302)
        with self.app.app_context():
            self.assertIsNone(db.session.get(Species, species_id))

    def test_area_crud_geography_counts_and_tree_references(self):
        response = self.post_form(
            "/areas/new",
            {
                "code": "RIVER-WALK",
                "name": "River Walk",
                "description": "Riverside trees.",
                "geographical_info": "West bank, between the bridges.",
            },
        )
        self.assertEqual(response.status_code, 302)
        area_id = int(response.headers["Location"].rsplit("/", 1)[1])
        tree_id = self.add_tree("TT-CATALOG-AREA", area_id=area_id)

        detail = self.client.get(f"/areas/{area_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Area record ID", detail.data)
        self.assertIn(str(area_id).encode(), detail.data)
        self.assertIn(b"West bank, between the bridges.", detail.data)
        self.assertIn(b"1 registered tree", detail.data)
        self.assertIn(b"TT-CATALOG-AREA", detail.data)

        catalog = self.client.get("/areas/")
        self.assertIn(b"RIVER-WALK", catalog.data)
        self.assertIn(b">1<", catalog.data)

        edit_url = f"/areas/{area_id}/edit"
        updated = self.post_form(
            edit_url,
            {
                "code": "RIVER-EDGE",
                "name": "River Edge",
                "description": "Updated area notes.",
                "geographical_info": "East bank.",
            },
        )
        self.assertEqual(updated.status_code, 302)
        duplicate = self.post_form(
            "/areas/new",
            {
                "code": "river-edge",
                "name": "Duplicate area",
                "description": "",
                "geographical_info": "",
            },
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertIn(b"Area ID / code already exists", duplicate.data)
        with self.app.app_context():
            tree = db.session.get(Tree, tree_id)
            self.assertEqual(tree.area_id, area_id)
            self.assertEqual(tree.area.code, "RIVER-EDGE")
            self.assertEqual(tree.area.name, "River Edge")
            self.assertEqual(tree.area.geographical_info, "East bank.")

        confirmation_url = f"/areas/{area_id}/delete"
        blocked_confirmation = self.client.get(confirmation_url)
        self.assertIn(b"Deletion is blocked", blocked_confirmation.data)
        token = self.token_for("/areas/new")
        blocked_delete = self.client.post(
            confirmation_url,
            data={"csrf_token": token},
            follow_redirects=True,
        )
        self.assertIn(b"registered tree(s) reference this area", blocked_delete.data)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Tree, tree_id))

        with self.app.app_context():
            db.session.delete(db.session.get(Tree, tree_id))
            db.session.commit()
        available_confirmation = self.client.get(confirmation_url)
        self.assertIn(b"No trees reference this area", available_confirmation.data)
        token = self.token_from(available_confirmation)
        deleted = self.client.post(
            confirmation_url,
            data={"csrf_token": token},
        )
        self.assertEqual(deleted.status_code, 302)
        with self.app.app_context():
            self.assertIsNone(db.session.get(Area, area_id))

    def test_catalog_forms_validate_required_fields_and_routes_are_protected(self):
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/species/").status_code, 302)
        self.assertEqual(anonymous.get("/areas/").status_code, 302)

        invalid_species = self.post_form(
            "/species/new",
            {"common_name": "Unnamed", "scientific_name": "   ", "description": ""},
        )
        self.assertEqual(invalid_species.status_code, 400)
        self.assertIn(b"Enter the scientific name.", invalid_species.data)

        invalid_area = self.post_form(
            "/areas/new",
            {
                "code": "",
                "name": "No code",
                "description": "",
                "geographical_info": "",
            },
        )
        self.assertEqual(invalid_area.status_code, 400)
        self.assertIn(b"Enter the Area ID / code.", invalid_area.data)
        with self.app.app_context():
            self.assertEqual(db.session.scalar(db.select(db.func.count()).select_from(Species)), 1)
            self.assertEqual(db.session.scalar(db.select(db.func.count()).select_from(Area)), 1)


if __name__ == "__main__":
    unittest.main()
