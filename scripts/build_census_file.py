"""Turn the BBMP tree census GeoJSON into the compressed CSV kept in the repo.

Usage: python scripts/build_census_file.py SOURCE.geojson OUTPUT.csv.gz
"""

import csv
import gzip
import io
import json
import sys
from pathlib import Path


HEADER = (
    "object_id",
    "source_tree_id",
    "species_name",
    "ward",
    "status",
    "latitude",
    "longitude",
)
# Rows with this tree ID prefix are the publisher's load-test entries.
TEST_PREFIX = "loadtesting"


def build(source: Path, output: Path) -> tuple[int, int]:
    """Write the census CSV and return (rows written, test rows dropped)."""
    with Path(source).open("rb") as handle:
        features = json.load(handle)["features"]

    written = dropped = 0
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as raw:
        # A fixed name and timestamp make rebuilds byte-identical.
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as packed:
            with io.TextIOWrapper(packed, encoding="utf-8", newline="") as text:
                writer = csv.writer(text, lineterminator="\n")
                writer.writerow(HEADER)
                for feature in features:
                    properties = feature["properties"]
                    tree_id = properties["KGISTreeID"]
                    if tree_id.lower().startswith(TEST_PREFIX):
                        dropped += 1
                        continue
                    longitude, latitude = feature["geometry"]["coordinates"]
                    status = properties.get("Status")
                    writer.writerow(
                        (
                            properties["OBJECTID"],
                            tree_id,
                            properties["TreeName"],
                            properties["WardNumber"],
                            "" if status is None else status,
                            f"{latitude:.6f}",
                            f"{longitude:.6f}",
                        )
                    )
                    written += 1
    return written, dropped


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    written, dropped = build(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"{written} written, {dropped} dropped")
