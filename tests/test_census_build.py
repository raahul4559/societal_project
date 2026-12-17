import csv
import gzip
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_census_file import build


HEADER = [
    "object_id",
    "source_tree_id",
    "species_name",
    "ward",
    "status",
    "latitude",
    "longitude",
]


def _feature(object_id, tree_id, status, longitude, latitude):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
        "properties": {
            "OBJECTID": object_id,
            "KGISTreeID": tree_id,
            "TreeName": "Mangifera Indica L.",
            "WardNumber": "110",
            "Status": status,
        },
    }


class CensusBuildTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.source = self.directory / "source.geojson"
        self.source.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        _feature(9, "GN001", 1, 77.587892, 12.9650589),
                        _feature(10, "loadtesting1GN002", 1, 77.5, 12.9),
                        _feature(11, "GN003", None, 77.52, 12.91),
                    ],
                }
            ),
            encoding="utf-8",
        )

    def test_build_drops_load_test_rows_and_keeps_fields(self):
        output = self.directory / "census.csv.gz"

        self.assertEqual(build(self.source, output), (2, 1))

        text = gzip.decompress(output.read_bytes()).decode("utf-8")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(rows[0], HEADER)
        self.assertEqual(
            rows[1],
            [
                "9",
                "GN001",
                "Mangifera Indica L.",
                "110",
                "1",
                "12.965059",
                "77.587892",
            ],
        )
        self.assertEqual(rows[2][4], "")

    def test_build_is_reproducible(self):
        first = self.directory / "first.csv.gz"
        second = self.directory / "second.csv.gz"

        build(self.source, first)
        build(self.source, second)

        self.assertEqual(first.read_bytes(), second.read_bytes())


if __name__ == "__main__":
    unittest.main()
