import json
import tempfile
import unittest
from pathlib import Path

from app.services.importing.ksrsac_geojson import KSRSACGeoJSONFileAdapter


class KSRSACGeoJSONAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "trees.geojson"
        self.adapter = KSRSACGeoJSONFileAdapter()

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_features(self, features, **metadata):
        self.path.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    **metadata,
                    "features": features,
                }
            ),
            encoding="utf-8",
        )

    def test_inspection_and_normalization_preserve_source_values(self):
        self.write_features(
            [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [77.587892, 12.9650589],
                    },
                    "properties": {
                        "OBJECTID": 9,
                        "KGISTreeID": "GN8030UG7XPI001",
                        "TreeName": "Mangifera Indica L.",
                        "WardNumber": "110",
                        "Status": 1,
                    },
                }
            ]
        )

        inspection = self.adapter.inspect_file(self.path)
        record = next(self.adapter.iter_records(self.path, inspection))

        self.assertEqual(inspection.source_key, "ksrsac_bbmp")
        self.assertEqual(inspection.format_name, "GeoJSON")
        self.assertEqual(inspection.record_count, 1)
        self.assertIn("OBJECTID", inspection.fields)
        self.assertEqual(record.source_record_key, "9")
        self.assertEqual(record.source_tree_id, "GN8030UG7XPI001")
        self.assertEqual(record.original_species_name, "Mangifera Indica L.")
        self.assertEqual(record.source_area_code, "110")
        self.assertEqual(record.source_status, "1")
        self.assertEqual(str(record.latitude), "12.9650589")
        self.assertEqual(str(record.longitude), "77.587892")
        self.assertEqual(record.source_crs, "OGC:CRS84")
        self.assertEqual(record.census_date, None)
        self.assertEqual(record.source_attributes["OBJECTID"], 9)

    def test_missing_tree_id_is_preserved_as_absent_but_objectid_is_required(self):
        self.write_features(
            [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [77.5, 12.9]},
                    "properties": {
                        "OBJECTID": 10,
                        "KGISTreeID": "You are outside of the registered Ward",
                    },
                }
            ]
        )
        inspection = self.adapter.inspect_file(self.path)
        record = next(self.adapter.iter_records(self.path, inspection))
        self.assertEqual(
            record.source_tree_id,
            "You are outside of the registered Ward",
        )
        self.assertEqual(record.source_record_key, "10")

        self.write_features(
            [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [77.5, 12.9]},
                    "properties": {},
                }
            ]
        )
        inspection = self.adapter.inspect_file(self.path)
        with self.assertRaisesRegex(ValueError, "OBJECTID"):
            next(self.adapter.iter_records(self.path, inspection))

    def test_explicit_crs_and_non_point_geometry_fail_closed(self):
        self.write_features([], crs={"type": "name", "properties": {"name": "EPSG:3857"}})
        with self.assertRaisesRegex(ValueError, "Explicit GeoJSON CRS"):
            self.adapter.inspect_file(self.path)

        self.write_features(
            [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[77.5, 12.9], [77.6, 13.0]],
                    },
                    "properties": {"OBJECTID": 11},
                }
            ]
        )
        inspection = self.adapter.inspect_file(self.path)
        with self.assertRaisesRegex(ValueError, "Point geometry"):
            next(self.adapter.iter_records(self.path, inspection))

    def test_inspection_fingerprint_prevents_changed_file_normalization(self):
        self.write_features([])
        inspection = self.adapter.inspect_file(self.path)
        self.path.write_text(
            json.dumps({"type": "FeatureCollection", "features": []}) + " ",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "changed after inspection"):
            next(self.adapter.iter_records(self.path, inspection))

    def test_inspection_handles_strings_spanning_read_buffer_boundaries(self):
        self.write_features(
            [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [77.5, 12.9]},
                    "properties": {
                        "OBJECTID": 12,
                        "unmapped": "x" * (1024 * 1024 + 128),
                    },
                }
            ]
        )

        inspection = self.adapter.inspect_file(self.path)

        self.assertEqual(inspection.record_count, 1)
        self.assertIn("unmapped", inspection.fields)


if __name__ == "__main__":
    unittest.main()
