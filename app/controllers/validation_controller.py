"""Validation controller coordinating safe ingestion & structural checks (SDD Figure 1)."""

from __future__ import annotations

from werkzeug.datastructures import FileStorage

from app.services.ingestion_service import IngestionError, ingest_bytes
from app.services.models import RawDataset


def read_uploaded_dataset(file_storage: FileStorage | None, max_bytes: int) -> RawDataset:
    """Validate upload presence and parse CSV/XLSX strictly in memory (raw bytes never saved to disk)."""
    if file_storage is None or not (file_storage.filename or "").strip():
        raise IngestionError("Please select a UTF-8 CSV or XLSX file before uploading.")
    try:
        content = file_storage.read()
        return ingest_bytes(content, file_storage.filename or "", max_bytes=max_bytes)
    finally:
        file_storage.close()
