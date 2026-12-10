import json
import re
import secrets
import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Admin, Area, Species, Tree


class DashboardTestConfig:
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


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(DashboardTestConfig)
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
            admin = Admin(id=1, username="dashboard-admin", display_name="Dashboard Admin")
            admin.set_password(self.password)
            self.species = Species(
                scientific_name="Quercus robur",
                common_name="English oak",
            )
            self.area = Area(code="CENTRAL", name="Central Park")
            db.session.add_all([admin, self.species, self.area])
            db.session.commit()
            self.species_id = self.species.id
            self.area_id = self.area.id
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
                "username": "dashboard-admin",
                "password": self.password,
            },
        )
        self.assertEqual(response.status_code, 302)

    def chart_data(self, response):
        match = re.search(
            rb'<script id="dashboard-chart-data" type="application/json">(.*?)</script>',
            response.data,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        return json.loads(match.group(1))

    def metric_value(self, response, name):
        match = re.search(
            rf'data-dashboard-stat="{name}".*?<p class="metric-value">(\d+)</p>'.encode(),
            response.data,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        return int(match.group(1))

    def add_tree(
        self,
        tree_code,
        *,
        species_id=None,
        area_id=None,
        location_source="surveyed",
    ):
        with self.app.app_context():
            tree = Tree(
                tree_code=tree_code,
                species_id=self.species_id if species_id is None else species_id,
                area_id=self.area_id if area_id is None else area_id,
                latitude=Decimal("40.712800"),
                longitude=Decimal("-74.006000"),
                date_recorded=date(2026, 1, 15),
                location_source=location_source,
            )
            db.session.add(tree)
            db.session.commit()
            return tree.id

    def test_dashboard_updates_after_tree_create_and_delete(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.metric_value(response, "trees"), 0)
        self.assertEqual(self.metric_value(response, "recent-trees"), 0)
        self.assertIn(b"No tree records yet", response.data)
        self.assertIn(b"Add tree records to see species distribution.", response.data)

        token = self.csrf_token("/trees/new")
        created = self.client.post(
            "/trees/new",
            data={
                "csrf_token": token,
                "species_id": str(self.species_id),
                "area_id": str(self.area_id),
                "location_source": "surveyed",
                "latitude": "40.712800",
                "longitude": "-74.006000",
                "date_recorded": "2026-01-15",
                "description": "Dashboard integration record",
            },
        )
        self.assertEqual(created.status_code, 302)
        tree_id = int(created.headers["Location"].rsplit("/", 1)[1])

        response = self.client.get("/")
        self.assertEqual(self.metric_value(response, "trees"), 1)
        self.assertEqual(self.metric_value(response, "species"), 1)
        self.assertEqual(self.metric_value(response, "areas"), 1)
        self.assertEqual(self.metric_value(response, "recent-trees"), 1)
        self.assertIn(b"TT-", response.data)
        self.assertIn(b"English oak", response.data)
        self.assertIn(b"Central Park", response.data)
        self.assertIn(b"Most represented species", response.data)
        self.assertIn(b"Area-wise summary", response.data)

        charts = self.chart_data(response)
        self.assertEqual(charts["total_trees"], 1)
        self.assertEqual(charts["species"]["counts"], [1])
        self.assertEqual(charts["species"]["percentages"], [100.0])
        self.assertEqual(charts["areas"]["counts"], [1])

        confirmation_url = f"/trees/{tree_id}/delete"
        token = self.csrf_token(confirmation_url)
        deleted = self.client.post(
            confirmation_url,
            data={"csrf_token": token},
        )
        self.assertEqual(deleted.status_code, 302)

        response = self.client.get("/")
        self.assertEqual(self.metric_value(response, "trees"), 0)
        self.assertEqual(self.metric_value(response, "recent-trees"), 0)
        self.assertIn(b"No tree records yet", response.data)
        charts = self.chart_data(response)
        self.assertEqual(charts["total_trees"], 0)
        self.assertEqual(charts["species"]["counts"], [0])
        self.assertEqual(charts["areas"]["counts"], [0])

    def test_empty_database_shows_zero_counts_without_fake_statistics(self):
        with self.app.app_context():
            db.session.delete(db.session.get(Species, self.species_id))
            db.session.delete(db.session.get(Area, self.area_id))
            db.session.commit()

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.metric_value(response, "trees"), 0)
        self.assertEqual(self.metric_value(response, "species"), 0)
        self.assertEqual(self.metric_value(response, "areas"), 0)
        self.assertEqual(self.metric_value(response, "recent-trees"), 0)
        self.assertIn(b"No species have registered trees yet.", response.data)
        self.assertIn(b"No managed areas yet.", response.data)
        self.assertIn(b"No tree records yet", response.data)
        charts = self.chart_data(response)
        self.assertEqual(charts["species"]["labels"], [])
        self.assertEqual(charts["areas"]["labels"], [])

    def test_dashboard_charts_use_grouped_counts_and_population_shares(self):
        with self.app.app_context():
            second_species = Species(
                scientific_name="Acer rubrum",
                common_name="Red maple",
            )
            second_area = Area(code="EAST", name="East Park")
            db.session.add_all([second_species, second_area])
            db.session.commit()
            second_species_id = second_species.id
            second_area_id = second_area.id

        self.add_tree("TT-DASH-001")
        self.add_tree(
            "TT-DASH-002",
            species_id=second_species_id,
            area_id=second_area_id,
        )

        response = self.client.get("/")
        charts = self.chart_data(response)
        self.assertEqual(charts["total_trees"], 2)
        self.assertEqual(charts["species"]["labels"], ["Red maple", "English oak"])
        self.assertEqual(charts["species"]["counts"], [1, 1])
        self.assertEqual(charts["species"]["percentages"], [50.0, 50.0])
        self.assertEqual(charts["areas"]["labels"], ["Central Park", "East Park"])
        self.assertEqual(charts["areas"]["counts"], [1, 1])

    def test_dashboard_requires_administrator_authentication(self):
        response = self.app.test_client().get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")


if __name__ == "__main__":
    unittest.main()
