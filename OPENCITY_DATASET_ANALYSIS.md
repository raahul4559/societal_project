# OpenCity Bengaluru Tree Census dataset analysis

**Status:** Catalogue-metadata review only (Phase 2). No OpenCity file was downloaded or inspected from this environment, so no source schema, field list, CRS, coordinate quality, or record-level count is verified from the actual data.
**Checked:** 2026-12-14
**Dataset page:** https://data.opencity.in/dataset/bengaluru-tree-census-data

## 1. Inspection scope and access limitation

Requested Phase 2 inspection was attempted from this workspace.

| Check | Result |
|---|---|
| Dataset landing page (`web_fetch`) | Returned HTTP 403 on 2026-12-14. No attempt was made to work around the access restriction. |
| CKAN API and direct resource/download endpoints | Not probed in this pass after the landing page was blocked. An earlier in-repo note, `DATASET_ANALYSIS.md` (2026-12-10), records a prior metadata-endpoint access failure; that was not independently rechecked here. |
| Tracked project files | `git ls-files` contains no OpenCity source data file. Ignored or otherwise untracked locations were not exhaustively searched. |
| Existing in-repo analysis | `DATASET_ANALYSIS.md` (2026-12-10) and `KSRSAC_DATASET_ANALYSIS.md` (2026-12-10) already record that OpenCity was inaccessible and treat OpenCity file details as unverified. |

**Limitation (blocking):** The dataset landing page returned HTTP 403, and no original OpenCity resource file was obtained. This report does not bypass access restrictions or probe alternate endpoints. Any field names, record counts, CRS, geometry type, dates, or license terms not verified from a downloaded file are explicitly marked as unverified catalogue metadata.

## 2. Catalogue resources discovered (unverified by file inspection)

The following resource metadata is recorded in the existing draft from public search snippets/index entries for the OpenCity dataset page. Those snippets were not independently retrieved or verified in this pass. Treat these strictly as unverified catalogue claims; the underlying files were not downloaded and their contents were not inspected.

| Resource (catalogue title) | Format (catalogue) | Date/coverage claim (catalogue) | Size (catalogue) | Record-count claim (catalogue) | License label (catalogue) | Resource URL (from snippet) |
|---|---|---|---|---|---|---|
| BBMP Tree Census Data - July 2026 | ZIP | Created July 10, 2026; "census has enumerated 7,02,000 trees so far" | Not shown in snippet | 7,02,000 (claim) | Other (Public Domain) | https://data.opencity.in/dataset/bengaluru-tree-census-data/resource/368572d6-e3dc-4088-acd8-a243c440ebea |
| BBMP Tree Census Data - July 2025 | KMZ | "Tree census data from 16.07.2025" | Not shown in snippet | 6,83,500 (claim) | Other (catalogue snippet) | https://data.opencity.in/dataset/bengaluru-tree-census-data/resource/44623cd8-b167-4c02-bff1-5120e37beabc |
| BBMP Tree Census Data - April 2025 | KMZ | "Tree census data from 24.05.2025" | Not shown in snippet | 5,92,000 (claim) | Other (catalogue snippet) | https://data.opencity.in/dataset/bengaluru-tree-census-data/resource/2acd856c-3cb1-439c-8c5f-607c20ba3837 |
| West Zone Tree Census Data Jan 2025 | KML (`application/vnd.google-earth.kml+xml`) | Jan 2025 (title/date context) | 11.2 MiB | Not shown in snippet | Not shown in snippet | https://data.opencity.in/dataset/bengaluru-tree-census-data/resource/2762f3e3-71be-47b6-8c91-dc231b9872fc |
| RR Nagar Zone Tree Census Data Jan 2025 | KML (`application/vnd.google-earth.kml+xml`) | Jan 2025 (title/date context) | 62.4 MiB | Not shown in snippet | Not shown in snippet | https://data.opencity.in/dataset/bengaluru-tree-census-data/resource/b083222f-8270-4e26-b204-8288f41f3de4 |
| East Zone Tree Census Data Nov 2024 | KML (`application/vnd.google-earth.kml+xml`) | Nov 2024 (title/date context); metadata updated Nov 28, 2024 (snippet) | Not shown in snippet | Not shown in snippet | Other (Public Domain) (snippet) | https://data.opencity.in/dataset/bengaluru-tree-census-data/resource/east-zone-tree-census-data-nov-2024 |

Additional zone-wise Nov 2024 / Jan 2025 / April 2025 resources may exist (the existing draft notes a search-result excerpt reading "Zone-wise tree census data as of Nov 2024, Jan and April 2025"). The full resource list could not be enumerated from the blocked dataset page; the API was not probed in this pass.

## 3. What is verified vs not verified

### Verified in this environment
- OpenCity dataset catalogue exists at the URL above (URL known; page content not retrievable here).
- The dataset landing page returned HTTP 403 on 2026-12-14.
- No OpenCity source file appears in the repository's tracked file list.
- TreeTrack already treats OpenCity as a separate `file` source candidate (`docs/data-import-architecture.md`, `DATASET_ANALYSIS.md`) and keeps KSRSAC separate (`rest` source candidate).

### Not verified (must be confirmed by downloading original files)
- Complete resource list and latest resource.
- Actual file formats inside archives (e.g. whether ZIP contains KML/KMZ/GeoJSON/CSV; whether KMZ contains KML; member names).
- Record counts per file (catalogue counts are publisher claims only).
- Attribute/field names, types, and semantics.
- Geometry type (point/line/polygon/mixed) and coordinate reference system.
- Coordinate completeness/validity and out-of-coverage points.
- Species-name values, null rates, and duplicate source identifiers.
- Whether records represent individual trees, aggregates, or mixed records.
- Census date semantics (survey date vs publication date vs snapshot date).
- Whether different resources overlap (same trees across zone snapshots/citywide snapshots).
- License/terms for reuse, redistribution, derived storage, and public display (see section 6).

## 4. Data quality / overlap risks (from catalogue evidence)

These are risk hypotheses to test during file inspection; they are not confirmed data-quality findings.

- **Multiple snapshots:** April 2025 / July 2025 / July 2026 (and zone-wise files) appear to be different snapshots/time points. Importing more than one snapshot without explicit snapshot identity would create duplication and false trends.
- **Zone + citywide overlap:** Zone-wise KMLs (Nov 2024/Jan 2025) may overlap with later citywide KMZ/ZIP snapshots. Do not merge.
- **Cumulative counts:** "enumerated so far" wording (July 2026 snippet) suggests an in-progress/cumulative census, not a closed final snapshot.
- **Schema drift risk:** Different resources/formats/dates may use different field names or structures. Do not assume one schema.
- **Identifier risk:** Source tree IDs, if present, may be missing or duplicated (KSRSAC has demonstrated duplicate IDs; OpenCity must be checked independently).
- **Coordinate risk:** KML/KMZ coordinates are commonly WGS84 lon/lat in KML, but this must be confirmed from actual file contents and any CRS metadata.
- **License ambiguity:** "Other (Public Domain)" appears in snippets for some resources but the legal basis and dataset-level terms were not verified.

## 5. Recommended inspection procedure (when access is available)

1. Download the original resource files unchanged (keep publisher filename and archive).
2. Record resource page URL, resource ID, download URL, publisher/date claims, license text/URL, and SHA-256 checksum for each file.
3. Inspect archive members safely (no path traversal/symlinks/oversized members; allow-list members).
4. For each supported member/file, determine actual format, encoding, CRS, geometry type, record count, and field list.
5. Profile required fields: source record key/tree ID, species name, location/ward/zone, coordinates, census/survey date, status/health fields, measurements.
6. Measure nulls, duplicate IDs, invalid coordinates, out-of-Bengaluru coverage, and row-type (individual vs aggregate).
7. Confirm whether the selected resource is a complete snapshot or a partial/cumulative/zone subset.
8. Only then finalize field mapping and adapter implementation.

## 6. Licensing / attribution (unverified)

- Catalogue snippets show "Other (Public Domain)" for some OpenCity Bengaluru Tree Census resources, but the dataset/resource license pages could not be opened from this environment.
- `DATASET_ANALYSIS.md` (2026-12-10) records the same label as secondary/unverified and states "Treat usage conditions as **unverified** until the original resource page or metadata is available."
- No permission to bulk store, transform, or publicly display the data in TreeTrack is established by this review.
- Before ingestion or public display, record verified license name, license URL/text, attribution requirements, reuse restrictions (if any), verifier identity, verification timestamp, and evidence reference in the `DataSource` governance fields. Keep `ingestion_enabled` and `public_display_enabled` false until approved.

## 7. Impact on TreeTrack integration

- OpenCity can fit the existing file-source import architecture (`OpenCityFileAdapter` protocol, file inspection manifest, batch lifecycle, persistence helpers) **only after** a real file is inspected and a field mapping is confirmed.
- The safest initial target is one clearly identified, original, file-backed snapshot with verified terms; do not combine zone files or multiple snapshots.
- KSRSAC remains separate and must not be merged or used as schema evidence for OpenCity.
