import unittest

from sqlalchemy import func, select

from app.extensions import db
from app.models import CensusTree
from app.services.census import CensusFileError, ensure_census_loaded, load_census
from tests.census_fixture import ROWS, CensusTestCase


class CensusLoaderTests(CensusTestCase):
    def count(self):
        return db.session.scalar(select(func.count(CensusTree.id)))

    def test_load_inserts_every_row(self):
        path = self.write_census()

        with self.app.app_context():
            self.assertEqual(load_census(path), 5)

            tree = db.session.get(CensusTree, 3)
            self.assertEqual(tree.source_tree_id, "GN003")
            self.assertEqual(tree.ward, "9")
            self.assertIsNone(tree.status)
            self.assertEqual((tree.latitude, tree.longitude), (12.914, 77.52))
            self.assertEqual(db.session.get(CensusTree, 4).status, 0)

    def test_second_load_adds_nothing(self):
        path = self.write_census()

        with self.app.app_context():
            load_census(path)

            self.assertEqual(load_census(path), 0)
            self.assertEqual(self.count(), 5)

    def test_force_reloads(self):
        path = self.write_census()
        smaller = self.write_census(ROWS[:2], name="smaller.csv.gz")

        with self.app.app_context():
            load_census(path)

            self.assertEqual(load_census(smaller, force=True), 2)
            self.assertEqual(self.count(), 2)

    def test_missing_file_raises_census_file_error(self):
        with self.app.app_context():
            with self.assertRaises(CensusFileError):
                load_census(self.directory / "absent.csv.gz")

    def test_bad_row_rolls_back_everything(self):
        path = self.write_census((*ROWS, "6,GN006,Others,160,1,x,77.7"))

        with self.app.app_context():
            with self.assertRaises(CensusFileError):
                load_census(path)

            self.assertEqual(self.count(), 0)

    def test_damaged_gzip_leaves_table_empty(self):
        path = self.write_census()
        path.write_bytes(path.read_bytes()[:-12])

        with self.app.app_context():
            with self.assertRaises(CensusFileError):
                load_census(path)

            self.assertEqual(self.count(), 0)

    def test_failed_reload_keeps_the_existing_rows(self):
        path = self.write_census()
        bad = self.write_census(("6,GN006,Others,160,1,x,77.7",), name="bad.csv.gz")

        with self.app.app_context():
            load_census(path)
            with self.assertRaises(CensusFileError):
                load_census(bad, force=True)

            self.assertEqual(self.count(), 5)

    def test_ensure_loaded_survives_missing_file(self):
        with self.assertLogs(self.app.logger, level="WARNING"):
            ensure_census_loaded(self.app, self.directory / "absent.csv.gz")

    def test_ensure_loaded_survives_missing_table(self):
        path = self.write_census()
        with self.app.app_context():
            CensusTree.__table__.drop(db.engine)

        with self.assertLogs(self.app.logger, level="WARNING") as logs:
            ensure_census_loaded(self.app, path)

        self.assertIn("db upgrade", logs.output[0])

    def test_ensure_loaded_fills_an_empty_table_once(self):
        path = self.write_census()

        ensure_census_loaded(self.app, path)
        ensure_census_loaded(self.app, path)

        with self.app.app_context():
            self.assertEqual(self.count(), 5)

    def test_load_census_command(self):
        result = self.app.test_cli_runner().invoke(
            args=["load-census", "--path", str(self.write_census())]
        )

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("5 census trees loaded", result.output)


if __name__ == "__main__":
    unittest.main()
