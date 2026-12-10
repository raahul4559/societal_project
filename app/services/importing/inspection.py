import hashlib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

from app.extensions import db
from app.models import ImportBatch, SourceInspectionManifest
from app.models.base import utcnow
from app.services.importing.policy import require_source_ingestion


_FINALIZED_MANIFESTS = "importing.finalized_manifest_objects"
_CONFIRMED_BATCHES = "importing.fingerprint_verified_batch_objects"


class InspectionFingerprintError(ValueError):
    pass


@dataclass(frozen=True)
class InspectionCandidateResult:
    accepted: bool

    def __post_init__(self):
        if not isinstance(self.accepted, bool):
            raise ValueError("Inspection candidate outcome must be a boolean.")


def _file_fingerprint(path):
    path = Path(path)
    if not path.is_file():
        raise InspectionFingerprintError("The inspected source file is unavailable.")

    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as source_file:
        while chunk := source_file.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def create_finalized_inspection_manifest(
    source,
    file_path,
    *,
    original_filename,
    candidate_results,
    parser_version,
    adapter_version,
    inspected_at=None,
    session=None,
):
    """Persist a manifest only after the complete candidate stream is consumed."""
    session = session or db.session
    if source.id is None:
        raise ValueError("A persisted data source is required for inspection.")
    if not isinstance(original_filename, str) or not original_filename.strip():
        raise ValueError("Original filename is required.")

    initial_fingerprint = _file_fingerprint(file_path)
    total = accepted = rejected = 0
    for candidate in candidate_results:
        if not isinstance(candidate, InspectionCandidateResult):
            raise TypeError(
                "Candidate results must be InspectionCandidateResult instances."
            )
        total += 1
        if candidate.accepted:
            accepted += 1
        else:
            rejected += 1

    final_fingerprint = _file_fingerprint(file_path)
    if final_fingerprint != initial_fingerprint:
        raise InspectionFingerprintError(
            "The source file changed while its inspection was running."
        )

    file_sha256, file_size_bytes = final_fingerprint
    manifest = SourceInspectionManifest(
        source_id=source.id,
        original_filename=original_filename,
        file_sha256=file_sha256,
        file_size_bytes=file_size_bytes,
        snapshot_key=file_sha256,
        total_source_records=total,
        accepted_candidate_count=accepted,
        rejected_candidate_count=rejected,
        parser_version=parser_version,
        adapter_version=adapter_version,
        inspected_at=inspected_at or utcnow(),
        status="finalized",
    )
    session.add(manifest)
    session.info.setdefault(_FINALIZED_MANIFESTS, set()).add(id(manifest))
    return manifest


def verify_inspection_fingerprint(
    manifest,
    file_path,
    *,
    snapshot_key,
):
    if manifest.status != "finalized":
        raise InspectionFingerprintError(
            "Only a finalized source inspection can be confirmed."
        )
    actual_sha256, actual_size = _file_fingerprint(file_path)
    if (
        actual_sha256 != manifest.file_sha256
        or actual_sha256 != manifest.snapshot_key
        or actual_size != manifest.file_size_bytes
        or snapshot_key != manifest.snapshot_key
    ):
        raise InspectionFingerprintError(
            "The uploaded file or source snapshot fingerprint changed after inspection."
        )


def confirm_import_batch(
    batch,
    file_path,
    *,
    snapshot_key,
    at=None,
    session=None,
):
    session = session or db.session
    if batch.status != "ready_for_confirmation":
        raise ValueError("Only a ready batch can be confirmed.")

    manifest = batch.inspection_manifest
    if manifest is None and batch.inspection_manifest_id is not None:
        with session.no_autoflush:
            manifest = session.get(
                SourceInspectionManifest, batch.inspection_manifest_id
            )
    if manifest is None:
        raise InspectionFingerprintError(
            "The batch is not bound to a source inspection manifest."
        )
    verify_inspection_fingerprint(
        manifest,
        file_path,
        snapshot_key=snapshot_key,
    )
    require_source_ingestion(manifest.source)

    if batch.id is None:
        raise ValueError("A persisted batch is required for confirmation.")
    stored_status = session.scalar(
        select(ImportBatch.status)
        .where(ImportBatch.id == batch.id)
        .with_for_update()
    )
    session.refresh(batch)
    if stored_status != "ready_for_confirmation" or batch.status != stored_status:
        raise ValueError("The batch status changed; reload it before confirmation.")

    session.info.setdefault(_CONFIRMED_BATCHES, set()).add(id(batch))
    batch.transition_to(
        "importing",
        at=at,
        _confirmation_verified=True,
    )
    return batch
