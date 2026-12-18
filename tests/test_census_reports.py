import csv
import io
import unittest

from app.services.census import load_census
from tests.census_fixture import CensusTestCase


class CensusReportTests(CensusTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def test_census_report_shows_source_totals_species_wards_and_records(self):
        with self.app.app_context():
            load_census(self.write_census())

        reports_home = self.client.get("/reports/")
        self.assertIn(b"data-census-report-summary", reports_home.data)
        self.assertIn(b"5 source records across", reports_home.data)
        self.assertIn(b"3 wards", reports_home.data)
        self.assertIn(b"3", reports_home.data)
        self.assertIn(b"Census tree records", reports_home.data)
        self.assertIn(b"Census species labels", reports_home.data)

        response = self.client.get("/reports/census")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"BBMP census statistics", response.data)
        self.assertIn(b"5 matching records", response.data)
        self.assertIn(b"2", response.data)
        self.assertIn(b"Mangifera Indica L.", response.data)
        self.assertIn(b"Ward 110", response.data)
        self.assertIn(b"GN001", response.data)
        self.assertIn(b"/reports/census/export.csv", response.data)
        self.assertIn(b"Managed inventory report", response.data)

    def test_species_and_ward_filters_apply_to_census_report_statistics(self):
        with self.app.app_context():
            load_census(self.write_census())

        response = self.client.get(
            "/reports/census",
            query_string={"species": "Pongamia Pinnata (L.) Pierre", "ward": "9"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"2 matching records", response.data)
        self.assertIn(b"1 species labels", response.data)
        self.assertIn(b"1 wards", response.data)
        self.assertIn(b"GN003", response.data)
        self.assertNotIn(b"GN001", response.data)

    def test_census_report_rejects_unknown_filters_and_invalid_pages(self):
        with self.app.app_context():
            load_census(self.write_census())

        cases = (
            {"species": "missing"},
            {"ward": "missing"},
            {"page": "invalid"},
            {"page": "0"},
        )
        for query in cases:
            with self.subTest(query=query):
                self.assertEqual(
                    self.client.get("/reports/census", query_string=query).status_code,
                    400,
                )

    def test_census_csv_exports_filtered_source_rows_and_protects_spreadsheet_text(self):
        with self.app.app_context():
            load_census(
                self.write_census(
                    ("7,GN007,=1+1,9,1,12.9,77.5",),
                    name="spreadsheet.csv.gz",
                )
            )

        response = self.client.get(
            "/reports/census/export.csv",
            query_string={"ward": "9"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.mimetype.startswith("text/csv"))
        content = response.get_data(as_text=True).lstrip("\ufeff")
        rows = list(csv.DictReader(io.StringIO(content)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Source record ID"], "7")
        self.assertEqual(rows[0]["Species label"], "'=1+1")
        self.assertEqual(rows[0]["Ward"], "9")

    def test_census_reports_require_administrator_authentication(self):
        anonymous = self.app.test_client()

        self.assertEqual(anonymous.get("/reports/census").status_code, 302)
        self.assertEqual(anonymous.get("/reports/census/export.csv").status_code, 302)


if __name__ == "__main__":
    unittest.main()
