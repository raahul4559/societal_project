import secrets
import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Admin, Area, Species, Tree, TreeObservation


class SeedTestConfig:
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


class DemoSeedTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(SeedTestConfig)
        with self.app.app_context():
            engine = db.engine

            @event.listens_for(engine, "connect")
            def enable_sqlite_foreign_keys(connection, _record):
                cursor = connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_demo_seed_is_idempotent_and_marks_all_locations_as_sample(self):
        demo_password = secrets.token_urlsafe(24)
        runner = self.app.test_cli_runner()
        for _ in range(2):
            result = runner.invoke(
                args=["seed-demo"],
                env={"SEED_ADMIN_PASSWORD": demo_password},
            )
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertNotIn(demo_password, result.output)

        with self.app.app_context():
            self.assertEqual(
                db.session.scalar(db.select(db.func.count()).select_from(Admin)),
                1,
            )
            self.assertEqual(
                db.session.scalar(db.select(db.func.count()).select_from(Species)),
                4,
            )
            self.assertEqual(
                db.session.scalar(db.select(db.func.count()).select_from(Area)),
                3,
            )
            self.assertEqual(
                db.session.scalar(db.select(db.func.count()).select_from(Tree)),
                6,
            )
            self.assertEqual(
                db.session.scalar(
                    db.select(db.func.count()).select_from(TreeObservation)
                ),
                1,
            )
            trees = db.session.execute(db.select(Tree)).scalars().all()
            self.assertTrue(all(tree.location_source == "sample" for tree in trees))
            self.assertTrue(
                all("not field-surveyed" in tree.description for tree in trees)
            )
            admin = db.session.scalar(
                db.select(Admin).where(Admin.username == "demo-admin")
            )
            self.assertTrue(admin.check_password(demo_password))

    def test_seed_demo_updates_legacy_sample_tree_provenance(self):
        with self.app.app_context():
            species = Species(
                scientific_name="Quercus robur",
                common_name="English oak",
            )
            area = Area(code="DEMO-CENTRAL", name="Demonstration Arboretum")
            db.session.add_all([species, area])
            db.session.flush()
            db.session.add(
                Tree(
                    tree_code="TT-DEMO-001",
                    species_id=species.id,
                    area_id=area.id,
                    latitude=Decimal("40.712800"),
                    longitude=Decimal("-74.006000"),
                    date_recorded=date(2026, 1, 15),
                    description="Legacy sample description.",
                    location_source="unverified",
                )
            )
            db.session.commit()

        result = self.app.test_cli_runner().invoke(
            args=["seed-demo"],
            env={"SEED_ADMIN_PASSWORD": secrets.token_urlsafe(24)},
        )
        self.assertEqual(result.exit_code, 0, result.output)
        with self.app.app_context():
            tree = db.session.scalar(
                db.select(Tree).where(Tree.tree_code == "TT-DEMO-001")
            )
            self.assertEqual(tree.location_source, "sample")
            self.assertIn("not field-surveyed", tree.description)


if __name__ == "__main__":
    unittest.main()
