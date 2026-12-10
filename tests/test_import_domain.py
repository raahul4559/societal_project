import secrets
import tempfile
import unittest
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import event, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SQLAlchemySession
from sqlalchemy.orm.exc import StaleDataError

from app import create_app
from app.extensions import db
from app.import_constants import DUPLICATE_ISSUE_CODE
from app.models import (
    Admin,
    Area,
    DataSource,
    ImportBatch,
    ImportValidationIssue,
    ImportedTreeRecord,
    Species,
    SourceInspectionManifest,
)
from app.models.base import utcnow
from app.models.import_integrity_events import (
    ImmutableInspectionManifestError,
    ImportLifecycleError,
)
from app.services.importing import (
    BatchCompletionError,
    ImportIssueData,
    ImportRetryConflict,
    InspectionCandidateResult,
    InspectionFingerprintError,
    NormalizedTreeRecord,
    SourcePermissionError,
    displayable_imported_records_statement,
    confirm_import_batch,
    create_finalized_inspection_manifest,
    persist_normalized_record,
    persist_validation_issue_once,
    require_source_ingestion,
    require_source_public_display,
    source_identity_key,
)


class ImportDomainTestConfig:
    SECRET_KEY = secrets.token_urlsafe(32)
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    SESSION_REFRESH_EACH_REQUEST = True
    WTF_CSRF_ENABLED = True
    TESTING = True


class ImportDomainTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(ImportDomainTestConfig)
        with self.app.app_context():
            engine = db.engine

            @event.listens_for(engine, "connect")
            def enable_sqlite_foreign_keys(connection, _record):
                cursor = connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

            db.create_all()
            admin = Admin(id=1, username="import-admin", display_name="Import Admin")
            admin.set_password(secrets.token_urlsafe(24))
            self.species = Species(scientific_name="Test species")
            self.area = Area(code="TEST-AREA", name="Test area")
            self.source = DataSource(
                code="test_source",
                name="Test source",
                source_type="file",
            )
            db.session.add_all([admin, self.species, self.area, self.source])
            db.session.commit()
            self.admin_id = admin.id
            self.species_id = self.species.id
            self.area_id = self.area.id
            self.source_id = self.source.id
        self.temp_dir = tempfile.TemporaryDirectory()
        self.file_counter = 0

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
        self.temp_dir.cleanup()

    def create_batch(
        self,
        *,
        status="uploaded",
        expected_record_count=None,
        accepted_candidate_count=None,
        rejected_candidate_count=0,
    ):
        self.file_counter += 1
        file_path = Path(self.temp_dir.name) / f"snapshot-{self.file_counter}.kml"
        file_path.write_bytes(f"test snapshot {self.file_counter}".encode())
        total = (
            expected_record_count
            if expected_record_count is not None
            else 0
        )
        accepted = (
            total - rejected_candidate_count
            if accepted_candidate_count is None
            else accepted_candidate_count
        )
        candidates = [
            InspectionCandidateResult(accepted=True)
            for _ in range(accepted)
        ] + [
            InspectionCandidateResult(accepted=False)
            for _ in range(rejected_candidate_count)
        ]
        manifest = create_finalized_inspection_manifest(
            db.session.get(DataSource, self.source_id),
            file_path,
            original_filename=file_path.name,
            candidate_results=iter(candidates),
            parser_version="test-parser/1",
            adapter_version="test-adapter/1",
        )
        batch = ImportBatch(
            uploaded_by_id=self.admin_id,
            inspection_manifest=manifest,
            status="uploaded",
            **(
                {"expected_record_count": expected_record_count}
                if expected_record_count is not None
                else {}
            ),
        )
        db.session.add(batch)
        db.session.flush()
        batch._test_file_path = file_path
        if status == "failed":
            batch.transition_to("validating")
            batch.transition_to("failed")
            db.session.flush()
        return batch

    def start_importing(self, batch):
        if batch.status == "uploaded":
            batch.transition_to("validating")
        if batch.status == "validating":
            batch.transition_to("ready_for_confirmation")
        db.session.flush()
        confirm_import_batch(
            batch,
            batch._test_file_path,
            snapshot_key=batch.snapshot_key,
        )

    def approve_source(self, *, public_display=False):
        source = db.session.get(DataSource, self.source_id)
        source.reuse_status = "approved"
        source.reuse_verified_at = utcnow()
        source.reuse_verified_by_id = self.admin_id
        source.reuse_evidence_reference = "test-only-permission-reference"
        source.ingestion_enabled = True
        source.public_display_enabled = public_display
        return source

    def make_normalized_record(self, source_record_key, *, source_attributes=None):
        return NormalizedTreeRecord(
            source_record_key=source_record_key,
            source_tree_id=f"source-{source_record_key}",
            original_species_name="Test species",
            normalized_species_name="Test species",
            latitude=Decimal("12.5"),
            longitude=Decimal("77.5"),
            source_crs="EPSG:4326",
            source_attributes=source_attributes or {},
        )

    def test_source_permissions_fail_closed_until_verified_and_enabled(self):
        with self.app.app_context():
            source = db.session.get(DataSource, self.source_id)
            self.assertFalse(source.ingestion_enabled)
            self.assertFalse(source.public_display_enabled)
            with self.assertRaises(SourcePermissionError):
                require_source_ingestion(source)

            source.reuse_status = "approved"
            source.reuse_verified_at = utcnow()
            source.reuse_verified_by_id = self.admin_id
            source.reuse_evidence_reference = "test-only-permission-reference"
            with self.assertRaises(SourcePermissionError):
                require_source_ingestion(source)

            source.ingestion_enabled = True
            require_source_ingestion(source)
            with self.assertRaises(SourcePermissionError):
                require_source_public_display(source)

            source.public_display_enabled = True
            require_source_public_display(source)

    def test_batch_lifecycle_requires_snapshot_and_completed_timestamp(self):
        with self.app.app_context():
            batch = self.create_batch()
            with self.assertRaises(ValueError):
                batch.expected_record_count = -1
            with self.assertRaises(ValueError):
                batch.transition_to("ready_for_confirmation")

            batch.transition_to("validating")
            batch.transition_to("ready_for_confirmation")
            self.approve_source()
            confirm_import_batch(
                batch,
                batch._test_file_path,
                snapshot_key=batch.snapshot_key,
            )
            self.assertIsNotNone(batch.confirmed_at)
            self.assertIsNotNone(batch.started_at)
            batch.transition_to("completed")
            self.assertIsNotNone(batch.completed_at)
            self.assertEqual(batch.status, "completed")

            with self.assertRaises(ValueError):
                batch.transition_to("failed")

    def test_manifest_counts_cover_the_complete_candidate_stream(self):
        with self.app.app_context():
            batch = self.create_batch(
                expected_record_count=3,
                accepted_candidate_count=2,
                rejected_candidate_count=1,
            )
            manifest = batch.inspection_manifest
            self.assertEqual(manifest.total_source_records, 3)
            self.assertEqual(manifest.accepted_candidate_count, 2)
            self.assertEqual(manifest.rejected_candidate_count, 1)
            self.assertEqual(manifest.file_sha256, manifest.snapshot_key)
            self.assertEqual(manifest.file_size_bytes, batch._test_file_path.stat().st_size)
            self.assertEqual(manifest.status, "finalized")

            self.file_counter += 1
            partial_path = Path(self.temp_dir.name) / f"partial-{self.file_counter}.kml"
            partial_path.write_bytes(b"partial source")

            def partial_candidates():
                yield InspectionCandidateResult(accepted=True)
                raise RuntimeError("parser stopped before end of source")

            before_count = db.session.query(SourceInspectionManifest).count()
            with self.assertRaisesRegex(RuntimeError, "stopped before end"):
                create_finalized_inspection_manifest(
                    db.session.get(DataSource, self.source_id),
                    partial_path,
                    original_filename=partial_path.name,
                    candidate_results=partial_candidates(),
                    parser_version="test-parser/1",
                    adapter_version="test-adapter/1",
                )
            self.assertEqual(
                db.session.query(SourceInspectionManifest).count(),
                before_count,
            )

    def test_partial_manifest_cannot_be_bound_to_an_import_batch(self):
        with self.app.app_context():
            path = Path(self.temp_dir.name) / "unfinished.kml"
            path.write_bytes(b"unfinished")
            partial = SourceInspectionManifest(
                source_id=self.source_id,
                original_filename=path.name,
                file_sha256="a" * 64,
                file_size_bytes=path.stat().st_size,
                snapshot_key="a" * 64,
                total_source_records=1,
                accepted_candidate_count=1,
                rejected_candidate_count=0,
                parser_version="test-parser/1",
                adapter_version="test-adapter/1",
                status="processing",
            )
            db.session.add(partial)
            db.session.commit()
            partial_id = partial.id
            db.session.add(
                ImportBatch(
                    uploaded_by_id=self.admin_id,
                    inspection_manifest=partial,
                )
            )
            with self.assertRaisesRegex(ValueError, "finalized"):
                db.session.flush()
            db.session.rollback()
            self.assertEqual(
                db.session.get(SourceInspectionManifest, partial_id).status,
                "processing",
            )

    def test_confirmation_rejects_changed_file_and_snapshot_fingerprints(self):
        with self.app.app_context():
            self.approve_source()
            batch = self.create_batch(expected_record_count=1)
            batch.transition_to("validating")
            batch.transition_to("ready_for_confirmation")
            db.session.flush()

            original_bytes = batch._test_file_path.read_bytes()
            batch._test_file_path.write_bytes(original_bytes + b"changed")
            with self.assertRaises(InspectionFingerprintError):
                confirm_import_batch(
                    batch,
                    batch._test_file_path,
                    snapshot_key=batch.snapshot_key,
                )
            batch._test_file_path.write_bytes(original_bytes)

            with self.assertRaises(InspectionFingerprintError):
                confirm_import_batch(
                    batch,
                    batch._test_file_path,
                    snapshot_key="0" * 64,
                )
            self.assertEqual(batch.status, "ready_for_confirmation")

    def test_finalized_manifest_cannot_be_modified(self):
        with self.app.app_context():
            batch = self.create_batch(expected_record_count=1)
            manifest = batch.inspection_manifest
            db.session.commit()
            manifest.file_size_bytes += 1
            with self.assertRaises(ImmutableInspectionManifestError):
                db.session.flush()
            db.session.rollback()
            manifest = db.session.get(SourceInspectionManifest, manifest.id)
            db.session.delete(manifest)
            with self.assertRaises(ImmutableInspectionManifestError):
                db.session.flush()
            db.session.rollback()

    def test_batch_expected_count_is_bound_to_finalized_manifest(self):
        with self.app.app_context():
            path = Path(self.temp_dir.name) / "expected-count.kml"
            path.write_bytes(b"actual two rows")
            manifest = create_finalized_inspection_manifest(
                db.session.get(DataSource, self.source_id),
                path,
                original_filename=path.name,
                candidate_results=[
                    InspectionCandidateResult(accepted=True),
                    InspectionCandidateResult(accepted=False),
                ],
                parser_version="test-parser/1",
                adapter_version="test-adapter/1",
            )
            db.session.add(
                ImportBatch(
                    uploaded_by_id=self.admin_id,
                    inspection_manifest=manifest,
                    expected_record_count=1,
                )
            )
            with self.assertRaisesRegex(ValueError, "must match"):
                db.session.flush()
            db.session.rollback()

    def test_direct_orm_status_assignments_cannot_bypass_lifecycle(self):
        with self.app.app_context():
            batch = self.create_batch(expected_record_count=0)
            batch.status = "ready_for_confirmation"
            with self.assertRaises(ImportLifecycleError):
                db.session.flush()
            db.session.rollback()

            failed = self.create_batch(status="failed")
            failed.status = "completed"
            failed.completed_at = utcnow()
            with self.assertRaises(ImportLifecycleError):
                db.session.flush()
            db.session.rollback()

    def test_orm_versioning_rejects_stale_concurrent_batch_updates(self):
        with self.app.app_context():
            batch = self.create_batch(expected_record_count=0)
            batch_id = batch.id
            db.session.commit()
            first = SQLAlchemySession(bind=db.engine)
            second = SQLAlchemySession(bind=db.engine)
            try:
                first_batch = first.get(ImportBatch, batch_id)
                second_batch = second.get(ImportBatch, batch_id)
                first_batch.status = "validating"
                first.commit()

                second_batch.status = "validating"
                with self.assertRaises(StaleDataError):
                    second.commit()
                second.rollback()
            finally:
                first.close()
                second.close()

    def test_duplicate_issue_retry_and_completion_reconcile_derived_count(self):
        with self.app.app_context():
            self.approve_source()
            batch = self.create_batch(expected_record_count=1)
            batch.transition_to("validating")
            duplicate_issue = ImportIssueData(
                code=DUPLICATE_ISSUE_CODE,
                message="The source row duplicates an earlier source record.",
                severity="error",
                source_record_key="row:duplicate",
                duplicate_of_record_key="row:original",
            )
            created = persist_validation_issue_once(batch, duplicate_issue)
            retried = persist_validation_issue_once(batch, duplicate_issue)
            self.assertTrue(created.created)
            self.assertFalse(retried.created)
            self.assertEqual(batch.validated_record_count, 1)
            self.assertEqual(batch.rejected_record_count, 1)
            self.assertEqual(batch.duplicate_count, 1)

            self.start_importing(batch)
            batch.duplicate_count = 0
            with self.assertRaises(BatchCompletionError):
                batch.transition_to("completed")

            batch.duplicate_count = 1
            batch.transition_to("completed")
            db.session.commit()
            self.assertEqual(batch.duplicate_count, 1)

    def test_completion_reconciles_source_accepted_rejected_and_duplicate_counts(self):
        with self.app.app_context():
            self.approve_source()
            batch = self.create_batch(
                expected_record_count=3,
                accepted_candidate_count=2,
                rejected_candidate_count=1,
            )
            batch.transition_to("validating")
            rejected_issue = ImportIssueData(
                code=DUPLICATE_ISSUE_CODE,
                message="The source row duplicates an earlier source record.",
                severity="error",
                source_record_key="row:rejected",
                duplicate_of_record_key="row:accepted-1",
            )
            persist_validation_issue_once(batch, rejected_issue)
            self.start_importing(batch)
            persist_normalized_record(
                batch,
                self.make_normalized_record("row:accepted-1"),
            )
            persist_normalized_record(
                batch,
                self.make_normalized_record("row:accepted-2"),
            )
            batch.transition_to("completed")
            db.session.commit()

            self.assertEqual(batch.expected_record_count, 3)
            self.assertEqual(batch.validated_record_count, 3)
            self.assertEqual(batch.imported_record_count, 2)
            self.assertEqual(batch.rejected_record_count, 1)
            self.assertEqual(batch.duplicate_count, 1)

    def test_completion_rejects_pending_rows_until_every_row_is_accounted(self):
        with self.app.app_context():
            self.approve_source(public_display=True)
            batch = self.create_batch(
                expected_record_count=2,
            )
            self.start_importing(batch)

            first = persist_normalized_record(
                batch, self.make_normalized_record("row:1")
            )
            self.assertTrue(first.created)
            self.assertEqual(batch.validated_record_count, 1)
            self.assertEqual(batch.imported_record_count, 1)
            with self.assertRaises(BatchCompletionError):
                batch.transition_to("completed")

            self.assertEqual(
                db.session.execute(
                    displayable_imported_records_statement(source_id=self.source_id)
                )
                .scalars()
                .all(),
                [],
            )

            persist_normalized_record(batch, self.make_normalized_record("row:2"))
            batch.transition_to("completed")
            db.session.commit()
            self.assertEqual(batch.validated_record_count, 2)
            self.assertEqual(batch.imported_record_count, 2)
            self.assertEqual(
                len(
                    db.session.execute(
                        displayable_imported_records_statement(
                            source_id=self.source_id
                        )
                    )
                    .scalars()
                    .all()
                ),
                2,
            )

    def test_completed_batch_requires_persisted_rows_and_rejection_issues(self):
        with self.app.app_context():
            self.approve_source(public_display=True)
            batch = self.create_batch(
                expected_record_count=2,
            )
            self.start_importing(batch)
            record = self.make_normalized_record("row:accepted")
            db.session.add(
                ImportedTreeRecord(
                    import_batch_id=batch.id,
                    source_record_key=record.source_record_key,
                    identity_key=source_identity_key(
                        self.source.code, batch.snapshot_key, record.source_record_key
                    ),
                    record_fingerprint=record.content_fingerprint,
                    latitude=record.latitude,
                    longitude=record.longitude,
                    source_crs=record.source_crs,
                    source_attributes={},
                )
            )
            batch.validated_record_count = 2
            batch.imported_record_count = 2
            db.session.flush()
            db.session.execute(
                update(ImportBatch)
                .where(ImportBatch.id == batch.id)
                .values(status="completed", completed_at=utcnow())
            )
            db.session.expire(batch)
            db.session.commit()

            self.assertEqual(
                db.session.execute(
                    displayable_imported_records_statement(source_id=self.source_id)
                )
                .scalars()
                .all(),
                [],
            )

            rejected_batch = self.create_batch(
                expected_record_count=1,
            )
            rejected_batch.transition_to("validating")
            issue_data = ImportIssueData(
                code="missing_coordinate",
                message="The rejected record has no usable coordinates.",
                source_record_key="row:rejected",
            )
            saved_issue = persist_validation_issue_once(rejected_batch, issue_data)
            repeated_issue = persist_validation_issue_once(rejected_batch, issue_data)
            self.assertTrue(saved_issue.created)
            self.assertFalse(repeated_issue.created)
            self.assertEqual(rejected_batch.rejected_record_count, 1)
            self.assertEqual(rejected_batch.validated_record_count, 1)
            self.start_importing(rejected_batch)
            rejected_batch.transition_to("completed")
            db.session.commit()

            self.assertEqual(
                db.session.execute(
                    displayable_imported_records_statement(source_id=self.source_id)
                )
                .scalars()
                .all(),
                [],
            )

    def test_failed_batch_retry_skips_identical_rows_and_rejects_changed_content(self):
        with self.app.app_context():
            self.approve_source()
            batch = self.create_batch(
                expected_record_count=2,
            )
            self.start_importing(batch)

            first_record = self.make_normalized_record(
                "row:1", source_attributes={"tag": "unchanged"}
            )
            first_result = persist_normalized_record(batch, first_record)
            first_id = first_result.record.id
            db.session.commit()
            batch.transition_to("failed")
            db.session.commit()

            batch.transition_to("validating")
            batch.transition_to("ready_for_confirmation")
            db.session.flush()
            confirm_import_batch(
                batch,
                batch._test_file_path,
                snapshot_key=batch.snapshot_key,
            )
            repeated = persist_normalized_record(batch, first_record)
            self.assertFalse(repeated.created)
            self.assertEqual(repeated.record.id, first_id)
            self.assertEqual(batch.imported_record_count, 1)
            self.assertEqual(batch.validated_record_count, 1)

            changed_record = self.make_normalized_record(
                "row:1", source_attributes={"tag": "changed"}
            )
            with self.assertRaises(ImportRetryConflict):
                persist_normalized_record(batch, changed_record)

            persist_normalized_record(batch, self.make_normalized_record("row:2"))
            batch.transition_to("completed")
            db.session.commit()
            self.assertEqual(batch.imported_record_count, 2)

    def test_same_snapshot_is_unique_but_failed_batch_can_be_retried(self):
        with self.app.app_context():
            failed = self.create_batch(status="failed")
            failed_id = failed.id
            db.session.commit()
            with self.assertRaises(IntegrityError):
                db.session.add(
                    ImportBatch(
                        uploaded_by_id=self.admin_id,
                        inspection_manifest=failed.inspection_manifest,
                    )
                )
                db.session.flush()
            db.session.rollback()

            failed = db.session.get(ImportBatch, failed_id)
            failed.transition_to("validating")
            self.assertEqual(
                failed.snapshot_key,
                failed.inspection_manifest.snapshot_key,
            )
            self.assertEqual(failed.status, "validating")

    def test_records_preserve_duplicate_source_ids_with_batch_scoped_identity(self):
        with self.app.app_context():
            self.approve_source()
            batch = self.create_batch(
                expected_record_count=2,
            )
            batch.transition_to("validating")
            first = ImportedTreeRecord(
                import_batch_id=batch.id,
                species_id=self.species_id,
                area_id=self.area_id,
                source_record_key="object:1",
                identity_key=source_identity_key(
                    self.source.code, batch.snapshot_key, "object:1"
                ),
                record_fingerprint="d" * 64,
                source_tree_id="duplicate-source-id",
                original_species_name="Test species",
                latitude=Decimal("0"),
                longitude=Decimal("0"),
                source_crs="EPSG:4326",
                source_attributes={"fixture": "test-only"},
            )
            second = ImportedTreeRecord(
                import_batch_id=batch.id,
                source_record_key="object:2",
                identity_key=source_identity_key(
                    self.source.code, batch.snapshot_key, "object:2"
                ),
                record_fingerprint="e" * 64,
                source_tree_id="duplicate-source-id",
                original_species_name="Conflicting source label",
                latitude=Decimal("1"),
                longitude=Decimal("1"),
                source_crs="EPSG:4326",
                source_attributes={"fixture": "test-only"},
            )
            db.session.add_all([first, second])
            issue_data = ImportIssueData(
                code=DUPLICATE_ISSUE_CODE,
                message="Source identifier repeats; both rows are retained.",
                severity="warning",
                row_number=2,
                source_record_key="object:2",
                duplicate_of_record_key="object:1",
                field_name="source_tree_id",
            )
            issue_result = persist_validation_issue_once(batch, issue_data)
            db.session.commit()

            self.assertEqual(len(batch.records), 2)
            self.assertEqual(
                {record.source_tree_id for record in batch.records},
                {"duplicate-source-id"},
            )
            self.assertEqual(len(batch.issues), 1)
            self.assertTrue(issue_result.created)
            self.assertEqual(batch.duplicate_count, 1)

    def test_coordinate_pair_and_ranges_are_checked(self):
        with self.assertRaises(ValueError):
            NormalizedTreeRecord(
                source_record_key="row:1",
                latitude=Decimal("12.5"),
            )
        with self.assertRaises(ValueError):
            NormalizedTreeRecord(
                source_record_key="row:2",
                latitude=Decimal("91"),
                longitude=Decimal("0"),
            )

        with self.app.app_context():
            batch = self.create_batch()
            db.session.add(
                ImportedTreeRecord(
                    import_batch_id=batch.id,
                    source_record_key="row:partial-coordinate",
                    identity_key=source_identity_key(
                        self.source.code,
                        batch.snapshot_key,
                        "row:partial-coordinate",
                    ),
                    record_fingerprint="1" * 64,
                    latitude=Decimal("1"),
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.flush()
            db.session.rollback()

    def test_fingerprints_are_stable_and_source_identity_is_scoped(self):
        first = NormalizedTreeRecord(
            source_record_key="row:1",
            source_tree_id="source-id",
            latitude=Decimal("1.250"),
            longitude=Decimal("2.500"),
            source_crs="EPSG:4326",
            source_attributes={"b": 2, "a": 1},
        )
        second = NormalizedTreeRecord(
            source_record_key="row:1",
            source_tree_id="source-id",
            latitude=Decimal("1.250"),
            longitude=Decimal("2.500"),
            source_crs="EPSG:4326",
            source_attributes={"a": 1, "b": 2},
        )
        self.assertEqual(first.content_fingerprint, second.content_fingerprint)

        snapshot_key = "9" * 64
        self.assertEqual(
            source_identity_key("source_a", snapshot_key, "row:1"),
            source_identity_key("source_a", snapshot_key, "row:1"),
        )
        self.assertNotEqual(
            source_identity_key("source_a", snapshot_key, "row:1"),
            source_identity_key("source_b", snapshot_key, "row:1"),
        )
        self.assertNotEqual(
            source_identity_key("source_a", snapshot_key, "row:1"),
            source_identity_key("source_a", "8" * 64, "row:1"),
        )

    def test_incomplete_or_unlicensed_batches_are_never_displayable(self):
        with self.app.app_context():
            source = self.approve_source()
            batch = self.create_batch(
                expected_record_count=2,
            )
            record = ImportedTreeRecord(
                import_batch_id=batch.id,
                source_record_key="row:incomplete",
                identity_key=source_identity_key(
                    source.code, batch.snapshot_key, "row:incomplete"
                ),
                record_fingerprint="6" * 64,
                source_tree_id="test-only",
                latitude=Decimal("0"),
                longitude=Decimal("0"),
                source_crs="EPSG:4326",
            )
            db.session.add(record)
            batch.validated_record_count = 2
            batch.imported_record_count = 2
            db.session.flush()
            db.session.execute(
                update(ImportBatch)
                .where(ImportBatch.id == batch.id)
                .values(status="completed", completed_at=utcnow())
            )
            db.session.expire(batch)
            db.session.commit()

            visible = db.session.execute(
                displayable_imported_records_statement(source_id=self.source_id)
            ).scalars().all()
            self.assertEqual(visible, [])

            source.public_display_enabled = True
            db.session.commit()
            self.assertEqual(
                db.session.execute(
                    displayable_imported_records_statement(source_id=self.source_id)
                ).scalars().all(),
                [],
            )

    def test_permission_evidence_database_gate_rejects_whitespace(self):
        with self.app.app_context():
            self.approve_source(public_display=True)
            db.session.commit()
            with self.assertRaises(IntegrityError):
                db.session.execute(
                    update(DataSource)
                    .where(DataSource.id == self.source_id)
                    .values(reuse_evidence_reference=" \t\n\r ")
                )
                db.session.flush()
            db.session.rollback()

            source = db.session.get(DataSource, self.source_id)
            self.assertEqual(
                source.reuse_evidence_reference,
                "test-only-permission-reference",
            )


if __name__ == "__main__":
    unittest.main()
