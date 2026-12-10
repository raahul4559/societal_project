# Stage 3.2 Change Log

**Date:** 2026-12-11
**Scope:** Complete the three Stage 3.1 integrity requirements. No Stage 4 work was started.

## Implemented

- Added immutable `SourceInspectionManifest` provenance, full-stream candidate accounting, before/after file fingerprint checks, finalized-manifest immutability, and confirmation-time file/snapshot verification.
- Bound each import batch to one finalized manifest. Derive and database-bind `expected_record_count` to the manifest's total parsed source-record count.
- Enforced the single batch transition graph on SQLAlchemy ORM flushes, including direct ORM status changes. Require verified confirmation before entering `importing`, reject invalid initial states, verify completion after flush, and use optimistic `version_id` locking for stale ORM writes.
- Added canonical `duplicate_source_record` issue classification. Derive `duplicate_count` from persisted distinct issue identities, reconcile it at completion and visibility, and preserve idempotent retry behavior.
- Added additive Alembic revision `c0d8c3a9f521`. It safely aborts before DDL if existing batches need manifests that cannot be reconstructed from available source evidence.
- Updated architecture and review documentation and added this audit/changelog.

## Exact changed files

- `IMPORT_ARCHITECTURE_REVIEW.md`
- `STAGE3_INTEGRITY_AUDIT.md` (new)
- `STAGE3_2_CHANGELOG.md` (new)
- `app/import_constants.py` (new)
- `app/models/__init__.py`
- `app/models/data_source.py`
- `app/models/import_batch.py`
- `app/models/import_integrity_events.py` (new)
- `app/models/import_validation_issue.py`
- `app/models/source_inspection_manifest.py` (new)
- `app/services/importing/__init__.py`
- `app/services/importing/contracts.py`
- `app/services/importing/inspection.py` (new)
- `app/services/importing/integrity.py`
- `app/services/importing/persistence.py`
- `docs/data-import-architecture.md`
- `migrations/versions/c0d8c3a9f521_add_source_inspection_manifests.py` (new)
- `tests/test_import_domain.py`

## Verification

- `.venv/bin/python -m unittest tests.test_import_domain -v` — **20 passed**.
- `.venv/bin/python -m unittest discover -s tests -v` — **50 passed**. A pre-existing WTForms tuple-choice deprecation warning remains.
- Python compilation of changed Python files — **passed**.
- `git diff --check` — **passed**.
- Flask-Migrate revision graph — one linear head ending at `c0d8c3a9f521`.
- Updated import-domain model DDL — compiled with SQLAlchemy's MySQL dialect.
- SQLite finalized-manifest trigger syntax and update/delete rejection — exercised in an isolated in-memory SQLite database.

No persistent MySQL database was queried, no migration was executed, and no dataset source was accessed.

## Findings and remaining limitations

1. **Expected-count provenance:** resolved through finalized manifest counts, immutable source fingerprint, composite batch binding, and fingerprint-verified confirmation.
2. **Lifecycle transitions:** resolved for ORM flushes, including direct ORM assignments and stale concurrent ORM updates. Direct/bulk SQL can still bypass transition order; the application does not claim otherwise.
3. **Duplicate count:** resolved through canonical issue records, persistence-derived counts, retry idempotency, and completion/visibility reconciliation.

The actual persistent migration state remains **unknown**. The revision chain and migration files were inspected without querying a database. The new migration aborts before DDL if any legacy import batches exist, because inventing or guessing their source inspection manifests would be unsafe. Downgrade refuses to drop any existing manifests. MySQL trigger/DDL behavior has not been validated against a live server; MySQL 8.0.16 or later remains the documented baseline for enforced check constraints.

No upload route, KML/KMZ parser, remote API client, source activation, or actual import was implemented. The manifest API has not yet been exercised against real OpenCity or KSRSAC data. Finalized-manifest semantic completeness depends on the trusted inspection service; static DB checks cannot prove parsing exhaustion and privileged SQL could fabricate a finalized manifest. KSRSAC reuse permission remains unverified. Stage 4 requires independent review and explicit approval.
