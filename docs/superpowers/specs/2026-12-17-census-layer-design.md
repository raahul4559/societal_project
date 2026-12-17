# BBMP census layer: design

## Intent

Show the July 2026 BBMP tree census in TreeTrack, and ship the data in the repository so anyone who clones or pulls it sees it too.

## Goals

- Census trees appear on the map and in a dashboard summary.
- A fresh clone needs only the normal setup (environment, MySQL, `flask db upgrade`, `python run.py`). The census loads on first start.

## Non-goals

- Census rows are not added to the manual inventory (`Tree`, `Species`, `Area`). No dates, ward names or areas are invented.
- No census editing, search, reports or CSV export in this version.

## Constraints

- GitHub rejects files over 100 MB. The source GeoJSON is 228 MB, so it stays local and is added to `.gitignore`.
- The repository is public. The data license is **not confirmed**: OpenCity is reported to list it as public domain, from second-hand sources only.
- `docs/data-import-architecture.md` keeps outside data disabled until reuse permission is recorded. This layer does not use that import path, so it does not enforce that gate. The project owner should know this before merging.

## Approaches

| Approach | Trade-off |
|---|---|
| **1. Separate census table, loaded from a file in the repo (picked)** | Fast and leaves the inventory untouched; reports do not include census rows. |
| 2. Merge into the inventory | All pages use it, but dates and areas must be invented and the current map and reports stall. |
| 3. Read the file without a database | No load step, but filtering is slow. |

## Design

**Data file.** `data/census/bbmp_trees_2026_07.csv.gz`, about 9.5 MB, built by `scripts/build_census_file.py` from the GeoJSON. Columns: object ID, source tree ID, species name, ward, status, latitude, longitude. The 1,093 rows whose tree ID starts with `loadtesting` are dropped, leaving 701,016. A `README.md` beside it records the source and license status.

**Table.** `census_trees`, added by a migration, keyed on the source object ID. Source tree IDs repeat, so they are not unique. Indexed on coordinates, species and ward.

**Loading.** `flask load-census` reads the file in batches inside one transaction. `python run.py` calls it when the table exists and is empty. It does nothing if rows are already there; `--force` reloads.

**Map.** A census layer with species and ward filters. The server returns grouped counts for the visible area, and individual trees only when zoomed in closely (capped). The browser never receives all rows. The inventory markers keep working as they do now.

**Dashboard.** A separate census card: total trees, number of wards, top species, and how many are recorded only as "Others".

**Access.** Census routes require sign-in, like the rest of the app.

**Status values.** Kept and shown as recorded: 1 tree, 0 complaint raised, empty unknown.

## Testing

`unittest` with SQLite and a tiny census fixture: loader (including test-row exclusion and repeat runs), grouped and close-zoom map responses, filters, bad input and sign-in requirement. A run against real MySQL is needed before calling it done there.

## Left to the builder

Zoom thresholds, the point cap, batch size and caching of grouped counts.
