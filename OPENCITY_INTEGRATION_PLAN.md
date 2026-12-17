# OpenCity integration plan (design only — no implementation)

**Status:** Proposed design for a future Stage 4+ file-based OpenCity adapter. This document does not authorize implementation.
**Safety gate:** Stage 3.2 has internal audit/changelog/review docs but no independent review/approval evidence was found in repo/git history (checked 2026-12-14). `STAGE3_2_CHANGELOG.md` and `STAGE3_INTEGRITY_AUDIT.md` explicitly require independent review and explicit approval before Stage 4. Do not implement upload routes, parsers, import execution, DB migrations, or frontend changes until approval is given.

## 1. Preconditions (must be satisfied before coding)

1. Independent review and explicit approval of Stage 3.2.
2. Original OpenCity resource downloaded unchanged; SHA-256, resource ID, publisher metadata, and license/terms recorded.
3. File-level inspection completed (format members, fields, CRS, counts, duplicates, coordinate/date quality).
4. Source-specific field mapping finalized (`OPENCITY_FIELD_MAPPING.md`) from actual inspected fields.
5. A `DataSource` governance record design approved (`code` e.g. `opencity_bbmp`, `source_type='file'`) with reuse evidence; `ingestion_enabled` and `public_display_enabled` remain false until verified/approved.
6. Decision on which resource/snapshot to support first (recommend one citywide snapshot, not mixed zone files).

## 2. Architecture fit (existing extension points)

Use the existing import framework; do not create a parallel one.

| Concern | Existing component | Planned OpenCity use |
|---|---|---|
| Adapter contract | `OpenCityFileAdapter` protocol (`app/services/importing/contracts.py`) | Implement concrete OpenCity adapter class with `source_key`, `inspect_file()`, `iter_records()`. |
| Inspection manifest | `create_finalized_inspection_manifest()` (`inspection.py`) | Stream `InspectionCandidateResult(accepted=bool)` for every source candidate; persist finalized manifest only after full exhaustion and stable file fingerprint. |
| Pre-import confirmation | `confirm_import_batch()` | Re-hash file, verify snapshot key, check ingestion permission, lock batch, transition to `importing`. |
| Record persistence | `persist_normalized_record()` (`persistence.py`) | Idempotent insert/skip/conflict for normalized rows; preserves identity/fingerprint rules. |
| Issue persistence | `persist_validation_issue_once()` | Idempotent validation/duplicate issues; canonical duplicate code `duplicate_source_record`. |
| Permission gate | `require_source_ingestion()` / `require_source_public_display()` (`policy.py`) | Fail closed before inspection-confirm/import and before any future display. |
| Lifecycle | `ImportBatch.transition_to()` / ORM guards / `assert_batch_complete()` | Use existing transitions only; no direct SQL status updates. |
| Display boundary | `displayable_imported_records_statement()` (`queries.py`) | Only future read path for imported records; currently no UI consumer. |
| Domain models | `DataSource`, `SourceInspectionManifest`, `ImportBatch`, `ImportedTreeRecord`, `ImportValidationIssue` | Reuse as-is. No manual `Tree` model changes. |

## 3. Proposed module layout (future)

```text
app/services/importing/
  opencity/
    __init__.py
    adapter.py        # OpenCityFileAdapter implementation
    kml.py            # KML/KMZ member parsing (allow-listed, streaming where possible)
    archive.py        # safe ZIP/KMZ member enumeration/extraction guards
    mapping.py        # source-field -> NormalizedTreeRecord mapping (after inspection)
```

Keep raw upload/storage handling separate from parsing. Do not put import orchestration into route handlers.

## 4. File handling and inspection design

1. **Accept upload as immutable input:** store original file under an opaque private storage key (never use user filename as path). Record original filename, size, SHA-256.
2. **Archive safety (ZIP/KMZ):** reject absolute paths, `..` traversal, symlinks, nested archives unless explicitly supported, oversized entry count, oversized expanded bytes, and unsupported members. Allow-list expected members (`.kml`, maybe documented metadata) after real inspection.
3. **Format detection:** inspect actual members/magic/content; do not trust extension alone. KMZ is ZIP containing KML; ZIP may contain KML/other.
4. **Inspection pass:** `inspect_file()` returns `SourceInspection` with verified `source_key`, `snapshot_key` (file SHA-256), format, CRS, fields, record count (if known after safe scan), dates/notes. For KML, record geometry type and coordinate order assumption only after verification.
5. **Candidate stream:** `iter_records()` / inspection candidate generator yields one outcome per source candidate. Every candidate becomes either accepted normalized record candidate or rejected issue candidate; malformed rows count as rejected, not silently dropped.
6. **Manifest finalization:** call `create_finalized_inspection_manifest()` with the full candidate-results iterator. It computes total/accepted/rejected and refuses finalization on partial iteration or file change.

## 5. Record normalization and validation

For each source candidate:
- Build `source_record_key` from verified stable source ID; if none, use deterministic snapshot+ordinal key (documented).
- Preserve `source_tree_id` and all raw attributes in `source_attributes`.
- Parse coordinates only when present and valid; convert to WGS84 decimal degrees; reject invalid ranges / non-numeric / partial pair.
- Parse census date only with verified format/semantics; invalid dates become validation issues (reject row or field-level policy decided during implementation review).
- Map species/area/status/measurements only when fields exist and semantics are verified.
- Emit `ImportIssueData` for missing required key, malformed coordinates, invalid date, duplicate row key, unsupported geometry, or schema violations.

Deduplication:
- Snapshot dedupe: `DataSource + snapshot_key` unique (`ImportBatch`/manifest constraints).
- Row identity: `source_identity_key(source_code, snapshot_key, source_record_key)` unique.
- Duplicate source tree IDs: preserve rows, emit `duplicate_source_record` issue with distinct source/duplicate keys; do not make source tree ID unique.
- No cross-source/cross-snapshot fuzzy dedupe.

## 6. Batch orchestration (future service/CLI; no route yet)

A future orchestrator (service function or admin-only CLI, then route) should:
1. Resolve approved `DataSource` (OpenCity) and confirm ingestion permission.
2. Store original file and compute fingerprint.
3. Inspect and finalize manifest.
4. Create `ImportBatch` (`uploaded`, bound to manifest, expected count from manifest).
5. Transition to `validating`; parse/validate; persist issues.
6. Transition to `ready_for_confirmation`; show preview/counts/errors.
7. On explicit admin confirmation, call `confirm_import_batch()` (re-fingerprint + permission + lock + transition to `importing`).
8. Persist accepted records in bounded chunks/transactions; on chunk failure mark batch `failed` and retain staged rows/issues for diagnosis.
9. On full accounting, transition to `completed`.
10. Never expose non-completed/incomplete batches.

## 7. Future admin workflow (design target)

1. Admin opens Data Import.
2. Selects OpenCity source (only configured/visible sources).
3. Uploads original dataset file.
4. System stores file immutably and runs inspection.
5. UI shows manifest summary: filename, SHA-256, snapshot key, format, detected fields/CRS, candidate/accepted/rejected counts, warnings.
6. System validates rows and shows preview + validation issues (paged).
7. Admin reviews rejected/duplicate counts and confirms import.
8. System runs confirmed import with progress/status.
9. Batch becomes `completed` only when reconciliation passes.
10. Imported records appear in map/analytics only through `displayable_imported_records_statement()` and only when source is approved + public display enabled.

## 8. Testing plan (for implementation stage)

- Unit tests: archive safety, KML/KMZ member selection, coordinate parsing, date parsing, field mapping, duplicate issue keys, snapshot/identity keys.
- Integration tests (SQLite): manifest finalization, confirmation fingerprint mismatch, idempotent retry, duplicate/conflict handling, fail-closed permissions, completion reconciliation.
- Fixture tests: small sanitized KML/KMZ samples derived from inspected real structure (no real sensitive data committed if restricted).
- Migration/DB tests: only if schema changes are proposed (none expected for adapter-only work); run on MySQL-compatible environment before applying.
- No tests against live OpenCity endpoints.

## 9. Out of scope now

- No upload route/UI.
- No parser implementation.
- No DB migration.
- No source seeding/activation.
- No KSRSAC work.
- No changes to manual `Tree` workflows or existing dashboard/report/map behavior.
