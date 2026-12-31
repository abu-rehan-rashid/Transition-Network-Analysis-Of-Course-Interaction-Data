"""Phase Three unit tests for ingestion, validation, normalization & pseudonymization (T01, FR001-FR003, D2-D4)."""

from __future__ import annotations

import io
from datetime import datetime, timezone

import openpyxl
import pytest

from app.services.ingestion_service import IngestionError, ingest_bytes
from app.services.preprocessing_service import preprocess_and_pseudonymize
from app.services.validation_service import (
    normalize_activity_name,
    parse_log_id,
    parse_timestamp_utc,
    validate_dataset,
)


def _xlsx_bytes(headers: list, rows: list[list], second_sheet_rows: list[list] | None = None) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    if second_sheet_rows is not None:
        ws2 = wb.create_sheet("Sheet2")
        for r in second_sheet_rows:
            ws2.append(r)
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


class TestNormalizationAndParsing:
    def test_activity_name_normalization_d2(self) -> None:
        assert normalize_activity_name("  Lecture   Video\t1 ") == "lecture video 1"
        assert normalize_activity_name("Straße") == "strasse"  # Unicode casefold
        assert normalize_activity_name("   ") is None
        assert normalize_activity_name(None) is None
        assert normalize_activity_name(True) is None
        assert normalize_activity_name(float("nan")) is None

    def test_parse_log_id_strict_d3(self) -> None:
        assert parse_log_id(101) == 101
        assert parse_log_id(-5) == -5
        assert parse_log_id("  0101 ") == 101
        assert parse_log_id(101.0) == 101  # native Excel exact integer float
        # Rejected cases
        assert parse_log_id(True) is None
        assert parse_log_id(False) is None
        assert parse_log_id("true") is None
        assert parse_log_id(101.5) is None
        assert parse_log_id("101.0") is None  # string float rejected
        assert parse_log_id("101.5") is None
        assert parse_log_id(float("inf")) is None
        assert parse_log_id(float("nan")) is None
        assert parse_log_id(float(2**54)) is None  # float64 precision lost
        assert parse_log_id(2**63) is None  # out of SQLite int64 range
        assert parse_log_id(-(2**63) - 1) is None
        assert parse_log_id("") is None
        assert parse_log_id(None) is None

    def test_parse_timestamp_utc(self) -> None:
        assert parse_timestamp_utc("2024-03-01T12:00:00Z") == datetime(2024, 3, 1, 12, 0, tzinfo=timezone.utc)
        assert parse_timestamp_utc("2024-03-01T14:00:00+02:00") == datetime(2024, 3, 1, 12, 0, tzinfo=timezone.utc)
        assert parse_timestamp_utc("2024-03-01 12:00:00") == datetime(2024, 3, 1, 12, 0, tzinfo=timezone.utc)
        assert parse_timestamp_utc(datetime(2024, 3, 1, 12, 0)) == datetime(2024, 3, 1, 12, 0, tzinfo=timezone.utc)
        # Rejected ambiguous or date-only values
        assert parse_timestamp_utc("2024-03-01") is None
        assert parse_timestamp_utc(datetime(2024, 3, 1).date()) is None
        assert parse_timestamp_utc("01/03/2024 12:00:00") is None
        assert parse_timestamp_utc("2024-02-30T10:00:00Z") is None
        assert parse_timestamp_utc("yesterday") is None
        assert parse_timestamp_utc(True) is None


class TestIngestionErrors:
    def test_unsupported_extension_and_empty_and_corrupt(self) -> None:
        with pytest.raises(IngestionError, match="Unsupported"):
            ingest_bytes(b"a,b\n1,2\n", "data.txt")
        with pytest.raises(IngestionError, match="empty"):
            ingest_bytes(b"", "data.csv")
        with pytest.raises(IngestionError, match="UTF-8"):
            ingest_bytes(b"\xff\xfe\x00invalid", "bad.csv")
        with pytest.raises(IngestionError, match="corrupted|unreadable"):
            ingest_bytes(b"not an xlsx zip", "bad.xlsx")
        with pytest.raises(IngestionError, match="maximum allowed size"):
            ingest_bytes(b"x" * 20, "big.csv", max_bytes=10)

    def test_xlsx_reads_first_worksheet_only_and_preserves_leading_zeros(self) -> None:
        data = _xlsx_bytes(
            ["user_id", "activity_name", "timestamp", "log_id"],
            [["00123", "  Lecture ", datetime(2024, 1, 1, 10, 0, 0), 101.0]],
            second_sheet_rows=[["user_id", "activity_name", "timestamp"], ["999", "Wrong", "2024-01-01T10:00:00Z"]],
        )
        raw = ingest_bytes(data, "sample.xlsx")
        res = validate_dataset(raw)
        assert res.status == "accepted"
        assert res.retained_row_count == 1
        assert res.validated_rows[0].user_id == "00123"
        assert res.validated_rows[0].log_id == 101
        assert res.validated_rows[0].activity_name == "lecture"


class TestValidationAndEventIdentity:
    def test_header_errors_missing_and_duplicate(self) -> None:
        raw_miss = ingest_bytes(b"user_id,activity_name\n1,Quiz\n", "m.csv")
        res_miss = validate_dataset(raw_miss)
        assert res_miss.status == "rejected"
        assert "timestamp" in res_miss.errors[0]

        raw_dup = ingest_bytes(b"user_id, user_id ,activity_name,timestamp\n1,1,Quiz,2024-01-01T10:00:00Z\n", "d.csv")
        res_dup = validate_dataset(raw_dup)
        assert res_dup.status == "rejected"
        assert "Duplicate" in res_dup.errors[0]

    def test_course_id_rules_d4(self) -> None:
        # Mixed courses rejected
        csv_mixed = (
            b"user_id,activity_name,timestamp,course_id\n"
            b"u1,Lecture,2024-01-01T10:00:00Z,CS101\n"
            b"u2,Lecture,2024-01-01T10:05:00Z,CS102\n"
        )
        assert validate_dataset(ingest_bytes(csv_mixed, "mix.csv")).status == "rejected"

        # Mixed blank and populated rejected
        csv_partial = (
            b"user_id,activity_name,timestamp,course_id\n"
            b"u1,Lecture,2024-01-01T10:00:00Z,CS101\n"
            b"u2,Lecture,2024-01-01T10:05:00Z,\n"
        )
        assert validate_dataset(ingest_bytes(csv_partial, "part.csv")).status == "rejected"

        # Completely blank treated as absent
        csv_blank = (
            b"user_id,activity_name,timestamp,course_id\n"
            b"u1,Lecture,2024-01-01T10:00:00Z,   \n"
        )
        res_blank = validate_dataset(ingest_bytes(csv_blank, "blank.csv"))
        assert res_blank.status == "accepted"
        assert res_blank.course_id_status == "all_blank_treated_as_absent"

        # Single consistent course accepted
        csv_one = (
            b"user_id,activity_name,timestamp,course_id\n"
            b"u1,Lecture,2024-01-01T10:00:00Z, CS101 \n"
            b"u2,Quiz,2024-01-01T10:05:00Z,CS101\n"
        )
        res_one = validate_dataset(ingest_bytes(csv_one, "one.csv"))
        assert res_one.status == "accepted"
        assert res_one.course_id_status == "single_course_verified_by_column"

    def test_log_id_conflict_duplicate_and_distinct_repeated_events_d3(self) -> None:
        csv_data = (
            b"log_id,user_id,activity_name,timestamp\n"
            # Identical repeated ID across timezone offset normalization -> keep earliest (row 2)
            b"1,SECRET_A,Lecture,2024-01-01T10:00:00Z\n"
            b"1,SECRET_A,  lecture ,2024-01-01T12:00:00+02:00\n"
            # Conflicting ID -> BOTH rows excluded (rows 4 and 5)
            b"2,SECRET_A,Quiz,2024-01-01T10:05:00Z\n"
            b"2,SECRET_A,Reading,2024-01-01T10:05:00Z\n"
            # Distinct IDs for legitimate repeated identical events -> BOTH retained
            b"3,SECRET_A,Quiz,2024-01-01T10:10:00Z\n"
            b"4,SECRET_A,Quiz,2024-01-01T10:10:00Z\n"
            # Invalid log_id sharing row with missing timestamp -> invalid_log_id takes precedence
            b"bad,SECRET_B,Quiz,not-a-date\n"
        )
        res = validate_dataset(ingest_bytes(csv_data, "ids.csv"))
        assert res.status == "accepted_with_exclusions"
        assert res.input_row_count == 7
        assert res.retained_row_count == 3  # log_ids 1, 3, 4
        assert res.excluded_row_count == 4
        assert res.exclusion_counts == {
            "conflicting_log_id": 2,
            "duplicate_log_id": 1,
            "invalid_log_id": 1,
        }
        assert sum(res.exclusion_counts.values()) + res.retained_row_count == res.input_row_count

        # Verify raw user_id NEVER appears in exclusion details
        for ex in res.exclusions:
            assert "SECRET_A" not in ex.detail
            assert "SECRET_B" not in ex.detail

        cleaned = preprocess_and_pseudonymize(res)
        assert cleaned.log_id_generated is False
        assert [ev.log_id for ev in cleaned.events] == [1, 3, 4]
        assert all(ev.user_id == "S000001" for ev in cleaned.events)
        assert "SECRET_A" not in str(cleaned.preview_rows)

    def test_no_log_id_deduplicates_exact_tuples_and_generates_ids(self) -> None:
        csv_data = (
            b"user_id,activity_name,timestamp,student_name\n"
            b"0002,Lecture,2024-01-01T10:00:00Z,Alice\n"
            b"0002,  lecture ,2024-01-01T10:00:00+00:00,Alice\n"
            b"0001,Reading,2024-01-01T10:00:00Z,Bob\n"
        )
        res = validate_dataset(ingest_bytes(csv_data, "nolid.csv"))
        assert res.status == "accepted_with_exclusions"
        assert res.exclusion_counts == {"duplicate_event_tuple": 1}
        assert "student_name" in res.ignored_columns

        cleaned = preprocess_and_pseudonymize(res)
        assert cleaned.log_id_generated is True
        assert cleaned.duplicate_assumption_applies is True
        # Sorted original IDs: '0001' -> S000001, '0002' -> S000002
        by_id = {ev.log_id: (ev.user_id, ev.activity_name) for ev in cleaned.events}
        assert by_id == {1: ("S000002", "lecture"), 2: ("S000001", "reading")}
        # Names never retained
        assert "Alice" not in str(cleaned.preview_rows)
        assert "Bob" not in str(cleaned.preview_rows)

    def test_mutually_exclusive_no_usable_rows_rejected(self) -> None:
        csv_data = (
            b"user_id,activity_name,timestamp\n"
            b",Lecture,2024-01-01T10:00:00Z\n"
            b"u1,   ,2024-01-01T10:00:00Z\n"
            b"u1,Lecture,not-a-date\n"
            b"u1,Lecture\n"  # ragged row
        )
        res = validate_dataset(ingest_bytes(csv_data, "empty_valid.csv"))
        assert res.status == "rejected"
        assert res.retained_row_count == 0
        assert res.exclusion_counts == {
            "invalid_activity_name": 1,
            "invalid_timestamp": 1,
            "invalid_user_id": 1,
            "malformed_row_columns": 1,
        }


def test_first_worksheet_can_follow_a_chart_sheet():
    from openpyxl.chart import BarChart, Reference

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["user_id", "activity_name", "timestamp", "other"])
    sheet.append(["001", "Lecture", "2026-01-01T10:05Z", 1])
    chart = BarChart()
    chart.add_data(Reference(sheet, min_col=4, min_row=2, max_row=2))
    workbook.create_chartsheet("Overview", 0).add_chart(chart)
    output = io.BytesIO()
    workbook.save(output)
    result = validate_dataset(ingest_bytes(output.getvalue(), "course.xlsx"))
    assert result.status == "accepted"
    assert result.validated_rows[0].user_id == "001"
