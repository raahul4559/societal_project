import unittest

from app.services.census import get_census_summary, load_census
from app.services.dashboard_analytics import get_dashboard_data
from tests.census_fixture import CensusTestCase


class CensusDashboardTests(CensusTestCase):
    def test_summary_counts_the_census(self):
        with self.app.app_context():
            load_census(self.write_census())

            summary = get_census_summary()

        self.assertEqual(summary["total"], 5)
        self.assertEqual(summary["ward_count"], 3)
        self.assertEqual(summary["others"], 1)
        self.assertEqual(
            summary["top_species"],
            [("Mangifera Indica L.", 2), ("Pongamia Pinnata (L.) Pierre", 2)],
        )

    def test_empty_census_has_no_summary_and_no_card(self):
        self.sign_in()

        with self.app.app_context():
            self.assertIsNone(get_census_summary())
        page = self.client.get("/").get_data(as_text=True)

        self.assertNotIn("data-census-summary", page)

    def test_card_appears_once_the_census_is_loaded(self):
        self.sign_in()
        self.client.get("/")
        with self.app.app_context():
            load_census(self.write_census())

        page = self.client.get("/").get_data(as_text=True)

        self.assertIn("data-census-summary", page)
        self.assertIn("Mangifera Indica L.", page)

    def test_reload_refreshes_the_summary(self):
        path = self.write_census()
        with self.app.app_context():
            load_census(path)
            get_census_summary()

            load_census(self.write_census(("7,GN007,Others,1,1,12.9,77.5",)), force=True)

            self.assertEqual(get_census_summary()["total"], 1)

    def test_inventory_totals_ignore_census_rows(self):
        with self.app.app_context():
            load_census(self.write_census())

            stats = get_dashboard_data()["dashboard_stats"]

        self.assertEqual(stats["total_trees"], 0)
        self.assertEqual(stats["total_species"], 0)


if __name__ == "__main__":
    unittest.main()
