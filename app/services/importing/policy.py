class SourcePermissionError(PermissionError):
    pass


def _require_verified_permission(source):
    if (
        source.reuse_status != "approved"
        or source.reuse_verified_at is None
        or source.reuse_verified_by_id is None
        or not source.reuse_evidence_reference
    ):
        raise SourcePermissionError(
            f"Reuse permission for data source '{source.code}' is not verified."
        )


def require_source_ingestion(source):
    _require_verified_permission(source)
    if not source.ingestion_enabled:
        raise SourcePermissionError(
            f"Ingestion is disabled for data source '{source.code}'."
        )


def require_source_public_display(source):
    _require_verified_permission(source)
    if not source.public_display_enabled:
        raise SourcePermissionError(
            f"Public display is disabled for data source '{source.code}'."
        )
