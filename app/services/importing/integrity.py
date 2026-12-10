from sqlalchemy import and_, func, or_, select

from app.extensions import db
from app.import_constants import DUPLICATE_ISSUE_CODE
from app.models import (
    ImportBatch,
    ImportValidationIssue,
    ImportedTreeRecord,
    SourceInspectionManifest,
)


class BatchCompletionError(ValueError):
    pass


def _nonblank_source_key_expression():
    source_key = ImportValidationIssue.source_record_key
    for codepoint in (9, 10, 11, 12, 13, 32):
        source_key = func.replace(source_key, func.char(codepoint), "")
    return func.length(source_key) > 0


def fully_accounted_batch_ids_statement():
    record_counts = (
        select(
            ImportedTreeRecord.import_batch_id.label("batch_id"),
            func.count(ImportedTreeRecord.id).label("record_count"),
        )
        .group_by(ImportedTreeRecord.import_batch_id)
        .subquery()
    )
    rejected_counts = (
        select(
            ImportValidationIssue.import_batch_id.label("batch_id"),
            func.count(
                func.distinct(ImportValidationIssue.source_record_key)
            ).label("record_count"),
        )
        .where(ImportValidationIssue.severity == "error")
        .group_by(ImportValidationIssue.import_batch_id)
        .subquery()
    )
    duplicate_counts = (
        select(
            ImportValidationIssue.import_batch_id.label("batch_id"),
            func.count(
                func.distinct(ImportValidationIssue.issue_key)
            ).label("duplicate_count"),
        )
        .where(ImportValidationIssue.code == DUPLICATE_ISSUE_CODE)
        .group_by(ImportValidationIssue.import_batch_id)
        .subquery()
    )
    missing_rejection_keys = (
        select(ImportValidationIssue.import_batch_id)
        .where(
            ImportValidationIssue.severity == "error",
            or_(
                ImportValidationIssue.source_record_key.is_(None),
                _nonblank_source_key_expression().is_(False),
            ),
        )
        .distinct()
    )
    overlapping_rejections = (
        select(ImportValidationIssue.import_batch_id)
        .join(
            ImportedTreeRecord,
            and_(
                ImportedTreeRecord.import_batch_id
                == ImportValidationIssue.import_batch_id,
                ImportedTreeRecord.source_record_key
                == ImportValidationIssue.source_record_key,
            ),
        )
        .where(ImportValidationIssue.severity == "error")
        .distinct()
    )

    return (
        select(ImportBatch.id)
        .join(
            SourceInspectionManifest,
            SourceInspectionManifest.id == ImportBatch.inspection_manifest_id,
        )
        .outerjoin(record_counts, record_counts.c.batch_id == ImportBatch.id)
        .outerjoin(rejected_counts, rejected_counts.c.batch_id == ImportBatch.id)
        .outerjoin(duplicate_counts, duplicate_counts.c.batch_id == ImportBatch.id)
        .where(
            SourceInspectionManifest.status == "finalized",
            ImportBatch.source_id == SourceInspectionManifest.source_id,
            ImportBatch.snapshot_key == SourceInspectionManifest.snapshot_key,
            ImportBatch.expected_record_count
            == SourceInspectionManifest.total_source_records,
            ImportBatch.imported_record_count
            <= SourceInspectionManifest.accepted_candidate_count,
            ImportBatch.rejected_record_count
            >= SourceInspectionManifest.rejected_candidate_count,
            ImportBatch.expected_record_count == ImportBatch.validated_record_count,
            ImportBatch.validated_record_count
            == ImportBatch.imported_record_count + ImportBatch.rejected_record_count,
            ImportBatch.imported_record_count
            == func.coalesce(record_counts.c.record_count, 0),
            ImportBatch.rejected_record_count
            == func.coalesce(rejected_counts.c.record_count, 0),
            ImportBatch.duplicate_count
            == func.coalesce(duplicate_counts.c.duplicate_count, 0),
            ImportBatch.id.not_in(missing_rejection_keys),
            ImportBatch.id.not_in(overlapping_rejections),
        )
    )


def assert_batch_complete(batch, *, session=None):
    session = session or db.session
    if batch.id is None:
        raise BatchCompletionError("A persisted batch is required for completion.")
    if batch.status != "importing":
        raise BatchCompletionError("Only an importing batch can be completed.")

    session.flush()
    batch_id = session.scalar(
        select(ImportBatch.id)
        .where(
            ImportBatch.id == batch.id,
            ImportBatch.id.in_(fully_accounted_batch_ids_statement()),
        )
        .with_for_update()
    )
    if batch_id is None:
        raise BatchCompletionError(
            "Batch cannot complete: expected, validated, imported, rejected, "
            "inspection, persisted rows, rejection issues, and duplicate issues "
            "do not reconcile."
        )
