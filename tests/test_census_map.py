import unittest
from unittest.mock import patch

from sqlalchemy import event

from app.extensions import db
from app.models import CensusTree
from app.services.census import census_filter_options, load_census
from tests.census_fixture import CensusTestCase


CITY = {"west": 77.4, "south": 12.8, "east": 77.8, "north": 13.2, "zoom": 11}
# The two neighbouring trees only.
CLOSE = {"west": 77.586, "south": 12.964, "east": 77.588, "north": 12.966, "zoom": 17}


class CensusMapTests(CensusTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def load(self):
        with self.app.app_context():
            load_census(self.write_census())

    def get(self, params):
        return self.client.get("/map/census", query_string=params)

    def test_zoomed_out_view_returns_clusters_that_add_up(self):
        self.load()

        data = self.get(CITY).get_json()

        self.assertEqual(data["mode"], "clusters")
        self.assertEqual(data["total"], 5)
        self.assertEqual(sum(item["count"] for item in data["items"]), 5)
        self.assertLess(len(data["items"]), 5)

    def test_close_view_returns_single_trees_inside_the_bounds(self):
        self.load()

        data = self.get(CLOSE).get_json()

        self.assertEqual(data["mode"], "points")
        self.assertEqual(data["total"], 2)
        self.assertEqual([item["id"] for item in data["items"]], [1, 2])
        self.assertEqual(
            data["items"][0],
            {
                "id": 1,
                "tree_id": "GN001",
                "species_name": "Mangifera Indica L.",
                "ward": "110",
                "status": 1,
                "latitude": 12.965,
                "longitude": 77.587,
            },
        )

    def test_close_view_over_the_cap_returns_clusters(self):
        self.load()

        with patch("app.services.census.POINT_LIMIT", 1):
            data = self.get(CLOSE).get_json()

        self.assertEqual(data["mode"], "clusters")
        self.assertEqual(data["total"], 2)

    def test_species_and_ward_filters(self):
        self.load()

        by_species = self.get({**CITY, "species": "Pongamia Pinnata (L.) Pierre"})
        by_ward = self.get({**CITY, "ward": "110"})

        self.assertEqual(by_species.get_json()["total"], 2)
        self.assertEqual(by_ward.get_json()["total"], 2)

    def test_filter_options_sort_wards_as_numbers(self):
        self.load()

        with self.app.app_context():
            species, wards = census_filter_options()

        self.assertEqual(wards, ["9", "110", "160"])
        self.assertEqual(
            species,
            ["Mangifera Indica L.", "Others", "Pongamia Pinnata (L.) Pierre"],
        )

    def test_bad_requests_are_rejected(self):
        missing = {key: value for key, value in CITY.items() if key != "west"}
        cases = [
            missing,
            {**CITY, "west": "nan"},
            {**CITY, "north": "inf"},
            {**CITY, "east": "abc"},
            {**CITY, "west": -200},
            {**CITY, "south": 13.3},
            {**CITY, "west": 77.9},
            {**CITY, "zoom": 25},
            {**CITY, "zoom": "1.5"},
        ]
        for params in cases:
            with self.subTest(params=params):
                response = self.get(params)

                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())

    def test_whole_world_view_is_answered(self):
        self.load()

        data = self.get(
            {"west": -180, "south": -90, "east": 180, "north": 90, "zoom": 0}
        ).get_json()

        self.assertEqual(data["total"], 5)
        self.assertEqual(len(data["items"]), 1)

    def test_wide_bounds_at_close_zoom_stay_bounded(self):
        self.load()
        world = {"west": -180, "south": -90, "east": 180, "north": 90, "zoom": 19}

        with patch("app.services.census.POINT_LIMIT", 1):
            data = self.get(world).get_json()

        self.assertEqual(data["total"], 5)
        self.assertEqual(len(data["items"]), 1)

    def test_zoomed_out_view_reads_the_census_once(self):
        self.load()
        statements = []

        def record(_connection, _cursor, statement, *_rest):
            if "census_trees" in statement:
                statements.append(statement)

        with self.app.app_context():
            engine = db.engine
        event.listen(engine, "before_cursor_execute", record)
        self.addCleanup(event.remove, engine, "before_cursor_execute", record)

        self.assertEqual(self.get(CITY).get_json()["total"], 5)

        self.assertEqual(len(statements), 1, statements)

    def test_pages_work_before_the_census_migration(self):
        with self.app.app_context():
            CensusTree.__table__.drop(db.engine)

        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/map/").status_code, 200)

    def test_census_requires_sign_in(self):
        response = self.app.test_client().get("/map/census", query_string=CITY)

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.location)

    def test_map_page_offers_the_census_only_when_loaded(self):
        empty = self.client.get("/map/").get_data(as_text=True)
        self.load()
        loaded = self.client.get("/map/").get_data(as_text=True)

        self.assertNotIn("data-census-toggle", empty)
        self.assertNotIn("census-map.js", empty)
        self.assertIn("data-census-toggle", loaded)
        self.assertIn("census-map.js", loaded)
        self.assertIn("Pongamia Pinnata (L.) Pierre", loaded)


if __name__ == "__main__":
    unittest.main()
