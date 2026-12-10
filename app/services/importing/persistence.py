from dataclasses import dataclass

from sqlalchemy import func, select

from app.extensions import db
from app.import_constants import DUPLICATE_ISSUE_CODE
from app.models import (
    DataSource,
    ImportBatch,
    ImportValidationIssue,
    ImportedTreeRecord,
)
from app.services.importing.contracts import (
    ImportIssueData,
    NormalizedTreeRecord,
    source_identity_key,
    validation_issue_identity_key,
)
from app.services.importing.policy import require_source_ingestion


class ImportRetryConflict(ValueError):
    pass


@dataclass(frozen=True)
class PersistenceResult:
    record: ImportedTreeRecord | ImportValidationIssue
    created: bool


def _refresh_duplicate_count(batch):
    batch.duplicate_count = db.session.scalar(
        select(
            func.count(
                func.distinct(ImportValidationIssue.issue_key)
            )
        ).where(
            ImportValidationIssue.import_batch_id == batch.id,
            ImportValidationIssue.code == DUPLICATE_ISSUE_CODE,
        )
    ) or 0


def _lock_batch(batch, allowed_statuses):
    if batch.id is None:
        raise ValueError("A persisted import batch is required.")
    status = db.session.scalar(
        select(ImportBatch.status)
        .where(ImportBatch.id == batch.id)
        .with_for_update()
    )
    db.session.refresh(batch)
    if status not in allowed_statuses or batch.status != status:
        raise ValueError(
            f"Batch must be in {', '.join(sorted(allowed_statuses))} state."
        )
    source = db.session.execute(
        select(DataSource)
        .where(DataSource.id == batch.source_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    require_source_ingestion(source)


def persist_normalized_record(
    batch,
    normalized_record,
    *,
    species_id=None,
    area_id=None,
):
    if not isinstance(normalized_record, NormalizedTreeRecord):
        raise TypeError("normalized_record must be a NormalizedTreeRecord.")
    _lock_batch(batch, {"importing"})

    source_key = normalized_record.source_record_key
    existing_issue = db.session.scalar(
        select(ImportValidationIssue.id)
        .where(
            ImportValidationIssue.import_batch_id == batch.id,
            ImportValidationIssue.source_record_key == source_key,
            ImportValidationIssue.severity == "error",
        )
        .limit(1)
    )
    if existing_issue is not None:
        raise ImportRetryConflict(
            "A record already rejected in this batch cannot be persisted as accepted."
        )

    expected_identity = source_identity_key(
        batch.source.code,
        batch.snapshot_key,
        source_key,
    )
    expected_fingerprint = normalized_record.content_fingerprint
    existing = db.session.scalar(
        select(ImportedTreeRecord).where(
            ImportedTreeRecord.import_batch_id == batch.id,
            ImportedTreeRecord.source_record_key == source_key,
        )
    )
    if existing is not None:
        if (
            existing.identity_key != expected_identity
            or existing.record_fingerprint != expected_fingerprint
            or existing.species_id != species_id
            or existing.area_id != area_id
        ):
            raise ImportRetryConflict(
                "The retried source row differs from the row already staged."
            )
        return PersistenceResult(existing, created=False)

    if batch.validated_record_count >= batch.expected_record_count:
        raise ImportRetryConflict(
            "The batch has no unaccounted source records remaining."
        )

    record = ImportedTreeRecord(
        import_batch_id=batch.id,
        species_id=species_id,
        area_id=area_id,
        source_record_key=source_key,
        identity_key=expected_identity,
        record_fingerprint=expected_fingerprint,
        source_tree_id=normalized_record.source_tree_id,
        original_species_name=normalized_record.original_species_name,
        normalized_species_name=normalized_record.normalized_species_name,
        source_area_code=normalized_record.source_area_code,
        source_area_name=normalized_record.source_area_name,
        source_area_or_zone=normalized_record.source_area_or_zone,
        latitude=normalized_record.latitude,
        longitude=normalized_record.longitude,
        source_crs=normalized_record.source_crs,
        source_geometry=(
            dict(normalized_record.source_geometry)
            if normalized_record.source_geometry is not None
            else None
        ),
        census_date=normalized_record.census_date,
        source_status=normalized_record.source_status,
        source_health_status=normalized_record.source_health_status,
        normalized_health_status=normalized_record.normalized_health_status,
        height_m=normalized_record.height_m,
        trunk_girth_cm=normalized_record.trunk_girth_cm,
        canopy_type=normalized_record.canopy_type,
        source_attributes=dict(normalized_record.source_attributes),
    )
    db.session.add(record)
    batch.validated_record_count += 1
    batch.imported_record_count += 1
    db.session.flush()
    return PersistenceResult(record, created=True)


def persist_validation_issue_once(batch, issue_data):
    if not isinstance(issue_data, ImportIssueData):
        raise TypeError("issue_data must be an ImportIssueData.")
    _lock_batch(batch, {"validating", "importing"})
    issue_key = validation_issue_identity_key(batch.id, issue_data)
    existing = db.session.scalar(
        select(ImportValidationIssue).where(
            ImportValidationIssue.import_batch_id == batch.id,
            ImportValidationIssue.issue_key == issue_key,
        )
    )
    if existing is not None:
        if (
            existing.message != issue_data.message.strip()
            or existing.value_excerpt != issue_data.value_excerpt
        ):
            raise ImportRetryConflict(
                "The retried validation issue differs from the recorded issue."
            )
        _refresh_duplicate_count(batch)
        return PersistenceResult(existing, created=False)

    if issue_data.severity == "error":
        accepted_record = db.session.scalar(
            select(ImportedTreeRecord.id)
            .where(
                ImportedTreeRecord.import_batch_id == batch.id,
                ImportedTreeRecord.source_record_key
                == issue_data.source_record_key,
            )
            .limit(1)
        )
        if accepted_record is not None:
            raise ImportRetryConflict(
                "A persisted accepted record cannot also be rejected."
            )
        already_rejected = db.session.scalar(
            select(ImportValidationIssue.id)
            .where(
                ImportValidationIssue.import_batch_id == batch.id,
                ImportValidationIssue.source_record_key
                == issue_data.source_record_key,
                ImportValidationIssue.severity == "error",
            )
            .limit(1)
        )
        if already_rejected is None:
            if batch.validated_record_count >= batch.expected_record_count:
                raise ImportRetryConflict(
                    "The batch has no unaccounted source records remaining."
                )
            batch.validated_record_count += 1
            batch.rejected_record_count += 1

    issue = ImportValidationIssue(
        import_batch_id=batch.id,
        row_number=issue_data.row_number,
        source_record_key=issue_data.source_record_key,
        duplicate_of_record_key=issue_data.duplicate_of_record_key,
        issue_key=issue_key,
        severity=issue_data.severity,
        code=issue_data.code,
        field_name=issue_data.field_name,
        message=issue_data.message,
        value_excerpt=issue_data.value_excerpt,
    )
    db.session.add(issue)
    db.session.flush()
    _refresh_duplicate_count(batch)
    return PersistenceResult(issue, created=True)
