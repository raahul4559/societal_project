import unittest

from app.services.census import load_census
from tests.census_fixture import CensusTestCase


class CensusInventoryTests(CensusTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def test_inventory_shows_census_separately_from_managed_trees(self):
        with self.app.app_context():
            load_census(self.write_census())

        managed = self.client.get("/trees/")
        self.assertEqual(managed.status_code, 200)
        self.assertIn(b"BBMP tree census, July 2026", managed.data)
        self.assertIn(b"5 published source records across", managed.data)
        self.assertIn(b"/trees/census", managed.data)
        self.assertIn(b"BBMP census", managed.data)
        self.assertIn(b"Showing 5 of 5 published source records", managed.data)
        self.assertIn(b"GN001", managed.data)
        self.assertIn(b"0 records", managed.data)

        census = self.client.get("/trees/census")
        self.assertEqual(census.status_code, 200)
        self.assertIn(b"5 records", census.data)
        self.assertIn(b"Published census records", census.data)
        self.assertIn(b"GN001", census.data)
        self.assertIn(b"Mangifera Indica L.", census.data)
        self.assertIn(b"Complaint raised", census.data)
        self.assertIn(b"Not recorded", census.data)
        self.assertIn(b"statistics and reports", census.data)
        self.assertNotIn(b"Edit tree", census.data)

    def test_species_and_ward_filters_apply_to_census_records(self):
        with self.app.app_context():
            load_census(self.write_census())

        ward = self.client.get("/trees/census?ward=9")
        self.assertEqual(ward.status_code, 200)
        self.assertIn(b"2 records", ward.data)
        self.assertIn(b"GN003", ward.data)
        self.assertIn(b"GN004", ward.data)
        self.assertNotIn(b"GN001", ward.data)

        species = self.client.get(
            "/trees/census?species=Pongamia+Pinnata+(L.)+Pierre"
        )
        self.assertEqual(species.status_code, 200)
        self.assertIn(b"2 records", species.data)
        self.assertIn(b"GN003", species.data)
        self.assertNotIn(b"GN001", species.data)

    def test_census_inventory_rejects_invalid_filters_and_page(self):
        with self.app.app_context():
            load_census(self.write_census())

        self.assertEqual(
            self.client.get("/trees/census?ward=missing").status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/trees/census?species=missing").status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/trees/census?page=invalid").status_code,
            400,
        )

    def test_bbmp_census_is_available_in_global_navigation(self):
        with self.app.app_context():
            load_census(self.write_census())

        for path in ("/", "/trees/", "/map/", "/reports/", "/settings"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b'href="/trees/census"', response.data)
                self.assertIn(b"BBMP Census", response.data)

    def test_census_inventory_requires_sign_in(self):
        response = self.app.test_client().get("/trees/census")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.location)


if __name__ == "__main__":
    unittest.main()
