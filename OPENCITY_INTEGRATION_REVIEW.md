# OpenCity integration review (Phases 1-3)

**Date:** 2026-12-14
**Scope:** Inspection and design only. No code, schema, migration, route, parser, or frontend changes were implemented.

## 1. What was inspected

- Project structure and runtime wiring: `app/__init__.py`, `config.py`, `run.py`, blueprints, templates/static layout.
- Import architecture docs: `docs/data-import-architecture.md`, `DATASET_ANALYSIS.md`, `KSRSAC_DATASET_ANALYSIS.md`, `IMPORT_ARCHITECTURE_REVIEW.md`, `STAGE3_INTEGRITY_AUDIT.md`, `STAGE3_2_CHANGELOG.md`, `README.md`.
- Import domain code: `app/import_constants.py`, `app/models/data_source.py`, `app/models/import_batch.py`, `app/models/source_inspection_manifest.py`, `app/models/imported_tree_record.py`, `app/models/import_validation_issue.py`, `app/models/import_integrity_events.py`, `app/services/importing/{contracts,inspection,integrity,persistence,policy,queries}.py`.
- Migrations: `migrations/versions/4f7c2d8a1b60_add_import_domain_tables.py`, `migrations/versions/c0d8c3a9f521_add_source_inspection_manifests.py` (and prior chain context).
- Tests: `tests/test_import_domain.py` (20 tests; reviewed, not executed in this pass).
- Runtime launch was not completed: the active Python environment has no project virtualenv or Flask/SQLAlchemy dependencies. Dependencies were not installed; no MySQL connection or migration was attempted, and the existing listener on port 5000 was left untouched.
- Git history: recent commits confirm Stage 3/3.2 import-domain work (`3e43f20`, `59d336b`, `4c9b26b`).

## 2. Stage 3.2 review/approval status

**No independent review or explicit approval evidence found** in repository files or git history.

Evidence:
- `STAGE3_2_CHANGELOG.md`: "Stage 4 requires independent review and explicit approval."
- `STAGE3_INTEGRITY_AUDIT.md`: "Stage 4 must wait for independent review and explicit approval."
- `docs/data-import-architecture.md` states Stage 3/3.2 components are implemented but no import route/parser/client/source seed/data ingestion is enabled.
- Git commits show implementation messages only; no PR/reviewer sign-off/approval tag.

**Gate decision:** Phases 1-3 only. No Stage 4 implementation started.

## 3. OpenCity dataset access result

| Resource | Access attempt (2026-12-14) | Result |
|---|---|---|
| https://data.opencity.in/dataset/bengaluru-tree-census-data | `web_fetch` | HTTP 403; no access-restriction workaround attempted |
| CKAN API / direct resource download endpoints | Not probed in this pass | Earlier in-repo analysis records a prior metadata-endpoint failure; not independently rechecked |
| Repository tracked files | `git ls-files` | No OpenCity source data file listed; ignored/untracked locations were not exhaustively searched |

No download URL was probed after the landing page returned 403. No actual file contents were inspected. Field names, CRS, geometry, per-file record counts, null/duplicate/coordinate quality, and license terms remain unverified.

## 4. Catalogue metadata observed (unverified)

From search-indexed catalogue snippets (not file inspection): OpenCity "Bengaluru Tree Census Data" contains BBMP tree census resources including zone-wise KMLs (e.g. West Zone Jan 2025, 11.2 MiB; RR Nagar Jan 2025, 62.4 MiB; East Zone Nov 2024 KML) and citywide snapshots (April 2025 KMZ, 5,92,000 trees claimed; July 2025 KMZ, 6,83,500 claimed; July 2026 ZIP, 7,02,000 claimed, "enumerated so far"). Some snippets show "Other (Public Domain)". All counts/dates/licenses are catalogue claims until verified against downloaded originals and license pages.

## 5. Architecture compatibility

The existing import architecture is compatible with a future OpenCity file adapter:
- `OpenCityFileAdapter` protocol already exists (`inspect_file`, `iter_records`).
- File-backed manifest/fingerprint/confirmation flow exists (`inspection.py`).
- Normalized contract and idempotent persistence exist (`contracts.py`, `persistence.py`).
- Permission, lifecycle, integrity, and display-boundary controls exist (`policy.py`, `import_batch.py`, `integrity.py`, `import_integrity_events.py`, `queries.py`).
- Manual `Tree` inventory remains separate; no imported-record consumer exists in map/dashboard/reports.

Gaps for actual OpenCity integration (not implemented): safe archive/KML/KMZ parser, concrete adapter, storage/orchestration service, admin upload/preview/confirm workflow, real-data fixtures/tests, and verified source governance record.

## 6. Risks and safeguards

| Risk | Impact | Safeguard |
|---|---|---|
| Unverified license/terms | Legal/reuse exposure | Keep ingestion/public display disabled; record verified evidence before enabling. |
| Cloudflare-blocked source access | Cannot confirm schema/counts/quality | Do not implement parser blindly; inspect downloaded original first. |
| Multiple snapshots/zone overlaps | Duplicate/ inflated counts | Treat each resource as separate snapshot; never auto-merge. |
| Schema drift across resources | Parser breakage/silent mis-mapping | Resource-specific inspection + mapping + fixtures. |
| Missing/duplicate source IDs | Bad dedupe or data loss | Preserve raw IDs; deterministic row key rule; canonical duplicate issues. |
| Invalid/missing coordinates | Bad map points | Accept only valid WGS84 lat/lon pairs; preserve nulls; never synthesize. |
| Unknown status/date semantics | False analytics | Preserve original values; do not normalize without evidence. |
| Large KML/ZIP inputs | Memory/zip-slip/resource exhaustion | Stream parsing, member allow-list, size/count limits, safe extraction. |
| Stage 3.2 unreviewed | Integrity assumptions may be wrong | Require independent review before Stage 4. |
| Direct SQL lifecycle bypass (known limitation) | Inconsistent state if bypassed | Use ORM transition services only; keep SQL reconciliation checks. |

## 7. Blockers

1. **Independent review/approval for Stage 3.2** — required by project docs; no evidence found.
2. **OpenCity file access blocked by Cloudflare challenge** — cannot download/inspect actual resources.
3. **License/permission not verified** — cannot enable ingestion/public display.
4. **Actual field schema unknown** — cannot finalize mapping or parser.

## 8. Recommended next step

1. Obtain independent review/approval of Stage 3.2 (or record it in-repo).
2. Download the selected original OpenCity resource(s) outside the blocked path and place them unchanged under a local `data/raw/` (not committed until license is clear) with checksums.
3. Re-run Phase 2 on the actual files: enumerate members, confirm format/CRS/fields/counts/duplicates/coordinates/dates/license.
4. Update `OPENCITY_FIELD_MAPPING.md` with real source fields and then propose the smallest Stage 4 implementation (adapter + tests) for approval.
