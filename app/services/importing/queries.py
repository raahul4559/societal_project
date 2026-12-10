from sqlalchemy import select

from app.models import DataSource, ImportBatch, ImportedTreeRecord
from app.models.data_source import permission_evidence_is_nonblank_expression
from app.services.importing.integrity import (
    fully_accounted_batch_ids_statement,
)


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
            permission_evidence_is_nonblank_expression(),
            DataSource.public_display_enabled.is_(True),
            ImportBatch.id.in_(fully_accounted_batch_ids_statement()),
        )
    )
    if source_id is not None:
        statement = statement.where(DataSource.id == source_id)
    return statement
