# KSRSAC Bengaluru Tree Census dataset analysis

**Checked:** 2026-12-10
**Scope:** Read-only verification of the public KSRSAC/K-GIS BBMP tree feature service. No full export was attempted; no TreeTrack models, migrations, records, or application functionality were changed.

## Executive summary

The official K-GIS BBMP Tree Census viewer and its ArcGIS REST feature layer are reachable without authentication. The layer is a point feature service and returned actual individual feature attributes and geometries. Its live count was **702,113 features** on the check date, but that is not the same as a verified count of tree observations:

- `Status = 1` (“Tree” in the service renderer): **702,072**
- `Status = 0` (“Complaint Raised” in the service renderer): **36**
- The distinct-values query returned only `NULL`, `0`, and `1` for `Status`. Since a direct `IS NULL` count failed, the **5 null-status features** are derived from `702,113 - 702,072 - 36`, not from a successful null-count query.

The service is technically queryable and advertises paginated JSON/GeoJSON/PBF access. However, the source has **no exposed publication/census/update date**, its ownership and per-layer reuse license are not clear, and source IDs are demonstrably duplicated—including one ID repeated 1,052 times and another duplicated with conflicting species text. The general K-GIS legal pages restrict use to personal, non-commercial purposes and disclaim legal/accuracy use; they do not establish clear permission to republish this layer in TreeTrack.

**Recommendation:** option **C**, maintain OpenCity and KSRSAC as separate, explicitly sourced datasets. Do not import or publicly republish the KSRSAC layer until the dataset-specific permission and a duplicate/status policy are confirmed. If proceeding with OpenCity first, inspect its original archive and license independently; do not treat the KSRSAC layer as a replacement.

## Source, publisher, and ownership

- **Viewer:** [KSRSAC K-GIS BBMP Tree Census](https://kgis.ksrsac.in/Treecensus_Dashboard/gisviewer.aspx)
- **Service:** [BBMP MapServer](https://kgis.ksrsac.in/kgismaps2/rest/services/BBMP/BBMP/MapServer?f=pjson)
- **Tree feature layer:** [MapServer layer 18 metadata](https://kgis.ksrsac.in/kgismaps2/rest/services/BBMP/BBMP/MapServer/18?f=pjson)
- **Official agency information:** [KSRSAC introduction](https://ksrsac.karnataka.gov.in/introduction.aspx)

The viewer is branded “BBMP TREE CENSUS” and identifies Bruhat Bengaluru Mahanagara Palike. The ArcGIS service is hosted under KSRSAC's K-GIS domain, its service description/document information says “BBMP,” and the viewer lists both BBMP and KSRSAC as government contacts. KSRSAC's official introduction identifies it as the Karnataka State Remote Sensing Applications Centre under the Department of Personnel and Administrative Reforms (e-Governance), Government of Karnataka, and describes its state GIS repository/nodal-agency role.

This establishes **KSRSAC/K-GIS as the service publisher/host and BBMP as the named census agency**, but not the underlying legal owner of this particular dataset. The layer metadata has empty `copyrightText`, `hasMetadata: false`, and no named author. KSRSAC's terms define “KSRSAC Data” as data owned by or licensed to KSRSAC, which leaves open whether this BBMP layer is owned by KSRSAC, licensed to KSRSAC, or held by BBMP. No ownership claim is inferred here.

## License, terms, and attribution

No separate license or attribution statement is exposed in the tree layer metadata. The general K-GIS legal pages are relevant caution, but their scope for this specific BBMP layer should be confirmed with the agencies:

- [K-GIS portal terms](https://kgis.ksrsac.in/wrd/) define KSRSAC Data as owned by or licensed to KSRSAC and grant a non-transferable, non-exclusive, royalty-free, revocable right for **personal and non-commercial use only**. They also prohibit commercial derivative products and commercial use.
- [KSRSAC K-GIS disclaimer and policy page](https://kgis.ksrsac.in/kgis/downloads.aspx) says the geospatial data is representational, must be validated for accuracy/correctness, and is not for legal purposes. Its terms also disclaim warranties and liability.
- The service's own `copyrightText` is blank. I found no dataset-specific required attribution wording in the layer metadata or the inspected legal text.

The pages do not present this dataset under a clear open-data license such as CC BY or ODbL. Public query access is not, by itself, permission to bulk download, persist, modify, or republish the data. Before copying it into TreeTrack or publishing a census-backed map, request written confirmation from KSRSAC and BBMP covering the specific layer, academic/public web use, storage, derivative products, attribution, and bulk extraction. If later approved, a sensible visible source credit would name both **KSRSAC K-GIS** and **BBMP Tree Census**, but that is a recommendation, not a verified contractual attribution requirement.

## Publication date, census date, and current count

The service metadata does not provide a publication date, census date, `lastEditDate`, or data-update timestamp. Layer metadata reports `hasMetadata: false`; its `documentInfo` has no author/title date, and the service root's document information identifies BBMP but no date. ArcGIS `currentVersion: 11.5` is the server software version, **not** a dataset date.

The `returnCountOnly` query returned **702,113** on 2026-12-10. This verifies the number currently returned by the queried endpoint on that date; it does not prove when the underlying records were surveyed or last edited. The source appears live/mutable and does not expose a dated snapshot identifier.

## Layer fields and actual sample records

Layer 18 is named `TREE`, has geometry type `esriGeometryPoint`, and exposes these fields:

| Field | Service type | Observed/declared role |
|---|---|---|
| `OBJECTID` | OID | Feature-service object key; metadata declares it as the primary-key index. |
| `KGISTreeID` | String, length 500 | Source tree identifier; duplicate values were observed. |
| `TreeName` | String, length 500 | Display/species-name text. Samples include botanical-looking names and the value `Others`. |
| `WardNumber` | String, length 30 | Ward code; this is text, not an integer field. |
| `DepartmentCode` | String, length 500 | Department-related code; sample values were numeric-looking strings. |
| `KGISCode` | String, length 37 | K-GIS code. |
| `KGISVillageID` | Integer | Village identifier. |
| `Status` | Small integer | Renderer labels `1` as “Tree” and `0` as “Complaint Raised”; null values also exist. |
| `SHAPE` | Point geometry | Feature location. |

The following are **actual feature responses** from the service queried with `outSR=4326`; coordinates are in longitude, latitude order as returned by the API.

| OBJECTID | KGISTreeID | TreeName | WardNumber | DepartmentCode | KGISCode | KGISVillageID | Status | Longitude | Latitude |
|---:|---|---|---|---|---|---:|---:|---:|---:|
| 9 | `GN8030UG7XPI001` | `Mangifera Indica L.` | `110` | `9` | `29572055428031620000BBMPTREESENSU0006` | 30092 | 1 | 77.587891993129972 | 12.965058881758841 |
| 25 | `GN7025XA5QDE001` | `Thespesia Populnea` | `160` | `25` | `29572055428031620000BBMPTREESENSU0022` | 15570 | 1 | 77.520799992901487 | 12.914826885830989 |
| 26 | `GN7025XA5RAN001` | `Acacia Nilotica (L.) Del. Subsp. Indica (Benth.) Brenan` | `160` | `26` | `29572055428031620000BBMPTREESENSU0023` | 15570 | 1 | 77.520886993030317 | 12.914835885922244 |

These are sample query results, not a statistical sample for estimating overall completeness or species distributions.

## Coordinate reference system and geographic coverage

The layer metadata declares source spatial reference **EPSG:32643 (WGS 84 / UTM zone 43N)**. Its service/map spatial reference is Web Mercator (EPSG:3857). A feature query with `outSR=4326` returned geometries as WGS 84 longitude/latitude, so the service performs or supports the requested projection.

The service's `returnExtentOnly=true&outSR=4326` response gave this bounding box:

- Longitude: **77.459621477934647 to 77.777374301848837**
- Latitude: **12.847136826298959 to 13.142799340514914**

This is a bounding extent of the returned service geometry, not an authoritative administrative boundary or proof of complete coverage of all Bengaluru wards. No boundary overlay or full per-ward coverage assessment was performed.

## Data quality checks

Read-only server-side count queries found:

| Check | Result |
|---|---:|
| Total features | 702,113 |
| `Status = 1` | 702,072 |
| `Status = 0` | 36 |
| `Status` values returned by distinct query | `NULL`, `0`, `1` |
| `Status IS NULL` | 5, derived from total minus the two status counts; direct null predicate returned a service error |
| `KGISTreeID IS NULL` | 0 |
| `TreeName IS NULL` / `TreeName = ''` | 0 / 0 |
| `WardNumber IS NULL` / `WardNumber = ''` | 0 / 0 |
| `DepartmentCode IS NULL` | 0 |
| `KGISCode IS NULL` | 0 |
| `KGISVillageID IS NULL` | 0 |
| `SHAPE IS NULL` | 0 |
| `KGISTreeID = ''` | Not determined; this predicate returned a service error |

The returned extent is within legal WGS 84 longitude/latitude ranges and the null-geometry count was zero. This does not replace a full coordinate-by-coordinate validation or determine whether each feature falls within an authoritative Bengaluru boundary.

### Duplicate identifiers

`OBJECTID` is the service's unique object key, but `KGISTreeID` has no unique constraint/index in the published layer metadata and is not unique in the data:

- `KGISTreeID = GN6520YA6PCA001` returned two feature rows: `OBJECTID` 143990 has `TreeName = Others`; `OBJECTID` 143991 has `TreeName = Azadirachta Indica A. Juss.`. Both are in ward `198`, but their geometries and KGIS codes differ slightly.
- A grouped query returned `KGISTreeID = loadtesting1GN7545RI7SMK001` with **1,052** rows. Three retrieved examples shared the same `TreeName`, ward, KGIS code, village, and point geometry while having different `OBJECTID`/`DepartmentCode` values. The `loadtesting` prefix suggests test-like data, but its intent and whether it should be excluded require provider confirmation.
- Other duplicate keys with a count of 2 or more were returned. The total number of duplicate-key groups was not established; the grouped response exceeded the requested small result size, so I did not enumerate the full duplicate set.

This means `KGISTreeID` cannot safely be used as a unique TreeTrack import key without a source-specific duplicate policy. The examples also show that duplicate IDs can refer to conflicting `TreeName` values, not just identical repeated rows.

## Querying, pagination, and export limits

The service allows anonymous read queries (`ownershipBasedAccessControlForFeatures.allowOthersToQuery: true`). Layer metadata advertises:

- `capabilities: Map,Query,Data`
- `supportedQueryFormats: JSON, geoJSON, PBF`
- `maxRecordCount: 1000`
- `supportsPagination: true`
- `supportsStatistics: true`

I verified pagination with `resultOffset=0` and `resultOffset=3`, requesting three records per page. The pages returned different, ordered object IDs (`9, 25, 26` then `27, 29, 30`). Small queries often included `exceededTransferLimit: true`; callers should verify returned counts and offsets rather than treating that flag alone as proof that a page is incomplete.

No full dataset export was attempted. At the advertised limit, a complete feature query would require roughly **703 pages** at 1,000 records each. The API's query capability is not evidence that bulk extraction is permitted under the terms. No bulk download file, dated replica, or per-layer export permission was identified.

## Comparison with TreeTrack's current data model

Current definitions were inspected in `app/models/tree.py`, `app/models/species.py`, `app/models/area.py`, and `app/services/tree_inventory.py`.

| KSRSAC source value | Possible TreeTrack mapping | Issue requiring design/approval |
|---|---|---|
| `OBJECTID` | Stable source-row identifier | Preserve as source identity, not TreeTrack's primary key. |
| `KGISTreeID` | `source_tree_id` | Duplicated and occasionally associated with conflicting fields; cannot be the sole unique key. |
| `TreeName` | `original_species_name`; possibly a Species association after review | Contains botanical-looking names but also `Others`; it is not a normalized taxonomy or separate common/scientific-name pair. |
| `WardNumber` | Source ward/zone field | No ward name or zone is in this layer. Existing `Area` requires both a unique code and name; do not invent names or create misleading area rows. |
| `SHAPE` | `latitude`/`longitude` | Query output must be requested/transformed to EPSG:4326; source is EPSG:32643. |
| `Status` | Source-specific status | `Tree`/`Complaint Raised` is not health status. Five features have null status. Do not map it to tree health. |
| `DepartmentCode`, `KGISCode`, `KGISVillageID` | Source attributes | Keep raw values and source field names if later imported; meanings beyond their labels were not established. |
| Census date | `date_recorded` or `census_date` | No date is present in layer 18; TreeTrack currently requires `date_recorded`. Do not substitute the import date or an invented survey date. |
| Height, trunk girth, health | Optional tree/observation fields | These fields are not exposed by layer 18. Do not fill them from this service. |
| Import timestamp | `imported_at` | This would be TreeTrack ingestion time, not a census observation date. |

The current `Tree` model also requires `species_id` and `area_id`. A source import would need a policy for `Others`, missing census dates, ward name resolution, duplicate identifiers, and complaint records before any schema change. No such changes are made in this report.

## Feasibility and limitations

**Technical feasibility:** Individual point geometries and attributes can be queried; the service supports WGS 84 output and bounded pagination. A source adapter could technically process pages without downloading the full service in one request.

**Material limitations:**

1. No source-specific publication date, census date, last update timestamp, or snapshot/version identifier is exposed.
2. The count is mutable; a repeat import may see a changed source.
3. The 702,113 count includes records labelled `Complaint Raised` and null-status records, not only `Status = 1` tree features.
4. Duplicate `KGISTreeID` values exist, including repeated test-like IDs and conflicting names.
5. The layer provides no health, height, trunk girth, or census-date fields.
6. It provides ward numbers but not ward names or zones; full city-boundary coverage was not validated.
7. General K-GIS terms appear to restrict use to personal/non-commercial purposes, and the exact applicability/permission for this layer and public TreeTrack use remains unresolved.
8. No full download, full-record quality audit, or current ward-completeness validation was performed.

## Recommendation: support both as separate sources (Option C)

| Option | Advantages | Limitations |
|---|---|---|
| **A. OpenCity original census** | A downloadable, dated source archive could provide a reproducible snapshot and publisher metadata; it remains the originally requested priority. | Its original archive and publisher terms were inaccessible in the prior check. Format, fields, coverage, license, and all quality statistics remain unverified until the actual file is inspected. |
| **B. KSRSAC service only** | Official K-GIS access works now; real points and attributes are queryable, and it has server-side statistics and pagination. | Terms do not clearly authorize public redistribution; no survey/update date; changing service; 36 complaint and 5 null-status records; duplicate IDs; no health/dimensions/date; limited page size. |
| **C. Support both independently** | Preserves source provenance and lets TreeTrack compare a fixed OpenCity file with a live KSRSAC service without silently substituting one for the other. Source-specific mappings and duplicate policies can remain separate. | More engineering and ongoing reconciliation; both sources' terms and dates must be recorded; matching across sources cannot assume `KGISTreeID` is globally unique or equivalent to another source key. |

**Recommended path:** choose **C**, with OpenCity as the initial preferred snapshot if its original file and usage terms can be obtained, and KSRSAC as a separate optional source only after written permission and a policy for status filtering, duplicates, and missing census date are confirmed. At minimum, the import must retain source name, source row ID, raw `KGISTreeID`, raw `TreeName`, status, and import timestamp; status and import time must not be presented as health or survey date.

## Verification evidence

All requests below were read-only and performed on 2026-12-10:

- Feature-layer metadata: [layer 18](https://kgis.ksrsac.in/kgismaps2/rest/services/BBMP/BBMP/MapServer/18?f=pjson)
- Current feature count: [returnCountOnly query](https://kgis.ksrsac.in/kgismaps2/rest/services/BBMP/BBMP/MapServer/18/query?where=1%3D1&returnCountOnly=true&f=pjson)
- Actual sample: [object IDs 9, 25, and 26 in EPSG:4326](https://kgis.ksrsac.in/kgismaps2/rest/services/BBMP/BBMP/MapServer/18/query?objectIds=9,25,26&outFields=*&returnGeometry=true&outSR=4326&f=pjson)
- KSRSAC institutional source: [official introduction](https://ksrsac.karnataka.gov.in/introduction.aspx)
- Terms/disclaimer source: [K-GIS terms page](https://kgis.ksrsac.in/wrd/) and [KSRSAC policy/disclaimer page](https://kgis.ksrsac.in/kgis/downloads.aspx)

No application tests were run because this task made no code changes. No approval to implement has been assumed.
