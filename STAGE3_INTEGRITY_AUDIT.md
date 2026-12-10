# Stage 3 Integrity Audit — Stage 3.2

**Date:** 2026-12-11
**Scope:** Immutable source inspection manifests, ORM lifecycle enforcement, duplicate issue accounting, and migration/model compatibility.
**Out of scope:** Stage 4 upload routes, KML/KMZ parsing, dataset imports, source activation, persistent MySQL access, and migration execution.

## Summary

The three integrity findings from the Stage 3.1 audit are addressed in the application and migration design. The import domain remains separate from the manually maintained `Tree` inventory. No Stage 4 implementation or source activation was added.

## 1. Immutable source inspection manifest

`SourceInspectionManifest` stores the original filename, SHA-256, byte size, snapshot identity, total source records, accepted/rejected candidate counts, parser and adapter versions, inspection timestamp, and status.

`create_finalized_inspection_manifest()` consumes an iterator of explicit candidate outcomes. It counts outcomes itself, rejects invalid outcome objects, waits for complete iterator exhaustion, and hashes the source file both before and after the operation. If iteration fails or the file changes, no finalized manifest is created. For the current file-backed contract, `snapshot_key` is derived from and must equal the original file SHA-256.

Each `ImportBatch` has one unique manifest binding. Its expected count is copied from the finalized manifest by ORM flush validation; a composite database FK also binds the manifest ID, source ID, snapshot key, and total source-record count. Confirmation uses `confirm_import_batch()` to re-hash the file, check its size, compare the supplied snapshot key, and fail closed on any mismatch.

Finalized manifests are immutable at the ORM flush boundary. The migration adds MySQL and SQLite update/delete triggers for finalized manifests. Inspection processing/failure statuses exist in the schema, but this Stage 3.2 service persists a manifest only after successful full iteration; a failed/partial iterator leaves no finalized manifest.

## 2. Lifecycle transition enforcement

`IMPORT_BATCH_TRANSITIONS` remains the single authoritative graph. A SQLAlchemy `before_flush` listener validates both `transition_to()` paths and direct ORM status assignments, including initial creation (only `uploaded` is accepted). Entering `importing` additionally requires a successful fingerprint-verified confirmation token. A `version_id` column and SQLAlchemy optimistic versioning reject stale concurrent ORM updates.

Completion continues to require the source manifest, accepted/rejected counts, persisted imported rows, explicit rejection issues, no rejected/accepted row overlap, and exact duplicate issue accounting. The flush-completion guard checks these persisted values after ORM writes, and the completed-batch query independently checks them for visibility.

**Limitation:** ORM validation and SQLAlchemy optimistic locking do not prevent arbitrary direct/bulk SQL from assigning an otherwise schema-valid status. No lifecycle triggers are installed. This limitation is documented; callers must not advance status outside the ORM transition service.

## 3. Duplicate issue accounting

The canonical duplicate issue code is `duplicate_source_record`. It requires distinct source and target row keys. `persist_validation_issue_once()` derives `duplicate_count` from the persisted distinct `issue_key` values with this code; exact retries do not add another issue or increment the count. Completion and completed-batch visibility require the stored count to equal the database-derived duplicate count.

Warning-level duplicate findings may refer to a retained record and therefore do not automatically count as rejected rows. Error-severity issue accounting remains distinct-source-row based and retains the existing no-overlap requirement with accepted imported records.

## 4. Migration chain and compatibility

The added revision is `c0d8c3a9f521`, with parent `4f7c2d8a1b60`. The inspected linear revision chain is:

```text
01d879acbd95
  -> 76d1d37d1584
  -> d6a29b9cf90f
  -> 96534a9d93b8
  -> 4f7c2d8a1b60
  -> c0d8c3a9f521 (head)
```

The migration creates the manifest table before adding batch foreign keys. It adds a non-null one-to-one manifest binding, makes `snapshot_key` non-null, adds `version_id` and its check, removes the old `duplicate_count <= rejected_record_count` check (warning duplicates can be retained), and adds a canonical duplicate-key check/index. Downgrade checks for duplicate counts that cannot satisfy the old constraint rather than silently changing counts.

The migration preflights existing batches and aborts before DDL if any exist. It will not fabricate manifests for rows whose original source file and complete candidate stream are unavailable. Review that preflight before applying this migration to any database.

The ORM and migration definitions use MySQL unsigned `BIGINT` IDs/FKs, named constraints and indexes, and MySQL-compatible JSON-independent manifest fields. MySQL check-constraint enforcement requires MySQL 8.0.16 or later. MySQL trigger creation, InnoDB FK behavior, and final DDL have not been tested against a live MySQL server. Static database constraints cannot prove a parser consumed every source row; semantic manifest completeness depends on the trusted inspection service. A privileged SQL client could insert a fabricated finalized manifest despite the update/delete triggers.

Revision graph inspection was performed through Flask-Migrate only. **No persistent database was queried and no migration was executed. The actual persistent database migration state remains unknown.**

## 5. Verification

| Check | Result |
|---|---|
| Focused import-domain SQLite tests | 20 passed |
| Full SQLite unittest suite | 50 passed; one existing WTForms tuple-choice deprecation warning |
| Python compilation of changed Python files | Passed |
| `git diff --check` | Passed |
| Flask-Migrate heads/history | One expected linear head; no database state query |
| Updated model DDL, SQLAlchemy MySQL dialect | Compiled |
| Finalized-manifest SQLite trigger behavior | Isolated in-memory update/delete rejection checks passed |
| Persistent MySQL access / migration execution | Not performed |

## 6. Findings disposition and limitations

| Original finding | Disposition |
|---|---|
| Expected count was not proven by a complete source inspection | **Resolved** by full-iterator-derived manifest counts, stable file hashing, batch binding, and confirmation fingerprint validation. |
| Lifecycle transitions could be skipped by direct ORM status assignment | **Resolved for ORM flushes**; arbitrary direct SQL remains outside the ORM guarantee and is explicitly documented. |
| `duplicate_count` was caller-managed and not reconciled | **Resolved** by canonical issue classification, persistence-derived count, retry idempotency, and completion/visibility reconciliation. |

No concrete parser or file-upload workflow exists yet, so the manifest API has not been exercised against OpenCity or KSRSAC source records. KSRSAC ingestion and public display remain disabled pending permission verification. Existing source-code mutability (not part of the three Stage 3.2 findings) remains a separate consideration. Stage 4 must wait for independent review and explicit approval.
