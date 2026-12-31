"""Phase Three tests for SQLite 5-entity schema, FK integrity, privacy & run isolation (T05, NFR005, D8)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.data.db import connect, verify_database_integrity
from app.data.run_store import RunStore
from app.services.pipeline_service import run_pipeline_bytes


SAMPLE_CSV = (
    "user_id,activity_name,timestamp,student_name\n"
    "ORIG_ALICE,Lecture,2024-01-01T10:00:00Z,Alice Secret\n"
    "ORIG_ALICE,Quiz,2024-01-01T10:10:00Z,Alice Secret\n"
    "ORIG_BOB,Lecture,2024-01-02T10:00:00Z,Bob Secret\n"
    "ORIG_BOB,Video,2024-01-02T10:15:00Z,Bob Secret\n"
    "ORIG_BOB,Quiz,2024-01-02T10:30:00Z,Bob Secret\n"
    "ORIG_CAROL,Reading,2024-01-03T10:00:00Z,Carol Secret\n"
).encode("utf-8")


def test_sqlite_schema_integrity_and_no_raw_identifiers(tmp_path: Path) -> None:
    store = RunStore(root_dir=tmp_path)
    result = run_pipeline_bytes(SAMPLE_CSV, "sample.csv", run_store=store, persist=True)

    assert result.run_id is not None
    assert result.db_path is not None
    integrity = verify_database_integrity(result.db_path)
    assert integrity["foreign_key_violations"] == []
    assert integrity["non_null_student_names"] == 0
    assert integrity["row_counts"] == {
        "STUDENT": 3,
        "LMS_LOGS": 6,
        "TRANSITIONS": 3,  # (A: L->Q), (B: L->V, V->Q)
        "NETWORK_METRICS": 3,
        "CLUSTERS": 3,
    }

    # Verify original identifiers and names NEVER appear anywhere in SQLite DB
    conn = connect(result.db_path)
    try:
        dump = "\n".join(conn.iterdump())
        for secret in ("ORIG_ALICE", "ORIG_BOB", "ORIG_CAROL", "Alice Secret", "Bob Secret", "Carol Secret"):
            assert secret not in dump

        # Confirm FK enforcement rejects invalid child insert
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO LMS_LOGS (log_id, user_id, timestamp, activity_name) "
                "VALUES (999, 'NONEXISTENT', '2024-01-01T00:00:00Z', 'quiz')"
            )

        # Confirm UNIQUE(user_id, from_activity, to_activity) enforced on TRANSITIONS
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO TRANSITIONS (trans_id, user_id, from_activity, to_activity, weight) "
                "VALUES (999, 'S000001', 'lecture', 'quiz', 1.0)"
            )
    finally:
        conn.close()

    assert store.delete_run(result.run_id) is True
    assert store.list_runs() == []


def test_run_isolation_and_path_traversal_protection(tmp_path: Path) -> None:
    store = RunStore(root_dir=tmp_path)
    r1 = run_pipeline_bytes(SAMPLE_CSV, "run1.csv", run_store=store, persist=True)
    r2 = run_pipeline_bytes(SAMPLE_CSV, "run2.csv", run_store=store, persist=True)

    assert r1.run_id != r2.run_id
    assert len(store.list_runs()) == 2

    # Deleting run 1 must leave run 2 completely intact
    assert store.delete_run(r1.run_id) is True
    assert store.get_db_path(r1.run_id) is None
    assert store.get_db_path(r2.run_id) is not None
    assert verify_database_integrity(r2.db_path)["row_counts"]["STUDENT"] == 3

    # Path traversal rejected
    for bad_id in ("../escape", "..\\escape", "not-hex", "0" * 31, "0" * 33):
        with pytest.raises(ValueError, match="Invalid run identifier"):
            store.delete_run(bad_id)

    # Cleanup all removes remaining run
    removed = store.cleanup_all_runs()
    assert removed == 1
    assert store.list_runs() == []


def test_clustering_unavailable_stores_null_cluster_id(tmp_path: Path) -> None:
    tiny_csv = b"user_id,activity_name,timestamp\nU1,Lecture,2024-01-01T10:00:00Z\n"
    store = RunStore(root_dir=tmp_path)
    res = run_pipeline_bytes(tiny_csv, "tiny.csv", run_store=store, persist=True)
    integrity = verify_database_integrity(res.db_path)
    assert integrity["row_counts"]["CLUSTERS"] == 0
    assert integrity["row_counts"]["NETWORK_METRICS"] == 1
    conn = connect(res.db_path)
    try:
        cid = conn.execute("SELECT cluster_id FROM NETWORK_METRICS").fetchone()["cluster_id"]
        assert cid is None
    finally:
        conn.close()
