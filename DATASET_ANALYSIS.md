# TreeTrack source-data analysis

**Status:** Preliminary source verification only. The original OpenCity resource archive was not retrievable from this environment, so its contents have not been profiled. Do not treat the OpenCity file-specific figures below as verified or start an importer from them.

**Checked:** 2026-12-10

## Implementation plan and verification gate

1. Obtain the original census resource and retain it unchanged under `data/raw/`.
2. Record its publisher metadata, resource date, census period, terms, file names, and a SHA-256 checksum.
3. Inspect every actual source file before choosing supported formats or model fields. Profile record counts, columns, species values, CRS, nulls, duplicates, coordinate validity, coverage, and whether rows are individual trees or aggregates.
4. Document source-specific mappings and cleaning/rejection rules in this report and the data dictionary.
5. Only then implement a reversible, provenance-preserving import path and its migration, map/dashboard integration, and tests.

**Gate:** Step 3 is blocked until the original OpenCity archive is available. The separate KSRSAC service and older reports below are useful comparison sources, not silent substitutes for that archive.

## Existing TreeTrack architecture relevant to importing

- Flask application factory in `app/__init__.py`; Flask-SQLAlchemy and Flask-Migrate/Alembic are initialized there.
- `Tree` in `app/models/tree.py` currently requires a unique `tree_code`, `species_id`, `area_id`, latitude, longitude, and `date_recorded`. Coordinates use decimal fields, range validation, and database checks. `location_source` currently distinguishes `surveyed`, `sample`, and `unverified`.
- `Species.scientific_name` and `Area.code` are unique. Trees have required foreign keys to both catalogs.
- The current tree form and service support manually managed records; there are no source identifiers, source name, import batch, or imported-at fields yet.
- `/map/trees` in `app/map/routes.py` returns all stored tree rows and filters by species and area. The existing map JavaScript uses Leaflet marker clustering and colors markers by `location_source`.
- `app/services/dashboard_analytics.py` aggregates all inventory records by species and area. It has no imported-record, health-status, source, or last-import statistics.
- `app/seed.py` creates six clearly marked sample trees. Those coordinates are illustrative and must not be used as census data.
- Dependencies currently include Flask/SQLAlchemy, PyMySQL, and related Flask extensions; no CSV/GeoJSON/KML/Shapefile processing library is currently declared.

No application code, schema, database rows, or import feature was changed during this inspection.

## Primary requested source: OpenCity / BBMP

Publisher page: [Bengaluru Tree Census Data](https://data.opencity.in/dataset/bengaluru-tree-census-data)

The page and the resource metadata endpoint were both inaccessible from this environment: requests returned HTTP 403 with a Cloudflare security-verification page. Consequently, the original resource listing, file download, publisher-stated release/census dates, exact coverage, and license/usage terms could not be independently verified here. No OpenCity source file exists in the project workspace.

A separate public project references a candidate OpenCity resource ID, `368572d6-e3dc-4088-acd8-a243c440ebea`, and describes it as a July 2026 GeoJSON-in-ZIP snapshot. That project's notes report 702,109 source features and 1,093 records filtered as load-test data. Its importer expects a `.geojson` member and refers to `OBJECTID`, `KGISTreeID`, `TreeName`, and `WardNumber`. This is **secondary, unverified discovery information**, not an inspection of the publisher's file; none of those counts, formats, filters, fields, or dates is accepted as the TreeTrack dataset profile.

The candidate resource links are:

- [OpenCity dataset page](https://data.opencity.in/dataset/bengaluru-tree-census-data)
- [Candidate resource page](https://data.opencity.in/dataset/bengaluru-tree-census-data/resource/368572d6-e3dc-4088-acd8-a243c440ebea)
- [Candidate resource metadata endpoint](https://data.opencity.in/api/3/action/resource_show?id=368572d6-e3dc-4088-acd8-a243c440ebea)

The secondary source describes the publisher license as “Other (Public Domain),” but the publisher metadata could not be reached. Treat usage conditions as **unverified** until the original resource page or metadata is available.

## Separate official KSRSAC/BBMP feature service

The [KSRSAC K-GIS BBMP Tree Census viewer](https://kgis.ksrsac.in/Treecensus_Dashboard/gisviewer.aspx) exposes a separate ArcGIS feature layer at [BBMP/BBMP MapServer layer 18](https://kgis.ksrsac.in/kgismaps2/rest/services/BBMP/BBMP/MapServer/18?f=pjson). Its metadata and a small sample query were reachable on 2026-12-10.

| Property | Verified service response |
|---|---|
| Representation | Point feature layer named `TREE`; individual point features, not an aggregate-only table |
| Count | 702,113 features from `returnCountOnly` |
| Exposed fields | `OBJECTID`, `KGISTreeID`, `TreeName`, `WardNumber`, `DepartmentCode`, `KGISCode`, `KGISVillageID`, `Status`, and geometry (`SHAPE`) |
| Coordinate systems | Source spatial reference EPSG:32643 (WGS 84 / UTM zone 43N); a sample query requested and returned EPSG:4326 |
| Returned sample | Three real feature responses included IDs, scientific-looking `TreeName` values, ward numbers, status, and longitude/latitude geometry |
| Extent in EPSG:4326 | Longitude 77.459621–77.777374; latitude 12.847137–13.142799 |
| License/date metadata | The layer response has empty `copyrightText` and no metadata flag; it did not establish publication date, census cutoff, or reuse terms |
| Quality profile | No full-service null, duplicate, invalid-coordinate, or species-frequency analysis was run |

This live service is **not the OpenCity archive**. Its count (702,113) differs from the secondary July 2026 resource count (702,109), and its field schema differs from what that secondary importer expects. Those differences reinforce that the service cannot stand in for inspection of the publisher's archive. It is not being substituted for the requested source or used to build the importer.

## Other relevant sources investigated

- **BBMP Forest Department reports:** Search-indexed BBMP material includes a “TREE CENSUS-ABSTRACT” identifying itself as an abstract as of 2021-02-08 (Volume IV), with zone-level “No of Trees Surveyed” totals, and older census volumes such as [Volume V](https://updates.bbmpgov.in/v1/api/file/249264111624-tree%20census%20vol-5.pdf). The documents are historical PDF publications, not evidence of the latest OpenCity release. The accessible source excerpts do not establish that each volume has the same fields.
- **2021 census volume:** A [Bangalore Tree Census Report as of 2021-08-27, Volume IX](https://aranya.gov.in/aranyacms/(S(zar0gprgpbps5ytbszhreabr))/downloads/latestNews/Division/mobile%20app%20tree%20census%20report_16-09-2021_11.07.23.pdf) is indexed with tree/species labels, coordinates, and girth in its text. It is a historical PDF and has not been treated as a machine-readable import source.
- **Cubbon Park inventory:** The [2022 Tree Mapping & Inventory report](https://cubbonpark.in/tree-info/assets/report/Tree_Mapping_Report_Cubbon_Park_compressed.pdf) is a useful site-specific supplement. Its project description reports an inventory of 8,866 trees and discusses per-tree species, phenology/family/origin, girth, height, health, and geographic location. It is not a Bengaluru-wide BBMP census, and a separate structured source file or reuse license was not verified.
- **Census status context:** A [Bangalore Mirror report dated 2026-07-17](https://bangaloremirror.indiatimes.com/bangalore/others/counting-trees-is-taking-longer-than-growing-them/articleshow/132447905.cms) reported 817,424 trees enumerated and said the exercise was not complete in Bengaluru South and Mahadevapura at that time. This is reporting about work in progress, not the OpenCity file's metadata or a verified current census total.

Do not merge these reports or the live feature service into the OpenCity data. Their coverage, dates, schemas, and terms differ.

## Requested OpenCity-file profile

These items remain **not inspected** because the original file could not be obtained:

| Requested check | Result |
|---|---|
| Available files and actual formats | Not inspected |
| Number of source records | Not verified from the original |
| Source columns and attributes | Not inspected |
| Species values/frequency | Not inspected |
| Original file CRS and coordinate encoding | Not inspected |
| Missing values | Not inspected |
| Duplicate source identifiers/records | Not inspected |
| Invalid/out-of-coverage coordinates | Not inspected |
| Geographic coverage | Not verified from the original file |
| Individual-tree versus aggregate records | Not verified from the original file |
| Publication date, census date, and license | Publisher metadata inaccessible; not verified |

The separate K-GIS service checks above do not fill in these OpenCity-file results.

## How to provide the original file for inspection

1. Open the [OpenCity dataset page](https://data.opencity.in/dataset/bengaluru-tree-census-data) in a browser with access to the site.
2. Select the newest original individual-tree resource shown by the publisher. Check the resource details for its publication/update date, census date, geographic coverage, format, and usage/license conditions before downloading.
3. Download the file exactly as supplied; do not convert, edit, or re-save it. If the publisher offers a ZIP/KMZ/archive, retain that original archive and its sidecar metadata.
4. Place the untouched file under a local `data/raw/` directory in the project, or attach it in this conversation. The `data/raw/` directory is not currently present. Do not commit the source data until its license and redistribution terms have been confirmed.
5. Share the local file path or attach the archive. The next stage will inventory and inspect the actual files, then replace this preliminary report with measured results before any import code is written.

