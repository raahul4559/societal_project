# TreeTrack data-import domain design

**Stage:** 1 — design and preparation; Stage 3 — integrity safeguards; Stage 3.2 — manifest and lifecycle hardening
**Status:** Domain models, source inspection manifests, integrity checks, and idempotent persistence helpers are implemented. No import route, concrete parser, service client, source seed row, or data ingestion is enabled.

## Design boundary

The existing `Tree` model remains the manually managed inventory. Imported source rows use a separate append-only, batch-scoped model so they do not have to invent TreeTrack species/area catalog entries, `tree_code` values, or `date_recorded` values. Existing tree CRUD, reports, dashboard totals, and the current map endpoint continue to query only `Tree`.

OpenCity and KSRSAC are separate `DataSource` entries with independent adapters, snapshot identities, license state, and mappings. The original OpenCity archive and its terms remain unverified. KSRSAC ingestion and public display remain disabled unless an authorized administrator records verified permission and enables the corresponding source flags. There is no KSRSAC network client in this stage.

## Relational schema

All tables use the repository's `IdMixin` and UTC timestamp conventions where applicable. Foreign keys from imported rows to manually managed `Species`/`Area` are optional; these links are only for reviewed catalog mappings. Raw source labels remain available if a mapping is absent or later removed.

### `data_sources`

One row describes a separately governed source.

| Column | Meaning / rule |
|---|---|
| `code` | Stable internal key, unique (for example `opencity_bbmp` or `ksrsac_bbmp`). Not a source record ID. |
| `name`, `source_type` | Display name and `file`/`rest` adapter family. |
| `publisher`, `source_url` | Source publisher and source landing/service URL, when verified. |
| `license_name`, `license_url`, `reuse_evidence_reference`, `reuse_notes` | License and permission evidence; unknown information stays null or explicitly pending. Store a reference, not confidential permission-document contents. |
| `reuse_status`, `reuse_verified_at`, `reuse_verified_by_id` | `pending`, `approved`, or `denied`; approval requires a verification timestamp, an administrator verifier, and an evidence reference. |
| `ingestion_enabled`, `public_display_enabled` | Both default false. Database checks require approved reuse, a verification timestamp, a verifying administrator, and an evidence reference before either can be enabled. Application services must still check these flags before acting. |

`DataSource` has many `ImportBatch` rows. It is not deleted while batches refer to it.

### `import_batches`

One row represents an uploaded source snapshot or a bounded REST extraction attempt and is bound to exactly one finalized `SourceInspectionManifest`.

| Column group | Meaning / rule |
|---|---|
| Source and operator | Required `source_id` and `uploaded_by_id`; both are protected by `RESTRICT` foreign keys. |
| Input provenance | `original_filename` is display-only, `storage_key` is a unique opaque private-storage key, and `source_version` is nullable. Never use a supplied filename as a filesystem path. |
| Snapshot | `snapshot_key` is a required lowercase SHA-256 digest copied from the finalized inspection. It is unique with `source_id`; exact reuploads resolve to the existing snapshot. A composite database foreign key binds manifest ID, source, snapshot, and expected count. The current finalization service is file-backed and uses the untouched file SHA-256 as both file and snapshot identity. |
| Source dates | `source_published_on`, `census_start_date`, `census_end_date` are nullable. A database check rejects reversed census ranges. Import time is not a substitute. |
| Inspection metadata | `source_metadata` is JSON for detected format, fields, CRS, service layer/version, and other verified metadata. |
| Lifecycle and counters | `expected_record_count` is derived from the manifest's `total_source_records`, not caller-supplied. `validated_record_count`, `imported_record_count`, and `rejected_record_count` account for every source record. `duplicate_count` is derived from distinct persisted canonical duplicate issue keys and may include warning-level duplicates that were retained. |

The batch has many imported records and validation issues. Deleting a batch with dependent rows is restricted; failed/incomplete batches are retained for audit rather than silently removed.

ORM flush validation enforces the authoritative transition graph, including direct ORM status assignments. New batches must start `uploaded`; entering `importing` must use `confirm_import_batch()`, which recomputes the original file fingerprint and checks the supplied snapshot key. SQLAlchemy version columns reject stale ORM updates.

ORM guards do not protect against arbitrary SQL updates to `import_batches.status`; lifecycle transition triggers are not installed. Completed-batch visibility still independently checks the manifest, counters, persisted records, rejected issues, and duplicate issue count.

### `source_inspection_manifests`

One immutable manifest captures a completed inspection of one file-backed source snapshot:

| Column group | Meaning / rule |
|---|---|
| File provenance | `original_filename`, `file_sha256`, and `file_size_bytes` describe the original file. The filename is metadata, never a storage path. The current snapshot identity is the file SHA-256. |
| Record accounting | `total_source_records` is derived by consuming the complete parser candidate stream; each candidate is classified exactly once into `accepted_candidate_count` or `rejected_candidate_count`. Total equals accepted plus rejected, including malformed/rejected candidates. |
| Inspection provenance | `parser_version`, `adapter_version`, `inspected_at`, and `status` record the inspection operation. Only finalized manifests can be bound to a batch. A failed/incomplete candidate iterator creates no finalized manifest. |

`create_finalized_inspection_manifest()` consumes the entire candidate iterator and hashes the file before and after the operation. It refuses to finalize if parsing raises, an outcome is not explicitly accepted/rejected, or the file changes during inspection. A finalized manifest cannot be updated or deleted through the ORM; the additive migration also installs MySQL/SQLite triggers that reject direct SQL update/delete attempts against finalized manifests. An import batch has a unique manifest FK plus a composite FK binding manifest ID, source, snapshot, and total count.

### `imported_tree_records`

One accepted, normalized source row, linked to exactly one batch.

| Column group | Meaning / rule |
|---|---|
| Row identity | `source_record_key` is the adapter's row key and is unique within a batch. `identity_key` is a unique SHA-256 of `(source code, snapshot key, source record key)`, preventing a repeated source row from being inserted twice for the same snapshot. `record_fingerprint` is indexed for duplicate-candidate detection but is deliberately not unique. |
| Original source identity | `source_tree_id` preserves the source's advertised tree identifier verbatim and is deliberately **not unique**. KSRSAC's duplicate `KGISTreeID` values are preserved. |
| Species and area | `original_species_name`, optional `normalized_species_name`, `source_area_code`, `source_area_name`, and `source_area_or_zone`. `species_id` and `area_id` are nullable reviewed mappings; deleting a catalog row sets only that optional link to null, not the source labels. |
| Location | Nullable WGS84 `latitude`/`longitude` (`NUMERIC(12,9)`), source CRS, and original geometry JSON. Coordinates must both be null or both present, and WGS84 ranges are checked in both Python and SQL. A missing location is never synthesized. |
| Date and observations | Nullable `census_date`, `source_status`, source/normalized health status, nullable height, trunk girth, and canopy type. Non-negative measurement checks apply. The adapter may populate a normalized field only when source semantics support it. |
| Provenance | `source_attributes` JSON retains the source's available attributes; `imported_at` records TreeTrack ingestion time, not survey time. |

The batch relationship is `RESTRICT`; optional species/area references use `SET NULL`. The model has indexes for batch, source ID, record fingerprint, normalized species, area/zone, source/health status, and coordinates. Performance and indexing must be rechecked against actual query plans and MySQL limits before handling large snapshots.

### `import_validation_issues`

One row records a validation warning, rejection, or duplicate/conflict finding:

- Required batch FK, severity (`error` or `warning`), stable issue `code`, and human-readable `message`.
- A stable issue identity unique within the batch makes retrying a chunk idempotent. Error-severity issues require a non-blank source row key so rejected source rows can be accounted for.
- Optional one-based row number, field name, duplicate target row key, and a bounded value excerpt.
- The full original input remains in protected raw storage; this table does not duplicate entire source rows.
- Batch/severity and batch/row indexes support history and error-report views.

## Normalized record and adapter contracts

`NormalizedTreeRecord` in `app/services/importing/contracts.py` is the source-independent row contract. It preserves source-local identity and original species/area/status values, can carry verified normalized values, and permits absent coordinates/dates without filling them. Coordinates, when present, are finite WGS84 decimal degrees and must occur as a pair. It carries source CRS, source geometry, source attributes, and optional measurements. Its `content_fingerprint` is deterministic over source content; `source_identity_key()` is deterministic over source, snapshot, and row identity.

`SourceInspection` records verified fields, format, CRS, counts, dates, version, notes, and snapshot key. `InspectionCandidateResult` carries one parser outcome into the manifest counter. `ImportIssueData` is the in-memory counterpart of a persisted validation issue.

### OpenCity file adapter

The `OpenCityFileAdapter` protocol separates:

1. `inspect_file(path)`: inspect the untouched publisher file/archive, enumerate safe members, determine actual format/fields/CRS and metadata, and produce a snapshot fingerprint.
2. `iter_records(path, inspection)`: stream records into `NormalizedTreeRecord` without changing the source values.

No concrete parser is selected until the original archive and license are available and inspected. ZIP/KMZ extraction must reject absolute paths, `..` traversal, symlinks, excessive entry counts, oversized expanded data, and unsupported members; only allow-listed content types may be read. Raw input and clean/rejected outputs remain separate.

### KSRSAC GeoJSON file adapter

`KSRSACGeoJSONFileAdapter` reads a FeatureCollection incrementally and fingerprints the original file. It maps `OBJECTID` to the stable source-row key, preserves `KGISTreeID` as the source tree ID, `TreeName` as the original species label, `WardNumber` as a source area code, and `Status` as an unnormalized source status. Point coordinates use the GeoJSON longitude/latitude default (`OGC:CRS84`); all original properties and the point geometry are retained.

The adapter deliberately does not infer a census date, create species or ward catalog entries, or map `Status` to tree health. It rejects explicit CRS metadata it cannot verify and cannot normalize non-Point geometries. This parser does not create import batches, write database rows, activate a source, or expose records on the map; the permission gate and remaining import workflow are still required.

### KSRSAC REST adapter

The `KSRSACRestAdapter` protocol separates:

1. `inspect_layer()`: inspect only the authorized layer metadata.
2. `iter_records(inspection)`: read bounded, ordered pages and retain the service row identity, original `KGISTreeID`, raw `TreeName`, status, source CRS, and geometry.

The app must call `require_source_ingestion()` before adapter-driven ingestion and `require_source_public_display()` before exposing imported rows. Both permission state and enable flags are required. No REST adapter implementation calls this protocol, and no KSRSAC endpoint is queried by TreeTrack.

## Duplicate detection and idempotency

1. **Repeated import of the same snapshot:** compare `DataSource` plus the 64-character snapshot key. A completed exact snapshot is reported as already imported; a failed batch can be explicitly retried in place. The unique constraint is the final race-safe guard.
2. **Repeated row key inside a snapshot:** use the batch/source-row unique constraint. Record a validation issue rather than silently dropping a conflicting row.
3. **Repeated source tree ID:** preserve every source row and report a duplicate/conflict. Never make `source_tree_id` unique. For KSRSAC, use `OBJECTID` as the row key if verified by that adapter; retain `KGISTreeID` separately.
4. **Canonical duplicate issues:** use `duplicate_source_record` with distinct `source_record_key` and `duplicate_of_record_key` values. `duplicate_count` is derived from distinct persisted `issue_key` values for this code. Retrying the same issue does not increment it; warning duplicates may remain accepted and are not counted as rejected unless an error issue also rejects that row.
5. **Exact-content duplicates with different row keys:** compare `record_fingerprint` and report candidates. Do not automatically merge unless a source-specific, reviewed rule establishes equivalence.
6. **Cross-source matches:** do not deduplicate across OpenCity and KSRSAC using IDs, coordinates, or names alone. Any future match is an explicit reconciliation decision, with both source records and provenance retained.

If a source has no stable row identifier, the adapter may derive a row key from the original snapshot identity and source row ordinal. That key is import bookkeeping, not a fabricated tree ID or source attribute.

`persist_normalized_record()` resumes a failed batch by checking the existing batch/row key. It skips an exact identity, source fingerprint, and catalog mapping match without incrementing counters again. A changed row or mapping raises `ImportRetryConflict`; it is not silently overwritten. `persist_validation_issue_once()` uses a batch-local issue key to avoid duplicate issues and increments rejected/validated counts once per rejected source row. Both helpers lock the batch row and require the source ingestion permission gate.

## Batch lifecycle and incomplete-batch behavior

Allowed transitions:

```text
uploaded -> validating -> ready_for_confirmation -> importing -> completed
     |           |                 |                      |
     +-----------+-----------------+-----------------------> failed
failed -> validating  (explicit retry of the same batch)
ready_for_confirmation -> validating (re-preview before confirmation)
```

`completed` is terminal. Confirmation time is recorded when import starts; start and completion timestamps are set by lifecycle transitions. A snapshot key is required before confirmation/import and a completed batch must have `completed_at`.

Completion requires all of the following:

- A finalized manifest matches the batch's source, snapshot, and expected count.
- `expected_record_count == validated_record_count`.
- `validated_record_count == imported_record_count + rejected_record_count`.
- `imported_record_count <= accepted_candidate_count` and
  `rejected_record_count >= rejected_candidate_count`.
- Persisted imported rows equal `imported_record_count`.
- Distinct source row keys with error-severity validation issues equal `rejected_record_count`; rejected keys cannot also be persisted as accepted rows.
- `duplicate_count` exactly equals the distinct canonical duplicate issue keys.

Completion is checked by `transition_to("completed")` and by a SQLAlchemy `after_flush_postexec` guard, including direct ORM status assignment. The database checks count arithmetic and the composite FK ties expected count to its manifest. The display query independently rechecks persisted record, issue, and manifest counts. This blocks an incomplete or inconsistent ORM-persisted batch from becoming visible.

**Database limitation:** the transition graph is an ORM flush invariant with optimistic versioning, not a MySQL trigger. Privileged raw SQL or SQLAlchemy bulk operations can still assign an otherwise allowed status directly; the database status check and completed-batch read query do not enforce the complete legal transition graph. Do not advance lifecycle status outside the ORM transition service. Finalized-manifest semantic completeness likewise depends on the trusted inspection service; database checks enforce static count/fingerprint invariants, not that a parser actually exhausted the source.

**Visibility invariant:** map, dashboard, and report queries include rows only from a `completed` batch whose counters and persisted rows/issues reconcile. An `uploaded`, `validating`, `ready_for_confirmation`, `importing`, or `failed` batch is never partially visible. The prior completed snapshot remains available while a new batch is processed.

Import workers write bounded chunks under the new batch ID. Each chunk is transactional; a failure rolls back the current chunk and marks the batch failed, retaining its earlier staged rows and issues for diagnosis. Those staged rows remain hidden. A retry is explicit and idempotent by batch/source-row identity. Stale `validating` or `importing` batches require reconciliation to `failed`; they are not auto-completed or silently deleted. No destructive cleanup is included in Stage 1.

## Stage-1 scope and deferred work

Implemented in Stage 1: model definitions and constraints, normalized record/inspection/issue contracts, permission-gate helpers, and this design specification.

Implemented in Stage 3: explicit row-accounting fields and completion reconciliation; SQL-side visibility checks; non-blank permission-evidence constraints; batch-local issue identities; and idempotent record/issue persistence helpers for retrying partial batches.

Implemented in Stage 3.2: immutable file inspection manifests and batch binding; expected counts derived from full-stream inspection; file/snapshot fingerprint verification before confirmation; ORM flush-bound transition enforcement with optimistic versioning; canonical duplicate issue counting and completion reconciliation.

Not implemented: import routes or pages, archive/KMZ parsing, adapter-driven batch processing, remote KSRSAC requests, map/dashboard/report integration, source seed rows, real-data import, or migration execution. A streaming parser exists for the supplied KSRSAC GeoJSON format only; it is not an ingestion workflow. The additive Alembic revision was not applied by this task. The actual persistent database migration state was not queried and remains unknown.
