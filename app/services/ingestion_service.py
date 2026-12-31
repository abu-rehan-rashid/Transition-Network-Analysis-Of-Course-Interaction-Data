"""Data ingestion service for UTF-8 CSV and first-worksheet XLSX uploads (FR001, NFR006, D8)."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

import openpyxl

from app.services.models import RawDataset
from config import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES


class IngestionError(ValueError):
    """Raised when an uploaded file cannot be safely read or is unsupported."""


def _safe_filename(filename: str) -> str:
    """Strip any directory components from user-supplied filenames."""
    name = (filename or "").replace("\\", "/").split("/")[-1].strip()
    if not name:
        raise IngestionError("Uploaded file must have a valid filename.")
    return name


def _check_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        supported = ", ".join(ALLOWED_EXTENSIONS)
        raise IngestionError(f"Unsupported file type '{ext or 'none'}'. Supported formats: {supported}.")
    return ext.lstrip(".")


def ingest_bytes(content: bytes, filename: str, max_bytes: int = MAX_UPLOAD_BYTES) -> RawDataset:
    """Parse raw uploaded CSV or XLSX bytes strictly in memory (never persisting raw uploads)."""
    safe_name = _safe_filename(filename)
    fmt = _check_extension(safe_name)

    if not content:
        raise IngestionError("Uploaded file is empty.")
    if len(content) > max_bytes:
        limit_mb = max_bytes / (1024 * 1024)
        raise IngestionError(f"Uploaded file exceeds maximum allowed size of {limit_mb:.0f} MB.")

    if fmt == "csv":
        return _parse_csv(content, safe_name)
    return _parse_xlsx(content, safe_name)


def ingest_file(path: Path | str, max_bytes: int = MAX_UPLOAD_BYTES) -> RawDataset:
    """Read a local file safely into memory and parse it as CSV or XLSX."""
    p = Path(path)
    if not p.is_file():
        raise IngestionError(f"Input file not found: {p.name}")
    size = p.stat().st_size
    if size == 0:
        raise IngestionError("Uploaded file is empty.")
    if size > max_bytes:
        limit_mb = max_bytes / (1024 * 1024)
        raise IngestionError(f"Uploaded file exceeds maximum allowed size of {limit_mb:.0f} MB.")
    return ingest_bytes(p.read_bytes(), p.name, max_bytes=max_bytes)


def _parse_csv(content: bytes, filename: str) -> RawDataset:
    try:
        text = content.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise IngestionError("CSV file must be valid UTF-8 encoded text.") from exc

    if "\x00" in text:
        raise IngestionError("CSV file contains null bytes and cannot be read safely.")

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header_row = next(reader)
    except StopIteration as exc:
        raise IngestionError("CSV file contains no header row.") from exc
    except csv.Error as exc:
        raise IngestionError("CSV file is malformed or unreadable.") from exc

    headers = tuple(cell.strip() for cell in header_row)
    if not any(headers):
        raise IngestionError("CSV header row is empty.")

    rows: list[tuple[int, list[Any]]] = []
    try:
        for file_row_num, row in enumerate(reader, start=2):
            rows.append((file_row_num, row))
    except csv.Error as exc:
        raise IngestionError("CSV file contains malformed quoting or row structure.") from exc

    return RawDataset(
        filename=filename,
        file_format="csv",
        headers=headers,
        rows=rows,
        raw_byte_count=len(content),
    )


def _parse_xlsx(content: bytes, filename: str) -> RawDataset:
    wb = None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise IngestionError("XLSX file is corrupted, password-protected, or unreadable.") from exc

    try:
        if not wb.worksheets:
            raise IngestionError("XLSX workbook contains no worksheets.")
        ws = wb.worksheets[0]  # A chartsheet can precede the first worksheet.
        row_iter = ws.iter_rows(values_only=True)
        try:
            header_raw = next(row_iter)
        except StopIteration as exc:
            raise IngestionError("First worksheet of XLSX file is empty (no header row).") from exc

        headers = tuple("" if c is None else str(c).strip() for c in header_raw)
        if not any(headers):
            raise IngestionError("First worksheet header row is empty.")

        rows: list[tuple[int, list[Any]]] = []
        for file_row_num, raw_vals in enumerate(row_iter, start=2):
            # Preserve exact native Python types (int, float, bool, datetime, date, str, None)
            rows.append((file_row_num, list(raw_vals)))

        return RawDataset(
            filename=filename,
            file_format="xlsx",
            headers=headers,
            rows=rows,
            raw_byte_count=len(content),
        )
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError("Cannot read the first XLSX worksheet.") from exc
    finally:
        if wb is not None:
            wb.close()
