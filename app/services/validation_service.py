"""Dataset validation service implementing FR002 and SDD Section 5.1 (D2, D3, D4).

Mutually exclusive row exclusion precedence:
  1. malformed_row_columns  (row column count != header column count)
  2. invalid_log_id         (only when log_id column exists; D3 strict integer rules)
  3. invalid_user_id        (missing, boolean, non-finite, fractional, or blank text)
  4. invalid_activity_name  (missing, boolean, non-finite, or blank after normalization)
  5. invalid_timestamp      (missing, pure date, non-ISO-8601, ambiguous, or invalid calendar/offset)
  6. conflicting_log_id     (only when log_id exists; excludes ALL rows sharing conflicting ID)
  7. duplicate_log_id       (when log_id exists; keeps earliest valid row for identical tuple)
     OR duplicate_event_tuple (when log_id absent; keeps earliest valid row for identical tuple)
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

from app.services.models import RawDataset, RowExclusion, ValidatedRow, ValidationResult
from config import (
    FLOAT64_EXACT_INT_MAX,
    OPTIONAL_COLUMNS,
    REQUIRED_COLUMNS,
    SQLITE_INT64_MAX,
    SQLITE_INT64_MIN,
)

_INT_STR_RE = re.compile(r"^[+-]?[0-9]+$")
_ISO_DATETIME_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})[T ](?P<time>\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?)"
    r"(?P<tz>Z|z|[+-]\d{2}:?\d{2})?$"
)


def normalize_activity_name(raw: Any) -> str | None:
    """Trim, collapse internal whitespace, and apply Unicode case folding (D2)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, float) and not math.isfinite(raw):
        return None
    if isinstance(raw, (datetime, date)):
        return None
    text = str(raw)
    normalized = " ".join(text.strip().split()).casefold()
    return normalized if normalized else None


def normalize_user_id(raw: Any) -> str | None:
    """Normalize user_id while preserving leading zeros in textual identifiers."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, float):
        if not math.isfinite(raw) or abs(raw) > FLOAT64_EXACT_INT_MAX or not raw.is_integer():
            return None
        return str(int(raw))
    if isinstance(raw, (datetime, date)):
        return None
    text = str(raw).strip()
    return text if text else None


def parse_log_id(raw: Any) -> int | None:
    """Strictly parse log_id per D3 without rounding or floating-point precision loss."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        if SQLITE_INT64_MIN <= raw <= SQLITE_INT64_MAX:
            return raw
        return None
    if isinstance(raw, float):
        if not math.isfinite(raw) or abs(raw) > FLOAT64_EXACT_INT_MAX or not raw.is_integer():
            return None
        val = int(raw)
        return val if SQLITE_INT64_MIN <= val <= SQLITE_INT64_MAX else None
    if isinstance(raw, str):
        s = raw.strip()
        if not s or not _INT_STR_RE.fullmatch(s):
            return None
        try:
            val = int(s, 10)
        except ValueError:
            return None
        return val if SQLITE_INT64_MIN <= val <= SQLITE_INT64_MAX else None
    return None


def parse_timestamp_utc(raw: Any) -> datetime | None:
    """Validate ISO 8601 date-and-time string or native Excel datetime and normalize to UTC."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            return raw.replace(tzinfo=timezone.utc)
        return raw.astimezone(timezone.utc)
    if isinstance(raw, date):
        # Pure date without time component is rejected per SDD Section 5.1
        return None
    if not isinstance(raw, str):
        return None

    s = raw.strip()
    match = _ISO_DATETIME_RE.fullmatch(s)
    if not match:
        return None

    zone = match["tz"]
    if zone and len(zone) > 1 and int(zone[-2:]) >= 60:
        return None
    iso_candidate = s
    if iso_candidate.endswith(("Z", "z")):
        iso_candidate = iso_candidate[:-1] + "+00:00"

    try:
        dt = datetime.fromisoformat(iso_candidate)
    except ValueError:
        return None

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    try:
        return dt.astimezone(timezone.utc)
    except OverflowError:
        return None


def _normalize_course_id_cell(raw: Any) -> str | None:
    """Return trimmed non-empty course_id string, or None when blank."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, float):
        if not math.isfinite(raw):
            return "__INVALID_NONFINITE__"
        if abs(raw) <= FLOAT64_EXACT_INT_MAX and raw.is_integer():
            return str(int(raw))
        return str(raw).strip()
    text = str(raw).strip()
    return text if text else None


def _rejected(raw: RawDataset, errors: list[str], *, has_log_id: bool = False, course_status: str = "absent", ignored: tuple[str, ...] = ()) -> ValidationResult:
    return ValidationResult(
        status="rejected",
        filename=raw.filename,
        file_format=raw.file_format,
        input_row_count=len(raw.rows),
        retained_row_count=0,
        excluded_row_count=len(raw.rows),
        has_log_id_column=has_log_id,
        course_id_status=course_status,
        errors=errors,
        raw_headers=raw.headers,
        ignored_columns=ignored,
    )


def validate_dataset(raw: RawDataset, *, max_recorded_exclusions: int | None = None) -> ValidationResult:
    """Validate uploaded raw dataset structure, course scope, field rules, and event identity."""
    headers = raw.headers
    header_counts: dict[str, int] = defaultdict(int)
    for h in headers:
        header_counts[h] += 1

    # Duplicate header check (trimmed exact names)
    duplicates = sorted(h for h, cnt in header_counts.items() if h and cnt > 1)
    if duplicates:
        return _rejected(
            raw,
            ["Duplicate column headers detected. Use a unique name for each column."],
        )

    # Required canonical header check
    missing_req = [col for col in REQUIRED_COLUMNS if col not in header_counts]
    if missing_req:
        return _rejected(
            raw,
            [f"Missing required column header(s): {', '.join(missing_req)}."],
        )

    col_idx = {h: idx for idx, h in enumerate(headers) if h}
    has_log_id = "log_id" in col_idx
    has_course_id = "course_id" in col_idx
    known_cols = set(REQUIRED_COLUMNS) | set(OPTIONAL_COLUMNS)
    ignored_cols = tuple(h for h in headers if h and h not in known_cols)

    expected_len = len(headers)

    # Optional course_id validation (D4) — checked across entire dataset before row cleaning
    course_id_status = "absent"
    warnings: list[str] = []
    if has_course_id:
        c_idx = col_idx["course_id"]
        distinct_courses: set[str] = set()
        blank_course_rows = 0
        populated_course_rows = 0
        invalid_course_rows = 0
        for _, values in raw.rows:
            if c_idx >= len(values):
                blank_course_rows += 1
                continue
            val = values[c_idx]
            norm_c = _normalize_course_id_cell(val)
            if isinstance(val, bool):
                invalid_course_rows += 1
            elif norm_c == "__INVALID_NONFINITE__":
                invalid_course_rows += 1
            elif norm_c is None:
                blank_course_rows += 1
            else:
                populated_course_rows += 1
                distinct_courses.add(norm_c)

        if invalid_course_rows > 0:
            return _rejected(
                raw,
                ["Invalid course_id value(s) detected (Boolean or non-finite values are not permitted)."],
                has_log_id=has_log_id,
                ignored=ignored_cols,
            )
        if populated_course_rows == 0:
            course_id_status = "all_blank_treated_as_absent"
            warnings.append(
                "The optional course_id column is completely blank and is treated as absent. "
                "The uploader is responsible for ensuring this dataset contains exactly one course."
            )
        elif blank_course_rows > 0:
            return _rejected(
                raw,
                [
                    "Ambiguous course_id column: contains a mix of populated and blank values. "
                    "Provide a single consistent course_id or remove the column for single-course data."
                ],
                has_log_id=has_log_id,
                ignored=ignored_cols,
            )
        elif len(distinct_courses) > 1:
            return _rejected(
                raw,
                [
                    f"Mixed-course dataset rejected: {len(distinct_courses)} distinct course_id values "
                    "were detected. Each upload must contain exactly one course."
                ],
                has_log_id=has_log_id,
                ignored=ignored_cols,
            )
        else:
            course_id_status = "single_course_verified_by_column"
    else:
        warnings.append(
            "No course_id column supplied. The uploader is responsible for ensuring this dataset "
            "contains interactions from exactly one course."
        )

    if ignored_cols:
        warnings.append(
            f"Ignored {len(ignored_cols)} additional column(s) outside the input schema."
        )

    # Pass 1: per-row structural & field validation with strict mutually exclusive precedence
    exclusion_counts: dict[str, int] = defaultdict(int)
    exclusions: list[RowExclusion] = []

    def record_exclusion(row_number: int, reason: str, detail: str) -> None:
        exclusion_counts[reason] += 1
        if max_recorded_exclusions is None or len(exclusions) < max_recorded_exclusions:
            exclusions.append(RowExclusion(row_number=row_number, reason=reason, detail=detail))

    pass1_valid: list[ValidatedRow] = []
    u_idx = col_idx["user_id"]
    a_idx = col_idx["activity_name"]
    t_idx = col_idx["timestamp"]
    l_idx = col_idx["log_id"] if has_log_id else -1

    for input_idx, (file_row_num, values) in enumerate(raw.rows):
        if len(values) != expected_len:
            # Handle Excel read_only trailing-None trimming only if shorter than expected
            if raw.file_format == "xlsx" and len(values) < expected_len:
                padded = list(values) + [None] * (expected_len - len(values))
            else:
                record_exclusion(
                    file_row_num,
                    "malformed_row_columns",
                    f"Expected {expected_len} column(s), found {len(values)}.",
                )
                continue
        else:
            padded = values

        # Precedence 2: log_id (when column present)
        parsed_log_id: int | None = None
        if has_log_id:
            parsed_log_id = parse_log_id(padded[l_idx])
            if parsed_log_id is None:
                record_exclusion(
                    file_row_num,
                    "invalid_log_id",
                    "log_id must be a valid non-Boolean, finite, exact integer within SQLite 64-bit range.",
                )
                continue

        # Precedence 3: user_id (no raw identifier echoed in detail!)
        norm_user = normalize_user_id(padded[u_idx])
        if norm_user is None:
            record_exclusion(
                file_row_num,
                "invalid_user_id",
                "user_id is missing, empty, Boolean, non-finite, or fractional.",
            )
            continue

        # Precedence 4: activity_name
        norm_activity = normalize_activity_name(padded[a_idx])
        if norm_activity is None:
            record_exclusion(
                file_row_num,
                "invalid_activity_name",
                "activity_name is missing, empty after normalization, Boolean, or invalid.",
            )
            continue

        # Precedence 5: timestamp
        norm_ts = parse_timestamp_utc(padded[t_idx])
        if norm_ts is None:
            record_exclusion(
                file_row_num,
                "invalid_timestamp",
                "timestamp must be a valid ISO 8601 date-and-time string or native Excel datetime.",
            )
            continue

        pass1_valid.append(
            ValidatedRow(
                row_number=file_row_num,
                input_index=input_idx,
                log_id=parsed_log_id,
                user_id=norm_user,
                activity_name=norm_activity,
                timestamp_utc=norm_ts,
            )
        )

    # Pass 2: event identity, conflict detection, and deduplication (D3)
    retained_rows: list[ValidatedRow] = []
    if has_log_id:
        by_id: dict[int, list[ValidatedRow]] = defaultdict(list)
        for vr in pass1_valid:
            assert vr.log_id is not None
            by_id[vr.log_id].append(vr)

        conflicting_ids: set[int] = set()
        for lid, group in by_id.items():
            if len(group) > 1:
                tuples = {(g.user_id, g.timestamp_utc, g.activity_name) for g in group}
                if len(tuples) > 1:
                    conflicting_ids.add(lid)

        seen_ids: set[int] = set()
        for vr in pass1_valid:
            assert vr.log_id is not None
            if vr.log_id in conflicting_ids:
                record_exclusion(
                    vr.row_number,
                    "conflicting_log_id",
                    f"log_id {vr.log_id} appears with conflicting normalized event values; all rows for this ID excluded.",
                )
            elif vr.log_id in seen_ids:
                record_exclusion(
                    vr.row_number,
                    "duplicate_log_id",
                    f"Duplicate log_id {vr.log_id} with identical normalized values; earliest input row retained.",
                )
            else:
                seen_ids.add(vr.log_id)
                retained_rows.append(vr)
    else:
        seen_tuples: set[tuple[str, datetime, str]] = set()
        for vr in pass1_valid:
            key = (vr.user_id, vr.timestamp_utc, vr.activity_name)
            if key in seen_tuples:
                record_exclusion(
                    vr.row_number,
                    "duplicate_event_tuple",
                    "Duplicate normalized (user_id, timestamp, activity_name) without log_id; earliest row retained.",
                )
            else:
                seen_tuples.add(key)
                retained_rows.append(vr)
        warnings.append(
            "No log_id column supplied: unique integer IDs are generated and exact duplicate "
            "(user_id, timestamp, activity_name) tuples are deduplicated. Identical legitimate "
            "events at the exact same timestamp cannot be distinguished without event IDs."
        )

    retained_count = len(retained_rows)
    excluded_count = sum(exclusion_counts.values())
    input_count = len(raw.rows)
    assert input_count == retained_count + excluded_count

    exclusions.sort(key=lambda e: e.row_number)

    if retained_count == 0:
        return ValidationResult(
            status="rejected",
            filename=raw.filename,
            file_format=raw.file_format,
            input_row_count=input_count,
            retained_row_count=0,
            excluded_row_count=excluded_count,
            has_log_id_column=has_log_id,
            course_id_status=course_id_status,
            exclusion_counts=dict(sorted(exclusion_counts.items())),
            exclusions=exclusions,
            errors=["Dataset rejected: no usable interaction records remain after validation and cleaning."],
            warnings=warnings,
            validated_rows=[],
            raw_headers=headers,
            ignored_columns=ignored_cols,
        )

    status = "accepted" if excluded_count == 0 else "accepted_with_exclusions"
    return ValidationResult(
        status=status,
        filename=raw.filename,
        file_format=raw.file_format,
        input_row_count=input_count,
        retained_row_count=retained_count,
        excluded_row_count=excluded_count,
        has_log_id_column=has_log_id,
        course_id_status=course_id_status,
        exclusion_counts=dict(sorted(exclusion_counts.items())),
        exclusions=exclusions,
        errors=[],
        warnings=warnings,
        validated_rows=retained_rows,
        raw_headers=headers,
        ignored_columns=ignored_cols,
    )
