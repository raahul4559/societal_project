# TreeTrack Import Architecture Review

**Review date:** 2026-12-10
**Scope:** Read-only review of the import-domain models, migration, permission helpers, normalized contracts, and existing application compatibility.
**Database access:** No persistent database connection or migration execution was performed.
**Follow-up:** The Stage 3 implementation status is recorded at the end of this report; findings above describe the original review state.

## Executive summary

The new schema is additive and keeps imported source rows separate from manually managed `Tree` records. The migration follows the current Alembic revision chain, creates referenced tables in dependency order, and drops them in reverse order. Existing Tree CRUD, map, dashboard, reports, and seed code continue to operate on `Tree`; the full existing and new test suite passed using its SQLite test configurations.

There are no import routes or KSRSAC client implementations in the application, and no existing route directly exposes imported records. Source ingestion and display flags default to disabled. However, the current lifecycle does not guarantee that a batch marked `completed` is actually complete, and failed-batch retry semantics are not yet sufficient for partially committed batches. The display query also treats empty permission evidence as present if the database is changed without ORM validators.

**Recommendation:** Do not implement import workers or expose imported records until the completion invariant and retry behavior are specified and tested. Keep KSRSAC disabled until reuse permission is independently verified. The migration appears suitable for MySQL 8.0.16 or later, subject to checking the target server version and table charset/row format.

## 1. Review findings

### Models and relationships

- `DataSource` has a unique source code, a constrained source type and reuse status, and a verifier foreign key to `admins`. Its ingestion/display flags default to false. Normal ORM assignments validate required text and permission evidence.
- `ImportBatch` references `DataSource` and `Admin` with `RESTRICT` deletion behavior. It has a unique `(source_id, snapshot_key)` constraint, unique storage key, status/count/date checks, and a `(source_id, status)` index.
- `ImportedTreeRecord` references its batch with `RESTRICT` and optional reviewed `Species`/`Area` mappings with `SET NULL`. It preserves source IDs without making them unique, enforces one record key per batch, and stores a unique identity digest and a non-unique fingerprint index. Nullable paired coordinates and non-negative measurements have application and database validation.
- `ImportValidationIssue` is batch-scoped, has severity and positive-row checks, and indexes batch/severity and batch/row.
- Imported records remain separate from `Tree`; no model relationship or query merges them into manually managed inventory.

### Lifecycle and source identity

The allowed transition graph is implemented in `ImportBatch.transition_to()`. Snapshot hashes are validated, same-source/same-snapshot batches are unique, and source-row identity includes source code, snapshot hash, and row key. Duplicate source tree IDs are deliberately allowed, which matches the need to preserve repeated source identifiers as separate source rows.

The identity design correctly distinguishes different source codes and snapshots. A newer snapshot therefore has a different identity even when it repeats source IDs. The source code itself is mutable, though; changing it changes derived identities. Treat source codes as immutable after first use or derive identity from the stable `DataSource.id`.

### Migration review

- Revision `4f7c2d8a1b60` correctly follows `96534a9d93b8`; the inspected chain is linear from the initial revision through this revision.
- Upgrade order is valid: sources, batches, records, then issues. The downgrade removes issues, records, batches, and sources in reverse dependency order.
- Foreign-key targets exist before use, and child foreign-key types match the referenced MySQL unsigned `BIGINT` IDs.
- Named unique constraints, checks, and indexes in the migration match the model definitions. Indexes are explicitly removed before their tables are dropped.
- No migration was executed. Test `db.create_all()` coverage validates ORM-generated SQLite schemas, not Alembic migration execution against MySQL.

## 2. Critical issues and recommended corrections

| ID | Severity | Finding | Recommended correction |
|---|---|---|---|
| R1 | High | A batch can be marked `completed` without proving that all expected valid records were imported. `transition_to("completed")` sets a timestamp but does not validate counters, persisted record counts, unresolved errors, or completion of all work. The visibility helper exposes every record from any completed batch. The current visibility test even transitions a batch containing a record with zero valid/imported counts to completed and then expects it to be visible. | Define precise counter semantics and enforce completion in the import service: compare expected accepted rows with persisted rows, reject unresolved import errors, and only transition after all chunks succeed. Add tests proving a partial batch cannot become visible. Keep the query’s completed-batch filter as a second boundary. |
| R2 | Medium | A failed batch is retried in place, while prior committed rows remain protected by unique `(import_batch_id, source_record_key)` and `identity_key` constraints. Reprocessing from the beginning will collide unless a future importer explicitly recognizes and verifies already persisted rows. The current code has no retry worker or conflict-resolution behavior. | Specify retry semantics before implementation. For example, resume by validating existing row identities and fingerprints and skipping exact matches, failing on mismatches, and making issue recording idempotent; alternatively model each retry as a distinct attempt. Test retries after at least one committed chunk. |
| R3 | Medium | Permission evidence is checked for non-NULL, not non-empty. ORM validation strips empty text, but database constraints and `displayable_imported_records_statement()` accept `""` (and whitespace) when permission flags and other evidence fields are set through a bulk/direct database update. The Python permission helper rejects the empty value, but the display query does not use it. | Enforce non-blank evidence in the database constraint and in the display query, in addition to ORM validation. Add a test that bypasses ORM validators with a SQL-level update/insert and confirms the record remains hidden. |
| R4 | Medium | The database constrains status values but not transition order. Direct assignment or a bulk update can bypass `transition_to()`; only the completed timestamp check prevents some invalid states. | Ensure all future status changes go through a single service boundary and test invalid transitions there. If database-level transition enforcement is required, use a dedicated state-transition mechanism rather than relying on an enum check alone. |
| R5 | Low | Snapshot-derived identity uses mutable `DataSource.code`, rather than the stable source row ID. | Make source codes immutable once batches exist, or derive identity from the stable source primary key and snapshot/row key. |

These are design and integrity findings, not evidence of an existing public-route exploit: there is currently no import endpoint or route that reads imported records.

## 3. Permission and security assessment

- Both source flags default false. No KSRSAC source configuration, ingestion client, or import route was found.
- `require_source_ingestion()` and `require_source_public_display()` fail closed unless reuse is approved and has a verifier, timestamp, and evidence reference; each also requires its corresponding enable flag.
- `displayable_imported_records_statement()` checks completed status, approved reuse, verifier/timestamp/evidence presence, and public-display enablement in SQL. It is the only imported-record read helper found.
- Existing application routes are protected by the application-wide administrator check. No route currently queries the imported-record helper or returns imported records, so there is no present API route bypass.
- The empty-evidence discrepancy (R3) is a defense-in-depth gap if future code uses bulk updates or data is changed outside normal ORM assignments. The helper and database check should be aligned before that read path is used.
- No uploaded-file processing, archive extraction, REST fetching, or import API exists in this stage; those security surfaces were not testable.

## 4. Duplicate, snapshot, and incomplete-batch scenarios

| Scenario | Current design result | Assessment |
|---|---|---|
| Same source ID in different sources | Source code participates in identity; source IDs are not globally unique. | Correctly isolated, provided source codes remain stable. |
| Duplicate source IDs within one source | `source_tree_id` is non-unique; distinct row keys can preserve both rows and an issue can record the duplicate. | Correct for sources with a stable row key; duplicate detection itself is not implemented yet. |
| Same source and same snapshot | Unique `(source_id, snapshot_key)` prevents a second batch. | Supports idempotent lookup, but application behavior for returning the existing batch is not implemented. |
| Newer snapshot with repeated source IDs | Snapshot participates in identity, so rows are distinct. | Correct; no existing rows are overwritten. |
| Failed import with no persisted rows | Failed batch can transition back to validating. | Supported by the state graph. |
| Failed import with previously committed chunks | Rows remain in the failed batch; replay can violate record uniqueness. | Retry behavior is underspecified (R2). |
| Partial batch | Non-completed status is hidden by the query. | Safe only while status accurately represents completion; completion currently lacks count/record validation (R1). |

The tests cover permission defaults, normal ORM permission checks, state transitions, duplicate source IDs with distinct row keys, same-snapshot uniqueness, identity/fingerprint stability, coordinate constraints, and visibility filtering. They do not cover a retry after partial persistence, mismatched fingerprints on retry, SQL-level permission bypass, cross-source database rows, or completion with inconsistent counts.

## 5. MySQL compatibility

- MySQL ID and foreign-key columns use unsigned `BIGINT` consistently with the existing schema.
- The migration uses MySQL-compatible `JSON`, `NUMERIC`, foreign keys, and named constraints. JSON requires MySQL 5.7.8 or later.
- MySQL versions before 8.0.16 parse but do not enforce `CHECK` constraints. Because several data-integrity and permission rules rely on checks, the deployment baseline should be MySQL 8.0.16 or later; the actual server version was not queried.
- The unique key on `(import_batch_id, source_record_key)` contains a 512-character `VARCHAR` plus the batch ID. With `utf8mb4`, this is approximately 2,056 key bytes, within the usual 3,072-byte InnoDB key limit for modern configurations, but it should be checked against the target charset and row format.
- Model and migration use ORM/Python-side timestamp defaults rather than SQL server defaults, consistent with the existing `TimestampMixin` pattern. Inserts are expected through the ORM unless server defaults are added explicitly.
- SQLite unit tests do not establish MySQL check-constraint enforcement, DDL behavior, index-size acceptance, or migration success. No persistent MySQL access was made.

## 6. Existing application compatibility

The existing Tree CRUD, map endpoint, dashboard analytics, report queries/CSV export, and demo seed continue to read and write `Tree`, `Species`, `Area`, and `TreeObservation` only. No changes were found in those feature paths as part of this review, and no import-domain route was registered. This preserves current behavior but also means imported records are not yet reflected in the map, dashboard, or reports.

The full test suite includes the Tree inventory, map, dashboard, reports, seed, authentication, catalog, and import-domain tests. All passed in the project virtual environment using the SQLite configurations declared by the tests.

## 7. Test results

| Test | Expected | Actual | Status |
|---|---|---|---|
| `.venv/bin/python -m unittest discover -s tests -v` | Run all tests without connecting to persistent MySQL | 37 tests ran; all passed. A pre-existing WTForms tuple-choice deprecation warning was emitted. | PASS |
| Alembic migration execution | Not allowed by task restrictions | Not run. | NOT RUN |
| Persistent MySQL connectivity | Not allowed by task restrictions | Not accessed. | NOT RUN |
| `pytest -q` | Alternative test runner | The global pytest executable used Python 3.14, outside the project environment. With `PYTHONPATH=.` it reached the app but lacked Flask-Login; the project virtual environment has no pytest module. No packages were installed. | ENVIRONMENT LIMITATION |

## 8. Final recommendation

The migration structure and separation from manual inventory are sound, and current application compatibility is preserved. Keep all import and display functionality disabled while the source permissions remain unresolved.

Before implementing the importer, address R1 and R2, align empty-evidence validation across ORM/database/query layers (R3), and document the required MySQL version. Then add focused tests for completion count invariants, partial-chunk retry, and SQL-level permission checks. No corrections were made during this review; implementation requires approval.

## Stage 3 follow-up

The approved integrity corrections were implemented after this review:

- **R1 — Completion integrity:** batches now track expected, validated, imported, and rejected record counts. Completion checks count arithmetic, persisted accepted rows, distinct rejected-row issues, and overlap; the database enforces count arithmetic, and the display query independently filters batches whose stored counts do not match persisted records/issues.
- **R2 — Partial retry:** record persistence skips an exact existing source row and rejects changed identity, content fingerprint, or catalog mappings. Validation issues have batch-local stable keys, so repeat issues are not inserted or counted twice. These helpers require the batch to be in the appropriate state and require enabled ingestion permission.
- **R3 — Permission evidence:** ORM validation, database checks, and the display query now reject missing or ASCII-whitespace-only evidence.
- Source row keys use a case-sensitive MySQL collation to keep database uniqueness/counting consistent with source identity semantics.

Follow-up verification: **41 tests passed** with the project unittest runner; changed Python files compiled, and SQLAlchemy rendered MySQL DDL for all four import models. No migration was executed and no persistent MySQL database was accessed.

R4 (enforcing the complete legal status-transition graph against direct ORM/database status assignment) and R5 (making source codes immutable) were not part of the three approved corrections. The display query does independently prevent inconsistent completed batches from being exposed. This describes the Stage 3.1 review; the current Stage 3.2 disposition follows.

## Stage 3.2 follow-up — 2026-12-11

The three Stage 3.1 integrity gaps are addressed in the current implementation:

- **Expected-count provenance — resolved:** `SourceInspectionManifest` stores the original filename, SHA-256, byte size, source snapshot identity, total parsed candidates, accepted/rejected candidate counts, parser/adapter versions, inspection time, and status. Finalization consumes the candidate iterator to exhaustion and verifies the file fingerprint before and after the operation. `ImportBatch.expected_record_count` is derived from the finalized manifest, and a composite FK binds the batch's manifest, source, snapshot, and count. Confirmation re-hashes the file and rejects file-size, file-hash, or supplied snapshot mismatches.
- **Lifecycle transitions — resolved for ORM writes:** one transition graph is checked at SQLAlchemy's flush boundary, including direct ORM status assignments. New batches must start `uploaded`; only fingerprint-verified confirmation may enter `importing`; invalid/failed-to-completed transitions fail. Completion is checked again after flush. Optimistic `version_id` handling rejects stale concurrent ORM updates. **Limitation:** privileged/direct SQL can still bypass transition order; no claim is made that ORM checks protect arbitrary SQL. Completed-batch visibility retains its independent reconciliation filter.
- **Duplicate accounting — resolved:** `duplicate_source_record` is the canonical issue code and requires distinct source and target row keys. `duplicate_count` is recomputed from distinct persisted `issue_key` values with this code, is checked during completion and completed-batch visibility, and is stable on exact issue retries. Warning duplicates remain distinct from rejected-record accounting.

### Stage 3.2 validation and migration status

- Focused import-domain SQLite suite: **20 tests passed**.
- Full SQLite unittest suite: **50 tests passed**; one pre-existing WTForms choice deprecation warning was emitted.
- Changed Python files compiled successfully; `git diff --check` passed.
- Alembic graph inspection through Flask-Migrate found one linear head: `c0d8c3a9f521 -> 4f7c2d8a1b60 -> 96534a9d93b8 -> d6a29b9cf90f -> 76d1d37d1584 -> 01d879acbd95`.
- Updated model DDL compiled with SQLAlchemy's MySQL dialect. Finalized-manifest update/delete trigger behavior was exercised against an isolated in-memory SQLite database.
- No migration was executed and no persistent database was queried. **The actual persistent database migration state remains unknown.**

ORM lifecycle validation also does not cover SQLAlchemy bulk DML APIs; use the supported transition/confirmation services for all application status changes.

The new migration refuses to proceed if import batches already exist, because a trustworthy source manifest cannot be reconstructed without the original source files and complete inspection. Downgrade refuses to drop any existing manifests. No records are fabricated or backfilled. Stage 4 remains out of scope pending independent review and approval. The older R5 observation (source-code mutability) was not one of the three Stage 3.2 requirements and remains a separate architecture consideration.
