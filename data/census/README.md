# BBMP tree census, July 2026

`bbmp_trees_2026_07.csv.gz` holds 701,016 census trees. `python run.py` loads it into the database on first start.

## Source and license

- Built from `bbmp_tree_census_july_2026.geojson`, identified as the BBMP Tree Census of July 2026 from [OpenCity](https://data.opencity.in/dataset/bengaluru-tree-census-data).
- The license is reported to be "Other (Public Domain)" but is **not confirmed**: this comes from second-hand sources. An older OpenCity post states non-commercial, share-alike terms. Check the dataset page before reusing or republishing the data.
- The records carry no survey date. Do not present them as verified field observations.

## Changes from the source

- 1,093 load-test rows (tree ID starting with `loadtesting`) are removed.
- Only these fields are kept: object ID, tree ID, species name, ward number, status, latitude, longitude (six decimals).
- Status: `1` tree, `0` complaint raised, empty unknown.

## Rebuild

```bash
python scripts/build_census_file.py bbmp_tree_census_july_2026.geojson data/census/bbmp_trees_2026_07.csv.gz
```
