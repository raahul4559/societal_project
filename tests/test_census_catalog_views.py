import unittest

from app.services.census import load_census
from tests.census_fixture import CensusTestCase


class CensusCatalogViewTests(CensusTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()
        with self.app.app_context():
            load_census(self.write_census())

    def test_species_catalog_includes_census_source_distribution(self):
        response = self.client.get("/species/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Managed species catalog", response.data)
        self.assertIn(b"BBMP census species", response.data)
        self.assertIn(b"3 source labels across 5 records", response.data)
        self.assertIn(b"Mangifera Indica L.", response.data)
        self.assertIn(b"Pongamia Pinnata (L.) Pierre", response.data)

    def test_areas_page_includes_census_ward_distribution(self):
        response = self.client.get("/areas/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Managed areas", response.data)
        self.assertIn(b"BBMP census wards", response.data)
        self.assertIn(b"3 wards across 5 published records", response.data)
        self.assertIn(b"Ward 110", response.data)
        self.assertIn(b"Ward 160", response.data)


if __name__ == "__main__":
    unittest.main()
