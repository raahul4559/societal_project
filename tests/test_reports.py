import csv
import io
import re
import secrets
import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Admin, Area, Species, Tree


class ReportsTestConfig:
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


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(ReportsTestConfig)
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
            admin = Admin(id=1, username="reports-admin", display_name="Reports Admin")
            admin.set_password(self.password)
            self.oak = Species(
                scientific_name="Quercus robur",
                common_name="English oak",
            )
            self.maple = Species(
                scientific_name="Acer campestre",
                common_name="Field maple",
            )
            self.north = Area(code="NORTH", name="North Park")
            self.south = Area(code="SOUTH", name="South Park")
            db.session.add_all([admin, self.oak, self.maple, self.north, self.south])
            db.session.commit()
            self.oak_id = self.oak.id
            self.maple_id = self.maple.id
            self.north_id = self.north.id
            self.south_id = self.south.id
        self.sign_in()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def csrf_token(self):
        response = self.client.get("/login")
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
                "csrf_token": self.csrf_token(),
                "username": "reports-admin",
                "password": self.password,
            },
        )
        self.assertEqual(response.status_code, 302)

    def add_tree(
        self,
        tree_code,
        *,
        species_id=None,
        area_id=None,
        date_recorded=date(2026, 2, 10),
        description=None,
    ):
        with self.app.app_context():
            tree = Tree(
                tree_code=tree_code,
                species_id=self.oak_id if species_id is None else species_id,
                area_id=self.north_id if area_id is None else area_id,
                latitude=Decimal("40.712800"),
                longitude=Decimal("-74.006000"),
                date_recorded=date_recorded,
                description=description,
            )
            db.session.add(tree)
            db.session.commit()
            return tree.id

    def csv_rows(self, response):
        content = response.get_data(as_text=True).lstrip("\ufeff")
        return list(csv.DictReader(io.StringIO(content)))

    def test_search_supports_tree_id_both_species_names_and_area(self):
        self.add_tree(
            "TT-REPORT-001",
            date_recorded=date(2026, 1, 15),
        )
        self.add_tree(
            "TT-REPORT-002",
            species_id=self.maple_id,
            area_id=self.south_id,
            date_recorded=date(2026, 2, 10),
        )
        self.add_tree(
            "TT-REPORT-003",
            area_id=self.south_id,
            date_recorded=date(2026, 2, 20),
        )

        expectations = {
            "TT-REPORT-001": ("TT-REPORT-001", "TT-REPORT-002"),
            "English oak": ("TT-REPORT-001", "TT-REPORT-002"),
            "Quercus robur": ("TT-REPORT-001", "TT-REPORT-002"),
            "South Park": ("TT-REPORT-002", "TT-REPORT-001"),
        }
        for search, (included, excluded) in expectations.items():
            with self.subTest(search=search):
                response = self.client.get("/reports/", query_string={"q": search})
                self.assertEqual(response.status_code, 200)
                self.assertIn(included.encode(), response.data)
                self.assertNotIn(excluded.encode(), response.data)

        literal_wildcard = self.client.get("/reports/", query_string={"q": "%"})
        self.assertIn(b"No trees match these filters", literal_wildcard.data)
        injection_like = self.client.get(
            "/reports/",
            query_string={"q": "' OR 1=1 --"},
        )
        self.assertIn(b"No trees match these filters", injection_like.data)

        combined = self.client.get(
            "/reports/",
            query_string={
                "q": "South Park",
                "species_id": self.maple_id,
                "area_id": self.south_id,
                "date_from": "2026-02-01",
                "date_to": "2026-02-19",
            },
        )
        self.assertEqual(combined.status_code, 200)
        self.assertIn(b"TT-REPORT-002", combined.data)
        self.assertNotIn(b"TT-REPORT-003", combined.data)

    def test_population_summary_and_csv_export_use_filtered_database_records(self):
        self.add_tree(
            "TT-REPORT-001",
            description="Canopy, maintenance notes",
        )
        self.add_tree("TT-REPORT-002")
        self.add_tree(
            "TT-REPORT-003",
            species_id=self.maple_id,
            area_id=self.south_id,
            description=" =HYPERLINK(\"https://example.invalid\",\"open\")",
        )

        report = self.client.get("/reports/")
        self.assertEqual(report.status_code, 200)
        self.assertIn(b"Managed tree count", report.data)
        self.assertIn(b"3 matching records", report.data)
        self.assertIn(b"66.7%", report.data)
        self.assertIn(b"33.3%", report.data)

        exported = self.client.get(
            "/reports/export.csv",
            query_string={"species_id": self.oak_id},
        )
        self.assertEqual(exported.status_code, 200)
        self.assertTrue(exported.mimetype.startswith("text/csv"))
        self.assertIn("attachment;", exported.headers["Content-Disposition"])
        rows = self.csv_rows(exported)
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            list(rows[0]),
            [
                "Tree ID",
                "Species common name",
                "Species scientific name",
                "Area code",
                "Area name",
                "Latitude",
                "Longitude",
                "Date recorded",
                "Planted on",
                "Description",
                "Inventory status",
                "Location source",
                "Created at",
                "Updated at",
            ],
        )
        self.assertEqual(
            {row["Tree ID"] for row in rows},
            {"TT-REPORT-001", "TT-REPORT-002"},
        )
        self.assertEqual(rows[0]["Description"], "Canopy, maintenance notes")
        self.assertTrue(all(row["Species scientific name"] == "Quercus robur" for row in rows))
        unsafe_text_export = self.client.get(
            "/reports/export.csv",
            query_string={"species_id": self.maple_id},
        )
        unsafe_text = self.csv_rows(unsafe_text_export)[0]["Description"]
        self.assertTrue(unsafe_text.startswith("' =HYPERLINK("))

    def test_empty_results_and_pagination(self):
        empty = self.client.get("/reports/?q=missing-record")
        self.assertEqual(empty.status_code, 200)
        self.assertIn(b"No trees match these filters", empty.data)

        empty_csv = self.client.get("/reports/export.csv?q=missing-record")
        self.assertEqual(self.csv_rows(empty_csv), [])
        self.assertIn("Tree ID", empty_csv.get_data(as_text=True))

        for index in range(25):
            self.add_tree(f"TT-PAGE-{index:03d}")
        first_page = self.client.get("/reports/")
        self.assertIn(b"Page 1 of 2", first_page.data)
        self.assertEqual(first_page.data.count(b'class="tree-code-link"'), 20)
        second_page = self.client.get("/reports/?page=2")
        self.assertIn(b"Page 2 of 2", second_page.data)
        self.assertEqual(second_page.data.count(b'class="tree-code-link"'), 5)
        full_export = self.client.get("/reports/export.csv?page=2")
        self.assertEqual(len(self.csv_rows(full_export)), 25)

    def test_filter_parameters_are_validated_and_reports_are_protected(self):
        for query in (
            {"species_id": "invalid"},
            {"area_id": "0"},
            {"date_from": "2026-02-30"},
            {"date_from": "2026-03-01", "date_to": "2026-02-01"},
            {"page": "0"},
            {"q": "x" * 161},
        ):
            with self.subTest(query=query):
                self.assertEqual(
                    self.client.get("/reports/", query_string=query).status_code,
                    400,
                )

        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/reports/").status_code, 302)
        self.assertEqual(anonymous.get("/reports/export.csv").status_code, 302)


if __name__ == "__main__":
    unittest.main()
