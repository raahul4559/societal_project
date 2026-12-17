# BBMP Census Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the July 2026 BBMP tree census in the repository and show it on TreeTrack's map and dashboard.

**Architecture:** A script turns the GeoJSON into a compressed CSV that is committed. A loader fills a separate `census_trees` table on first `python run.py`. A JSON endpoint returns grouped counts or single trees for the visible map area.

**Tech Stack:** Flask, Flask-SQLAlchemy, Alembic, MySQL (SQLite in tests), Leaflet, `unittest`. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-17-census-layer-design.md`

## Global Constraints

- Data file: `data/census/bbmp_trees_2026_07.csv.gz`, header `object_id,source_tree_id,species_name,ward,status,latitude,longitude`.
- Rows whose tree ID starts with `loadtesting` are dropped: 1,093 dropped, 701,016 kept.
- The source GeoJSON is never committed.
- Census rows never enter `Tree`, `Species` or `Area`; no dates, ward names or areas are invented.
- Status: `1` tree, `0` complaint raised, empty unknown.
- Census routes require sign-in (the existing `before_request` covers them; do not add them to `public_endpoints`).
- Tests: `.venv/Scripts/python -m unittest discover -s tests -v`. Nothing is pushed.

## Review Focus

- Data file missing or damaged: the app still starts and the table stays empty (Task 2).
- Tables not migrated or database down at start: a message, no crash from the loader (Task 2).
- Load interrupted halfway: nothing is kept, the next start loads again (Task 2).
- Map zoomed to the whole world, or bad bounds (`nan`, `inf`, reversed): bounded answer or 400 (Task 3).
- Second start, or the debug reloader running `run.py` twice: no duplicate rows (Task 2).

---

### Task 1: Data file

**Files:** Create `scripts/build_census_file.py`, `data/census/README.md`, `data/census/bbmp_trees_2026_07.csv.gz`; modify `.gitignore`; test `tests/test_census_build.py`.

**Interfaces:** Produces `build(source: Path, output: Path) -> tuple[int, int]` returning `(written, dropped)`.

- [ ] **Step 1:** Create `.venv`, install `requirements.txt`, run the existing tests and record the baseline.
- [ ] **Step 2:** Write failing `test_build_drops_load_test_rows_and_keeps_fields`: a three-feature GeoJSON (one `loadtesting1...`, one with `Status` null) gives `(2, 1)`; the header matches exactly; null status is an empty string; latitude and longitude are written with six decimals and not swapped.
- [ ] **Step 3:** Write `test_build_is_reproducible`: two builds produce identical bytes.
- [ ] **Step 4:** Run; expect import failure.
- [ ] **Step 5:** Implement `build` and a `__main__` taking source and output paths. Use `gzip.GzipFile(filename="", mtime=0)`.
- [ ] **Step 6:** Add `bbmp_tree_census_*.geojson` to `.gitignore`. Build the real file; expect `701016 written, 1093 dropped`.
- [ ] **Step 7:** Write `data/census/README.md`: source (OpenCity, BBMP Tree Census, July 2026, as named by the supplied file), that the license is reported as public domain but **not confirmed**, the dropped rows, and the rebuild command.
- [ ] **Step 8:** Run tests, commit `feat: add compressed BBMP census data file`.

### Task 2: Table and loader

**Files:** Create `app/models/census_tree.py`, `migrations/versions/e1a7b3c5d902_add_census_trees.py` (`down_revision = "c0d8c3a9f521"`), `app/services/census.py`; modify `app/models/__init__.py`, `app/seed.py`, `run.py`; test `tests/test_census_loader.py` (with a shared config and fixture writer in `tests/census_fixture.py`).

**Interfaces:** Produces:
- `CensusTree` (`census_trees`): `id` (source object ID, not auto-increment), `source_tree_id` String(64), `species_name` String(160), `ward` String(30), `status` SmallInteger nullable, `latitude` Double, `longitude` Double. Indexes on `(latitude, longitude)`, `species_name`, `ward`.
- `DEFAULT_CENSUS_PATH: Path`, `class CensusFileError(Exception)`.
- `load_census(path: Path = DEFAULT_CENSUS_PATH, force: bool = False) -> int` (rows inserted, `0` if already loaded).
- `ensure_census_loaded(app, path: Path = DEFAULT_CENSUS_PATH) -> None` (never raises).

- [ ] **Step 1:** Write failing tests: `test_load_inserts_every_row`; `test_second_load_adds_nothing` (returns 0, count unchanged); `test_force_reloads`; `test_missing_file_raises_census_file_error`; `test_bad_row_rolls_back_everything` (good rows then one with latitude `x`: error, count 0); `test_damaged_gzip_leaves_table_empty`; `test_ensure_loaded_survives_missing_file` and `..._missing_table` (no exception); `test_load_census_command` (`app.test_cli_runner()` reports the row count).
- [ ] **Step 2:** Run; expect import failure.
- [ ] **Step 3:** Implement model, migration and loader: one transaction, batches of 5,000 via `db.session.execute(insert(CensusTree), batch)`, rollback on any error.
- [ ] **Step 4:** Register `flask load-census [--force]` in `app/seed.py`. Call `ensure_census_loaded(app)` inside `run.py`'s `__main__` block before `app.run`.
- [ ] **Step 5:** Run tests, commit `feat: load the census into its own table`.

### Task 3: Map layer

**Files:** Modify `app/services/census.py`, `app/map/routes.py`, `app/templates/map/index.html`, `app/static/js/tree-map.js`, `app/static/css/app.css`; create `app/static/js/census-map.js`; test `tests/test_census_map.py`.

**Interfaces:** Consumes Task 2. Produces:
- `census_filter_options() -> tuple[list[str], list[str]]` (species, wards sorted numerically).
- `census_in_view(west, south, east, north, zoom: int, species: str | None, ward: str | None) -> dict`.
- `GET /map/census?west&south&east&north&zoom[&species][&ward]` returning `{"mode", "total", "items"}`. Cluster item: `latitude, longitude, count`. Point item: `id, tree_id, species_name, ward, status, latitude, longitude`.
- `POINT_ZOOM = 17`, `POINT_LIMIT = 2000`.

- [ ] **Step 1:** Write failing tests: low zoom gives `clusters` whose counts sum to `total`; zoom 17 gives `points`; above the cap gives `clusters` (patch `POINT_LIMIT` to 1); trees outside the bounds are excluded; species and ward filters; `nan`, `inf`, missing value, `south >= north`, `zoom=25` each give 400 with `error`; signed-out request redirects; map page shows census controls only when rows exist.
- [ ] **Step 2:** Run; expect 404s.
- [ ] **Step 3:** Implement. Cell size in degrees is `360 / 2**zoom / 4`; group by `func.round(column / cell)` (works on MySQL and SQLite); place each cluster at the average of its points.
- [ ] **Step 4:** UI: checkbox "BBMP census", species and ward selects, its own count and message. `census-map.js` reloads on `moveend`, aborts the previous request, clamps bounds to valid ranges and builds popups with `textContent`. When census data exists, the map opens at `[12.97, 77.59]` zoom 12 and `tree-map.js` does not `fitBounds`.
- [ ] **Step 5:** Run tests, commit `feat: show the census on the map`.

### Task 4: Dashboard card and documentation

**Files:** Modify `app/services/census.py`, `app/__init__.py`, `app/templates/dashboard.html`, `README.md`; test `tests/test_census_dashboard.py`.

**Interfaces:** Produces `get_census_summary() -> dict | None` with `total: int`, `ward_count: int`, `others: int`, `top_species: list[tuple[str, int]]` (10, excluding `Others`); `None` when empty; cached in `app.extensions` only when not empty, cleared by `load_census`.

- [ ] **Step 1:** Write failing tests: summary values for the fixture; `None` and no card when empty; card appears after loading; inventory totals unchanged by census rows.
- [ ] **Step 2:** Run; expect failure.
- [ ] **Step 3:** Implement the service and card.
- [ ] **Step 4:** README: "Census data" section with setup after clone or pull (`flask --app run.py db upgrade`, then `python run.py`), `load-census`, and the license status.
- [ ] **Step 5:** Run all tests, commit `feat: add census summary to the dashboard`.

### Final check

- [ ] Load the real file into a temporary SQLite database outside the repo; record row count, load time and response time at city zoom.
- [ ] Open the map and dashboard in a browser against that database and confirm both show census data.
- [ ] State plainly that MySQL was not run unless it was.
