from sqlalchemy import select

from app.models import DataSource, ImportBatch, ImportedTreeRecord


def displayable_imported_records_statement(*, source_id=None):
    statement = (
        select(ImportedTreeRecord)
        .join(ImportBatch, ImportedTreeRecord.import_batch_id == ImportBatch.id)
        .join(DataSource, ImportBatch.source_id == DataSource.id)
        .where(
            ImportBatch.status == "completed",
            DataSource.reuse_status == "approved",
            DataSource.reuse_verified_at.is_not(None),
            DataSource.reuse_verified_by_id.is_not(None),
            DataSource.reuse_evidence_reference.is_not(None),
            DataSource.public_display_enabled.is_(True),
        )
    )
    if source_id is not None:
        statement = statement.where(DataSource.id == source_id)
    return statement
