import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterator, Mapping, Protocol

from app.import_constants import DUPLICATE_ISSUE_CODE

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SOURCE_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def _decimal(value, name):
    if value is None:
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError(f"{name} must be a valid number.") from error
    if not result.is_finite():
        raise ValueError(f"{name} must be finite.")
    return result


def _json_default(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Unsupported source value type: {type(value).__name__}.")


@dataclass(frozen=True)
class SourceInspection:
    source_key: str
    source_version: str | None = None
    snapshot_key: str | None = None
    format_name: str | None = None
    record_count: int | None = None
    fields: tuple[str, ...] = ()
    source_crs: str | None = None
    publisher_date: date | None = None
    census_start_date: date | None = None
    census_end_date: date | None = None
    notes: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.source_key.strip():
            raise ValueError("Source inspection requires a source key.")
        if self.snapshot_key is not None and not _SHA256_RE.fullmatch(
            self.snapshot_key
        ):
            raise ValueError("Snapshot key must be a lowercase SHA-256 hex digest.")
        if self.record_count is not None and self.record_count < 0:
            raise ValueError("Record count cannot be negative.")
        if (
            self.census_start_date is not None
            and self.census_end_date is not None
            and self.census_start_date > self.census_end_date
        ):
            raise ValueError("Census start date must be on or before its end date.")


@dataclass(frozen=True)
class NormalizedTreeRecord:
    source_record_key: str
    source_tree_id: str | None = None
    original_species_name: str | None = None
    normalized_species_name: str | None = None
    source_area_code: str | None = None
    source_area_name: str | None = None
    source_area_or_zone: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    source_crs: str | None = None
    source_geometry: Mapping[str, object] | None = None
    census_date: date | None = None
    source_status: str | None = None
    source_health_status: str | None = None
    normalized_health_status: str | None = None
    height_m: Decimal | None = None
    trunk_girth_cm: Decimal | None = None
    canopy_type: str | None = None
    source_attributes: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.source_record_key, str) or not (
            self.source_record_key.strip()
        ):
            raise ValueError("Source record key cannot be empty.")
        normalized_record_key = self.source_record_key.strip()
        if len(normalized_record_key) > 512:
            raise ValueError("Source record key cannot exceed 512 characters.")
        object.__setattr__(self, "source_record_key", normalized_record_key)

        latitude = _decimal(self.latitude, "Latitude")
        longitude = _decimal(self.longitude, "Longitude")
        if (latitude is None) != (longitude is None):
            raise ValueError("Latitude and longitude must both be present or absent.")
        if latitude is not None and not Decimal("-90") <= latitude <= Decimal("90"):
            raise ValueError("Latitude must be between -90 and 90.")
        if longitude is not None and not Decimal("-180") <= longitude <= Decimal("180"):
            raise ValueError("Longitude must be between -180 and 180.")
        object.__setattr__(self, "latitude", latitude)
        object.__setattr__(self, "longitude", longitude)

        for field_name in ("height_m", "trunk_girth_cm"):
            measurement = _decimal(getattr(self, field_name), field_name)
            if measurement is not None and measurement < 0:
                raise ValueError(f"{field_name} cannot be negative.")
            object.__setattr__(self, field_name, measurement)

        if not isinstance(self.source_attributes, Mapping):
            raise ValueError("Source attributes must be a mapping.")
        if self.source_geometry is not None and not isinstance(
            self.source_geometry, Mapping
        ):
            raise ValueError("Source geometry must be a mapping or None.")

    @property
    def content_fingerprint(self):
        payload = {
            "source_tree_id": self.source_tree_id,
            "original_species_name": self.original_species_name,
            "normalized_species_name": self.normalized_species_name,
            "source_area_code": self.source_area_code,
            "source_area_name": self.source_area_name,
            "source_area_or_zone": self.source_area_or_zone,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "source_crs": self.source_crs,
            "source_geometry": self.source_geometry,
            "census_date": self.census_date,
            "source_status": self.source_status,
            "source_health_status": self.source_health_status,
            "normalized_health_status": self.normalized_health_status,
            "height_m": self.height_m,
            "trunk_girth_cm": self.trunk_girth_cm,
            "canopy_type": self.canopy_type,
            "source_attributes": self.source_attributes,
        }
        serialized = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
            default=_json_default,
        )
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ImportIssueData:
    code: str
    message: str
    severity: str = "error"
    row_number: int | None = None
    source_record_key: str | None = None
    duplicate_of_record_key: str | None = None
    field_name: str | None = None
    value_excerpt: str | None = None

    def __post_init__(self):
        if (
            not isinstance(self.code, str)
            or not self.code.strip()
            or not isinstance(self.message, str)
            or not self.message.strip()
        ):
            raise ValueError("Import issue code and message are required.")
        normalized_code = self.code.strip()
        normalized_message = self.message.strip()
        if len(normalized_code) > 64:
            raise ValueError("Import issue code cannot exceed 64 characters.")
        if len(normalized_message) > 1000:
            raise ValueError("Import issue message cannot exceed 1000 characters.")
        object.__setattr__(self, "code", normalized_code)
        object.__setattr__(self, "message", normalized_message)
        if not isinstance(self.severity, str) or self.severity not in {
            "error",
            "warning",
        }:
            raise ValueError("Import issue severity must be 'error' or 'warning'.")
        if self.row_number is not None and (
            not isinstance(self.row_number, int) or self.row_number < 1
        ):
            raise ValueError("Import issue row number must be positive.")
        if self.source_record_key is not None:
            if not isinstance(self.source_record_key, str):
                raise ValueError("Source record key must be text or None.")
            if not self.source_record_key.strip():
                raise ValueError("Source record key cannot be blank.")
            if len(self.source_record_key.strip()) > 512:
                raise ValueError("Source record key cannot exceed 512 characters.")
            object.__setattr__(
                self, "source_record_key", self.source_record_key.strip()
            )
        if self.severity == "error" and self.source_record_key is None:
            raise ValueError("Rejected records require a source record key.")
        if self.field_name is not None:
            if not isinstance(self.field_name, str) or not self.field_name.strip():
                raise ValueError("Field name must be non-empty text or None.")
            normalized_field_name = self.field_name.strip()
            if len(normalized_field_name) > 128:
                raise ValueError("Field name cannot exceed 128 characters.")
            object.__setattr__(self, "field_name", normalized_field_name)
        if self.duplicate_of_record_key is not None:
            if not isinstance(self.duplicate_of_record_key, str):
                raise ValueError("Duplicate target key must be text or None.")
            if not self.duplicate_of_record_key.strip():
                raise ValueError("Duplicate target key cannot be blank.")
            object.__setattr__(
                self,
                "duplicate_of_record_key",
                self.duplicate_of_record_key.strip(),
            )
        if self.code == DUPLICATE_ISSUE_CODE and (
            self.source_record_key is None
            or self.duplicate_of_record_key is None
            or self.source_record_key == self.duplicate_of_record_key
        ):
            raise ValueError(
                "Duplicate issues require distinct source and duplicate-target keys."
            )
        if self.value_excerpt is not None:
            if not isinstance(self.value_excerpt, str):
                raise ValueError("Value excerpt must be text or None.")
            if len(self.value_excerpt) > 512:
                raise ValueError("Value excerpt cannot exceed 512 characters.")


def validation_issue_identity_key(batch_id, issue):
    if not isinstance(batch_id, int) or batch_id < 1:
        raise ValueError("A persisted batch ID is required for issue identity.")
    if not isinstance(issue, ImportIssueData):
        raise ValueError("Issue identity requires ImportIssueData.")
    payload = {
        "batch_id": batch_id,
        "row_number": issue.row_number if issue.source_record_key is None else None,
        "source_record_key": issue.source_record_key,
        "duplicate_of_record_key": issue.duplicate_of_record_key,
        "severity": issue.severity,
        "code": issue.code.strip(),
        "field_name": issue.field_name.strip() if issue.field_name else None,
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def source_identity_key(source_key, snapshot_key, source_record_key):
    if not isinstance(source_key, str) or not isinstance(source_record_key, str):
        raise ValueError("Source key and source record key must be text.")
    source_key = source_key.strip().lower()
    source_record_key = source_record_key.strip()
    if not _SOURCE_KEY_RE.fullmatch(source_key) or not source_record_key:
        raise ValueError("Source key and source record key are required.")
    if not isinstance(snapshot_key, str) or not _SHA256_RE.fullmatch(snapshot_key):
        raise ValueError("Snapshot key must be a lowercase SHA-256 hex digest.")
    identity = "\0".join((source_key, snapshot_key, source_record_key))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


class OpenCityFileAdapter(Protocol):
    source_key: str

    def inspect_file(self, path: Path) -> SourceInspection:
        """Inspect the publisher's original archive without assuming its format."""
        ...

    def iter_records(
        self, path: Path, inspection: SourceInspection
    ) -> Iterator[NormalizedTreeRecord]:
        """Yield normalized rows while preserving original source values."""
        ...


class KSRSACRestAdapter(Protocol):
    source_key: str

    def inspect_layer(self) -> SourceInspection:
        """Read layer metadata only after the permission gate has passed."""
        ...

    def iter_records(
        self, inspection: SourceInspection
    ) -> Iterator[NormalizedTreeRecord]:
        """Read bounded, ordered pages and retain source-local row identity."""
        ...
