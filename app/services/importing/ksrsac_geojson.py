import hashlib
import json
from pathlib import Path
from typing import Iterator

from app.services.importing.contracts import NormalizedTreeRecord, SourceInspection


_BUFFER_SIZE = 1024 * 1024
_SOURCE_CRS = "OGC:CRS84"


class _JsonStream:
    def __init__(self, path):
        self._file = Path(path).open(encoding="utf-8")
        self._decoder = json.JSONDecoder()
        self._buffer = self._file.read(_BUFFER_SIZE)
        self._position = 0
        self._eof = not self._buffer

    def close(self):
        self._file.close()

    def _refill(self):
        chunk = self._file.read(_BUFFER_SIZE)
        self._buffer = self._buffer[self._position :] + chunk
        self._position = 0
        self._eof = not chunk

    def skip_whitespace(self):
        while True:
            while self._position < len(self._buffer) and self._buffer[
                self._position
            ].isspace():
                self._position += 1
            if self._position < len(self._buffer) or self._eof:
                return
            self._refill()

    def peek(self):
        self.skip_whitespace()
        if self._position == len(self._buffer):
            return ""
        return self._buffer[self._position]

    def consume(self, expected):
        actual = self.peek()
        if actual != expected:
            raise ValueError(f"Expected '{expected}' in GeoJSON, found '{actual}'.")
        self._position += 1

    def read_value(self):
        self.skip_whitespace()
        while True:
            try:
                value, end = self._decoder.raw_decode(self._buffer, self._position)
            except json.JSONDecodeError as error:
                truncated = error.msg.startswith("Unterminated") or (
                    error.pos >= len(self._buffer) - 2
                )
                if self._eof or not truncated:
                    raise ValueError("Invalid JSON in GeoJSON source.") from error
                self._refill()
                continue
            self._position = end
            return value

    def finish(self):
        if self.peek():
            raise ValueError("Unexpected content after the GeoJSON object.")


def _iter_geojson_features(path):
    stream = _JsonStream(path)
    try:
        stream.consume("{")
        saw_collection_type = False
        saw_features = False
        first_member = True

        while True:
            if stream.peek() == "}":
                break
            if not first_member:
                stream.consume(",")
                if stream.peek() == "}":
                    raise ValueError("Trailing comma in GeoJSON object.")
            first_member = False
            key = stream.read_value()
            if not isinstance(key, str):
                raise ValueError("GeoJSON object keys must be strings.")
            stream.consume(":")

            if key == "type":
                if stream.read_value() != "FeatureCollection":
                    raise ValueError("GeoJSON root must be a FeatureCollection.")
                saw_collection_type = True
            elif key == "features":
                stream.consume("[")
                first_feature = True
                while True:
                    if stream.peek() == "]":
                        break
                    if not first_feature:
                        stream.consume(",")
                        if stream.peek() == "]":
                            raise ValueError("Trailing comma in GeoJSON features.")
                    first_feature = False
                    yield stream.read_value()
                stream.consume("]")
                saw_features = True
            elif key == "crs":
                crs = stream.read_value()
                if crs is not None:
                    raise ValueError(
                        "Explicit GeoJSON CRS metadata is unsupported; "
                        "coordinates must use the GeoJSON longitude/latitude default."
                    )
            else:
                stream.read_value()

        stream.consume("}")
        stream.finish()
        if not saw_collection_type or not saw_features:
            raise ValueError("GeoJSON must contain a FeatureCollection features array.")
    finally:
        stream.close()


def _file_fingerprint(path):
    digest = hashlib.sha256()
    size = 0
    with Path(path).open("rb") as source_file:
        while chunk := source_file.read(_BUFFER_SIZE):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


class KSRSACGeoJSONFileAdapter:
    source_key = "ksrsac_bbmp"
    parser_version = "ksrsac-geojson/1"
    adapter_version = "ksrsac-bbmp/1"

    def inspect_file(self, path):
        path = Path(path)
        if not path.is_file():
            raise ValueError("The KSRSAC GeoJSON source file is unavailable.")

        initial_fingerprint = _file_fingerprint(path)
        record_count = 0
        fields = set()
        geometry_types = set()
        for feature in _iter_geojson_features(path):
            if not isinstance(feature, dict) or feature.get("type") != "Feature":
                raise ValueError(
                    f"GeoJSON feature {record_count + 1} is not a Feature object."
                )
            record_count += 1
            properties = feature.get("properties")
            if properties is None:
                properties = {}
            if not isinstance(properties, dict):
                raise ValueError(
                    f"GeoJSON feature {record_count} properties must be an object."
                )
            fields.update(properties)
            geometry = feature.get("geometry")
            geometry_types.add(
                geometry.get("type") if isinstance(geometry, dict) else "null"
            )

        final_fingerprint = _file_fingerprint(path)
        if final_fingerprint != initial_fingerprint:
            raise ValueError("The GeoJSON source changed during inspection.")

        notes = [
            "GeoJSON default coordinate order is longitude, latitude (OGC:CRS84).",
            "TreeTrack does not infer a census date or normalize species/status values.",
        ]
        if geometry_types != {"Point"}:
            notes.append(
                "The source contains non-Point or missing geometries; those rows "
                "cannot be normalized by this adapter."
            )

        return SourceInspection(
            source_key=self.source_key,
            snapshot_key=initial_fingerprint[0],
            format_name="GeoJSON",
            record_count=record_count,
            fields=tuple(sorted(fields)),
            source_crs=_SOURCE_CRS,
            notes=tuple(notes),
        )

    def iter_records(
        self, path, inspection
    ) -> Iterator[NormalizedTreeRecord]:
        if inspection.source_key != self.source_key:
            raise ValueError("Inspection belongs to a different data source.")
        if not inspection.snapshot_key:
            raise ValueError("A fingerprinted inspection is required.")
        if _file_fingerprint(path)[0] != inspection.snapshot_key:
            raise ValueError("The GeoJSON file changed after inspection.")

        for row_number, feature in enumerate(_iter_geojson_features(path), start=1):
            if not isinstance(feature, dict) or feature.get("type") != "Feature":
                raise ValueError(f"GeoJSON feature {row_number} is not a Feature.")
            properties = feature.get("properties")
            if properties is None:
                properties = {}
            geometry = feature.get("geometry")
            if not isinstance(properties, dict):
                raise ValueError(
                    f"GeoJSON feature {row_number} properties must be an object."
                )
            if not isinstance(geometry, dict) or geometry.get("type") != "Point":
                raise ValueError(
                    f"GeoJSON feature {row_number} must have Point geometry."
                )
            coordinates = geometry.get("coordinates")
            if (
                not isinstance(coordinates, list)
                or len(coordinates) < 2
                or isinstance(coordinates[0], bool)
                or isinstance(coordinates[1], bool)
                or not isinstance(coordinates[0], (int, float))
                or not isinstance(coordinates[1], (int, float))
            ):
                raise ValueError(
                    f"GeoJSON feature {row_number} has invalid coordinates."
                )

            object_id = properties.get("OBJECTID")
            if object_id is None or isinstance(object_id, bool):
                raise ValueError(
                    f"GeoJSON feature {row_number} is missing its OBJECTID row key."
                )
            source_record_key = str(object_id).strip()
            if not source_record_key:
                raise ValueError(
                    f"GeoJSON feature {row_number} has a blank OBJECTID row key."
                )

            tree_id = properties.get("KGISTreeID")
            status = properties.get("Status")
            yield NormalizedTreeRecord(
                source_record_key=source_record_key,
                source_tree_id=str(tree_id) if tree_id is not None else None,
                original_species_name=(
                    str(properties["TreeName"])
                    if properties.get("TreeName") is not None
                    else None
                ),
                source_area_code=(
                    str(properties["WardNumber"])
                    if properties.get("WardNumber") is not None
                    else None
                ),
                latitude=coordinates[1],
                longitude=coordinates[0],
                source_crs=_SOURCE_CRS,
                source_geometry=geometry,
                source_status=str(status) if status is not None else None,
                source_attributes=properties,
            )
