# OpenCity to TreeTrack field mapping (draft / verification-gated)

**Status:** Draft mapping framework only. No OpenCity source file was downloaded or inspected in this environment (Cloudflare challenge blocked access on 2026-12-14). **No source field below is confirmed as present in any OpenCity resource.** The mapping must be finalized only after inspecting the actual downloaded file(s).

## 1. Target contract (verified in code)

The existing import contract is `NormalizedTreeRecord` (`app/services/importing/contracts.py`). The adapter must emit only values supported by the inspected source.

| Target (NormalizedTreeRecord) | Type / rule | Required? | Notes |
|---|---|---|---|
| `source_record_key` | non-empty text, <=512 chars | Yes | Adapter-stable row key within snapshot. Must not be invented as a tree ID; if source has no stable ID, derive from snapshot identity + source row ordinal and document it as import bookkeeping. |
| `source_tree_id` | text or null | No | Preserve source's advertised tree identifier verbatim. Not unique. |
| `original_species_name` | text or null | No | Preserve original species/name label. |
| `normalized_species_name` | text or null | No | Only when a reviewed normalization rule is applied; do not auto-normalize silently. |
| `source_area_code` | text or null | No | Preserve source ward/zone/code value if present. |
| `source_area_name` | text or null | No | Preserve source area/ward name if present. |
| `source_area_or_zone` | text or null | No | Generic preserved area/zone label when code/name semantics are unclear. |
| `latitude` | Decimal WGS84 or null | Paired with longitude | Both present or both null. Must be valid WGS84 degrees. Never invent. |
| `longitude` | Decimal WGS84 or null | Paired with latitude | Both present or both null. Never invent. |
| `source_crs` | text or null | No | Original CRS/axis order/projection note. |
| `source_geometry` | mapping/JSON or null | No | Preserve original geometry when useful (point/shape). |
| `census_date` | date or null | No | Only when source provides a real census/survey date. Do not substitute import time. |
| `source_status` | text or null | No | Preserve original status value; do not reinterpret. |
| `source_health_status` | text or null | No | Preserve original health/status field only if source semantics are health. |
| `normalized_health_status` | text or null | No | Only with explicit reviewed mapping. |
| `height_m` | non-negative Decimal or null | No | Only if source unit/meaning is verified. |
| `trunk_girth_cm` | non-negative Decimal or null | No | Only if source unit/meaning is verified. |
| `canopy_type` | text or null | No | Only if present. |
| `source_attributes` | JSON mapping | Yes (can be empty) | Preserve all remaining original source attributes/fields for audit/provenance. |

Target persistence model: `ImportedTreeRecord` (`app/models/imported_tree_record.py`) stores the same normalized fields plus batch identity/fingerprint keys.

## 2. Source-side mapping (TBD — requires file inspection)

| Candidate OpenCity source field | Expected meaning | Target field | Rule / uncertainty |
|---|---|---|---|
| TBD (inspect KML placemark/schema) | Stable row/object identifier | `source_record_key` / `source_tree_id` | Must be confirmed. If absent, use deterministic row ordinal within inspected snapshot and record rule in manifest notes. |
| TBD | Species/local/botanical name | `original_species_name` | Preserve as-is. Do not split into scientific/common unless source provides distinct fields. |
| TBD | Ward/zone/area code | `source_area_code` or `source_area_or_zone` | Preserve original value; do not map to `Area` catalog automatically. |
| TBD | Ward/zone/area name | `source_area_name` or `source_area_or_zone` | Preserve original value. |
| TBD | Latitude / KML geometry | `latitude` / `longitude` / `source_geometry` | KML coordinates are typically lon,lat[,alt] in WGS84; confirm actual order/CRS from file. Store WGS84 decimal degrees only after verified conversion. |
| TBD | Survey/census date | `census_date` | Only map if field exists and date semantics are clear. |
| TBD | Status/condition | `source_status` (or `source_health_status` only if clearly health) | Do not guess semantics. |
| TBD | Height/girth/canopy measurements | `height_m` / `trunk_girth_cm` / `canopy_type` | Confirm units before mapping; reject/flag invalid units. |
| All unmapped source fields | Provenance | `source_attributes` | Preserve every source field not explicitly mapped. |

## 3. Fields that must NOT be invented or auto-mapped

- `tree_code` (manual Tree model) — not applicable to imported records.
- `species_id` / `area_id` — only reviewed catalog mappings; default null.
- `date_recorded` (manual Tree model) — not applicable; imported records use `census_date` when present.
- Missing coordinates — leave null/null pair; never geocode or synthesize.
- Missing census date — leave null; never use import time.
- Health normalization — do not map unknown status values to `healthy/diseased/dead/unknown`.
- Cross-source IDs — do not map OpenCity IDs to KSRSAC `KGISTreeID`/`OBJECTID`.

## 4. KSRSAC fields are not OpenCity fields (do not assume)

`KSRSAC_DATASET_ANALYSIS.md` confirms KSRSAC layer 18 fields (`OBJECTID`, `KGISTreeID`, `TreeName`, `WardNumber`, `DepartmentCode`, `KGISCode`, `KGISVillageID`, `Status`, `SHAPE`). These are **KSRSAC-specific** and must not be assumed for OpenCity KML/KMZ/ZIP resources. The older `DATASET_ANALYSIS.md` mentions secondary unverified claims about an OpenCity July 2026 resource containing `OBJECTID`, `KGISTreeID`, `TreeName`, `WardNumber`; that remains unverified and may reflect a different export/schema than other OpenCity resources.

## 5. Inspection checklist to finalize mapping

For each candidate OpenCity resource:
1. List archive members and select allow-listed data members.
2. Extract field names / KML schema (`Schema`, `ExtendedData`, `SimpleData`) from actual file.
3. Identify row identity field(s) and duplication behavior.
4. Confirm geometry encoding and CRS (KML expected WGS84 long/lat/alt; verify).
5. Confirm date fields and semantic meaning.
6. Produce a resource-specific mapping table with: source field, example value, target field, transform, reject condition, provenance note.
7. Add fixture-based parser tests using a small sanitized sample extracted from the real file (only after license/permission is confirmed).
