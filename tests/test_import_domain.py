import secrets
import unittest
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.extensions import db
from app.models import (
    Admin,
    Area,
    DataSource,
    ImportBatch,
    ImportValidationIssue,
    ImportedTreeRecord,
    Species,
)
from app.models.base import utcnow
from app.services.importing import (
    NormalizedTreeRecord,
    SourcePermissionError,
    displayable_imported_records_statement,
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

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def create_batch(self, *, snapshot_key=None, status="uploaded"):
        batch = ImportBatch(
            source_id=self.source_id,
            uploaded_by_id=self.admin_id,
            snapshot_key=snapshot_key,
            status=status,
        )
        db.session.add(batch)
        db.session.flush()
        return batch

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
                batch.transition_to("ready_for_confirmation")

            batch.transition_to("validating")
            batch.snapshot_key = "a" * 64
            batch.transition_to("ready_for_confirmation")
            batch.transition_to("importing")
            self.assertIsNotNone(batch.confirmed_at)
            self.assertIsNotNone(batch.started_at)
            batch.transition_to("completed")
            self.assertIsNotNone(batch.completed_at)
            self.assertEqual(batch.status, "completed")

            with self.assertRaises(ValueError):
                batch.transition_to("failed")

    def test_same_snapshot_is_unique_but_failed_batch_can_be_retried(self):
        with self.app.app_context():
            snapshot_key = "b" * 64
            failed = self.create_batch(snapshot_key=snapshot_key, status="failed")
            failed_id = failed.id
            db.session.commit()
            with self.assertRaises(IntegrityError):
                self.create_batch(snapshot_key=snapshot_key)
            db.session.rollback()

            failed = db.session.get(ImportBatch, failed_id)
            failed.transition_to("validating")
            self.assertEqual(failed.snapshot_key, snapshot_key)
            self.assertEqual(failed.status, "validating")

    def test_records_preserve_duplicate_source_ids_with_batch_scoped_identity(self):
        with self.app.app_context():
            batch = self.create_batch(snapshot_key="c" * 64)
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
            issue = ImportValidationIssue(
                import_batch_id=batch.id,
                row_number=2,
                source_record_key="object:2",
                duplicate_of_record_key="object:1",
                severity="warning",
                code="duplicate_source_tree_id",
                field_name="source_tree_id",
                message="Source identifier repeats; both rows are retained.",
            )
            db.session.add_all([first, second, issue])
            db.session.commit()

            self.assertEqual(len(batch.records), 2)
            self.assertEqual(
                {record.source_tree_id for record in batch.records},
                {"duplicate-source-id"},
            )
            self.assertEqual(len(batch.issues), 1)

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
            batch = self.create_batch(snapshot_key="f" * 64)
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
            source = db.session.get(DataSource, self.source_id)
            source.reuse_status = "approved"
            source.reuse_verified_at = utcnow()
            source.reuse_verified_by_id = self.admin_id
            source.reuse_evidence_reference = "test-only-permission-reference"
            source.ingestion_enabled = True
            batch = self.create_batch(snapshot_key="7" * 64)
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
            db.session.commit()

            visible = db.session.execute(
                displayable_imported_records_statement(source_id=self.source_id)
            ).scalars().all()
            self.assertEqual(visible, [])

            batch = db.session.get(ImportBatch, batch.id)
            batch.transition_to("validating")
            batch.transition_to("ready_for_confirmation")
            batch.transition_to("importing")
            batch.transition_to("completed")
            db.session.commit()
            self.assertEqual(
                db.session.execute(
                    displayable_imported_records_statement(source_id=self.source_id)
                ).scalars().all(),
                [],
            )

            source = db.session.get(DataSource, self.source_id)
            source.public_display_enabled = True
            db.session.commit()
            self.assertEqual(
                db.session.execute(
                    displayable_imported_records_statement(source_id=self.source_id)
                )
                .scalars()
                .all(),
                [record],
            )


if __name__ == "__main__":
    unittest.main()
