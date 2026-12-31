"""Preprocessing and deterministic run-specific pseudonymization (FR003, NFR005, SDD Section 5.1)."""

from __future__ import annotations

from datetime import datetime

from app.services.models import CleanedDataset, CleanedEvent, ValidationResult
from config import PREVIEW_ROW_LIMIT, PSEUDONYM_MIN_DIGITS, PSEUDONYM_PREFIX


def format_utc_iso(dt: datetime) -> str:
    """Format normalized UTC datetime losslessly as ISO 8601 with trailing 'Z'."""
    return dt.isoformat().replace("+00:00", "Z")


def preprocess_and_pseudonymize(validation: ValidationResult) -> CleanedDataset:
    """Generate deterministic pseudonyms and unique integer log_ids, discarding the ID map immediately."""
    if validation.status == "rejected" or not validation.validated_rows:
        raise ValueError("Cannot preprocess a rejected dataset with no usable records.")

    # Deterministic lexicographic sort of original user_ids -> S000001, S000002, ...
    unique_original_ids = sorted({vr.user_id for vr in validation.validated_rows})
    width = max(PSEUDONYM_MIN_DIGITS, len(str(len(unique_original_ids))))
    pseudonym_map: dict[str, str] = {
        orig_id: f"{PSEUDONYM_PREFIX}{idx:0{width}d}"
        for idx, orig_id in enumerate(unique_original_ids, start=1)
    }

    log_id_generated = not validation.has_log_id_column
    events: list[CleanedEvent] = []

    # Preserve original input row order when assigning generated log_ids
    ordered_rows = sorted(validation.validated_rows, key=lambda r: r.input_index)
    for seq_id, vr in enumerate(ordered_rows, start=1):
        assigned_log_id = seq_id if log_id_generated else int(vr.log_id)  # type: ignore[arg-type]
        events.append(
            CleanedEvent(
                log_id=assigned_log_id,
                user_id=pseudonym_map[vr.user_id],
                timestamp_utc=vr.timestamp_utc,
                timestamp_iso=format_utc_iso(vr.timestamp_utc),
                activity_name=vr.activity_name,
                input_index=vr.input_index,
            )
        )

    student_ids = sorted(pseudonym_map.values())
    # Explicitly discard original-to-pseudonym mapping in memory immediately
    pseudonym_map.clear()
    del pseudonym_map

    preview_rows = [
        {
            "log_id": ev.log_id,
            "user_id": ev.user_id,
            "activity_name": ev.activity_name,
            "timestamp": ev.timestamp_iso,
        }
        for ev in events[:PREVIEW_ROW_LIMIT]
    ]

    return CleanedDataset(
        events=events,
        student_ids=student_ids,
        preview_rows=preview_rows,
        log_id_generated=log_id_generated,
        duplicate_assumption_applies=log_id_generated,
        uploader_single_course_notice=(validation.course_id_status != "single_course_verified_by_column"),
        course_id_status=validation.course_id_status,
    )
