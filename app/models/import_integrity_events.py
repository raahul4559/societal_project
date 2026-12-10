from sqlalchemy import event, select
from sqlalchemy.inspection import inspect
from sqlalchemy.orm import Session

from app.import_constants import DUPLICATE_ISSUE_CODE
from app.models.import_batch import IMPORT_BATCH_TRANSITIONS, ImportBatch
from app.models.import_validation_issue import ImportValidationIssue
from app.models.source_inspection_manifest import SourceInspectionManifest
from app.services.importing.integrity import (
    BatchCompletionError,
    fully_accounted_batch_ids_statement,
)


_FINALIZED_MANIFESTS = "importing.finalized_manifest_objects"
_CONFIRMED_BATCHES = "importing.fingerprint_verified_batch_objects"
_PENDING_COMPLETION_IDS = "importing.pending_completion_ids"


class ImmutableInspectionManifestError(ValueError):
    pass


class ImportLifecycleError(ValueError):
    pass


def _validate_manifest_accounting(manifest):
    if (
        manifest.total_source_records
        != manifest.accepted_candidate_count + manifest.rejected_candidate_count
    ):
        raise ValueError(
            "Inspection manifest source, accepted, and rejected counts do not reconcile."
        )
    if manifest.file_sha256 != manifest.snapshot_key:
        raise ValueError(
            "File-backed inspection snapshot identity must match its SHA-256."
        )


def _validate_batch_binding(session, batch, *, is_new):
    state = inspect(batch)
    if is_new:
        manifest = batch.inspection_manifest
    else:
        if any(
            state.attrs[field].history.has_changes()
            for field in (
                "inspection_manifest_id",
                "source_id",
                "snapshot_key",
                "expected_record_count",
                "original_filename",
            )
        ):
            raise ValueError(
                "An import batch's source inspection binding and expected count are immutable."
            )
        manifest_id = batch.inspection_manifest_id
        with session.no_autoflush:
            manifest = session.get(SourceInspectionManifest, manifest_id)

    if manifest is None or manifest.status != "finalized":
        raise ValueError("An import batch requires a finalized source inspection.")
    if is_new:
        provided_count = state.attrs.expected_record_count.history.added
        if provided_count and provided_count[0] != manifest.total_source_records:
            raise ValueError(
                "expected_record_count must match the finalized inspection manifest."
            )
        if batch.source_id not in (None, manifest.source_id):
            raise ValueError("Batch source does not match its inspection manifest.")
        if batch.snapshot_key not in (None, manifest.snapshot_key):
            raise ValueError("Batch snapshot does not match its inspection manifest.")
        batch.source_id = manifest.source_id
        batch.snapshot_key = manifest.snapshot_key
        batch.original_filename = manifest.original_filename
        batch.expected_record_count = manifest.total_source_records
    elif (
        batch.source_id != manifest.source_id
        or batch.snapshot_key != manifest.snapshot_key
        or batch.expected_record_count != manifest.total_source_records
        or batch.original_filename != manifest.original_filename
    ):
        raise ValueError("Import batch no longer matches its finalized inspection.")

    _validate_manifest_accounting(manifest)


def _validate_transition(session, batch, *, is_new):
    if is_new:
        if batch.status is None:
            batch.status = "uploaded"
        if batch.status != "uploaded":
            raise ImportLifecycleError(
                "New import batches must start in the uploaded state."
            )
        batch._status_transition_trail = []
        return

    state = inspect(batch)
    status_history = state.attrs.status.history
    if not status_history.has_changes():
        return
    previous_statuses = status_history.deleted
    if not previous_statuses:
        raise ImportLifecycleError(
            "Import batch status history is unavailable; reload the batch before transitioning."
        )
    initial_status = previous_statuses[0]
    trail = getattr(batch, "_status_transition_trail", [])
    if trail:
        if trail[0][0] != initial_status or trail[-1][1] != batch.status:
            raise ImportLifecycleError(
                "Import batch transition history is inconsistent with its stored status."
            )
        transitions = trail
    else:
        transitions = [(initial_status, batch.status)]

    current = initial_status
    for previous, following in transitions:
        if previous != current or following not in IMPORT_BATCH_TRANSITIONS[current]:
            raise ImportLifecycleError(
                f"Import batch cannot transition from {current} to {following}."
            )
        current = following
    if current != batch.status:
        raise ImportLifecycleError("Import batch transition history is incomplete.")

    if batch.status == "importing" and id(batch) not in session.info.get(
        _CONFIRMED_BATCHES, set()
    ):
        raise ImportLifecycleError(
            "Import confirmation must verify the inspected file fingerprint."
        )

    if batch.status == "completed":
        session.info.setdefault(_PENDING_COMPLETION_IDS, set()).add(batch.id)


@event.listens_for(Session, "before_flush")
def enforce_import_domain_integrity(session, _flush_context, _instances):
    finalized_manifests = session.info.get(_FINALIZED_MANIFESTS, set())
    for manifest in session.new:
        if isinstance(manifest, SourceInspectionManifest):
            if (
                manifest.status == "finalized"
                and id(manifest) not in finalized_manifests
            ):
                raise ValueError(
                    "Inspection manifests must be finalized by a complete inspection run."
                )
            _validate_manifest_accounting(manifest)

    for manifest in session.dirty:
        manifest_state = inspect(manifest) if isinstance(
            manifest, SourceInspectionManifest
        ) else None
        if (
            manifest_state is not None
            and manifest_state.attrs.status.history.has_changes()
            and manifest.status == "finalized"
            and "finalized" not in manifest_state.attrs.status.history.deleted
            and id(manifest) not in finalized_manifests
        ):
            raise ValueError(
                "Only a complete inspection run may finalize a source manifest."
            )
        if (
            isinstance(manifest, SourceInspectionManifest)
            and any(
                inspect(manifest).attrs[column.key].history.has_changes()
                for column in manifest.__table__.columns
            )
            and (
                manifest.status == "finalized"
                or "finalized" in inspect(manifest).attrs.status.history.deleted
            )
        ):
            raise ImmutableInspectionManifestError(
                "A finalized source inspection manifest is immutable."
            )
    for manifest in session.deleted:
        if (
            isinstance(manifest, SourceInspectionManifest)
            and (
                manifest.status == "finalized"
                or "finalized" in inspect(manifest).attrs.status.history.deleted
            )
        ):
            raise ImmutableInspectionManifestError(
                "A finalized source inspection manifest cannot be deleted."
            )

    for batch in list(session.new) + list(session.dirty):
        if not isinstance(batch, ImportBatch):
            continue
        is_new = batch in session.new
        _validate_batch_binding(session, batch, is_new=is_new)
        _validate_transition(session, batch, is_new=is_new)

    for issue in list(session.new) + list(session.dirty):
        if (
            isinstance(issue, ImportValidationIssue)
            and issue.code == DUPLICATE_ISSUE_CODE
            and (
                not issue.source_record_key
                or not issue.duplicate_of_record_key
                or issue.source_record_key == issue.duplicate_of_record_key
            )
        ):
            raise ValueError(
                "Duplicate issues require distinct source and duplicate-target keys."
            )


@event.listens_for(Session, "after_flush_postexec")
def verify_completed_batches(session, _flush_context):
    batch_ids = session.info.pop(_PENDING_COMPLETION_IDS, set())
    for batch_id in batch_ids:
        persisted_id = session.scalar(
            select(ImportBatch.id)
            .where(
                ImportBatch.id == batch_id,
                ImportBatch.id.in_(fully_accounted_batch_ids_statement()),
            )
            .execution_options(autoflush=False)
        )
        if persisted_id is None:
            raise BatchCompletionError(
                "Batch cannot complete: finalized source, accepted records, "
                "rejections, duplicate issues, and persisted rows do not reconcile."
            )

    session.info.pop(_FINALIZED_MANIFESTS, None)
    session.info.pop(_CONFIRMED_BATCHES, None)
    for instance in session.identity_map.values():
        if isinstance(instance, ImportBatch):
            instance._status_transition_trail = []


@event.listens_for(Session, "after_rollback")
def clear_import_transition_context(session):
    session.info.pop(_PENDING_COMPLETION_IDS, None)
    session.info.pop(_FINALIZED_MANIFESTS, None)
    session.info.pop(_CONFIRMED_BATCHES, None)
