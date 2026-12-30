"""Interaction sequence generation with stable tie handling (FR004, UC004, SDD Section 5.1)."""

from __future__ import annotations

from collections import Counter, defaultdict

from app.services.models import CleanedDataset, CleanedEvent, SequenceResult, TimestampTieSummary


def generate_sequences(cleaned: CleanedDataset, *, sample_limit: int = 20) -> SequenceResult:
    """Group cleaned events by pseudonym and order chronologically with stable input row tie-break."""
    grouped: dict[str, list[CleanedEvent]] = defaultdict(list)
    for ev in cleaned.events:
        grouped[ev.user_id].append(ev)

    sequences: dict[str, list[CleanedEvent]] = {}
    single_students: list[str] = []
    tied_group_count = 0
    excess_tied_row_count = 0
    affected_students: list[str] = []

    for sid in cleaned.student_ids:
        ev_list = grouped.get(sid, [])
        # Exact chronological sort by UTC datetime, then original input row index
        ev_list.sort(key=lambda e: (e.timestamp_utc, e.input_index))
        sequences[sid] = ev_list

        if len(ev_list) == 1:
            single_students.append(sid)

        ts_counts = Counter(e.timestamp_utc for e in ev_list)
        student_has_tie = False
        for cnt in ts_counts.values():
            if cnt > 1:
                tied_group_count += 1
                excess_tied_row_count += cnt - 1
                student_has_tie = True
        if student_has_tie:
            affected_students.append(sid)

    return SequenceResult(
        sequences=sequences,
        single_interaction_students=single_students,
        tie_summary=TimestampTieSummary(
            tied_group_count=tied_group_count,
            excess_tied_row_count=excess_tied_row_count,
            affected_student_count=len(affected_students),
            affected_students_sample=affected_students[:sample_limit],
        ),
    )
