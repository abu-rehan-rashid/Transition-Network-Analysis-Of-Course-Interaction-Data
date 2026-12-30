"""SQLite data layer implementing the exact 5-entity SDD Section 2.1 schema.

Entities: STUDENT, LMS_LOGS, TRANSITIONS, NETWORK_METRICS, CLUSTERS.
One isolated temporary SQLite database is created per analysis run.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.services.models import CleanedDataset, ClusteringResult, MetricsResult, NetworkResult

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE STUDENT (
    user_id TEXT PRIMARY KEY,
    student_name TEXT NULL
);

CREATE TABLE LMS_LOGS (
    log_id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    activity_name TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES STUDENT(user_id) ON DELETE CASCADE
);

CREATE TABLE TRANSITIONS (
    trans_id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    from_activity TEXT NOT NULL,
    to_activity TEXT NOT NULL,
    weight REAL NOT NULL CHECK (weight > 0),
    UNIQUE (user_id, from_activity, to_activity),
    FOREIGN KEY (user_id) REFERENCES STUDENT(user_id) ON DELETE CASCADE
);

CREATE TABLE CLUSTERS (
    cluster_id INTEGER PRIMARY KEY,
    behavior_label TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE NETWORK_METRICS (
    user_id TEXT PRIMARY KEY,
    in_degree REAL NOT NULL,
    out_degree REAL NOT NULL,
    cluster_id INTEGER NULL,
    FOREIGN KEY (user_id) REFERENCES STUDENT(user_id) ON DELETE CASCADE,
    FOREIGN KEY (cluster_id) REFERENCES CLUSTERS(cluster_id) ON DELETE SET NULL
);

CREATE INDEX idx_lms_logs_user ON LMS_LOGS(user_id);
CREATE INDEX idx_transitions_user ON TRANSITIONS(user_id);
"""


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open a SQLite connection with foreign-key enforcement enabled."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_database(db_path: Path | str) -> None:
    """Initialize a fresh SQLite database with the 5 documented entities."""
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def persist_analysis_run(
    db_path: Path | str,
    cleaned: CleanedDataset,
    network: NetworkResult,
    metrics: MetricsResult,
    clustering: ClusteringResult,
) -> None:
    """Write all analytical entities for a single run inside one atomic transaction."""
    init_database(db_path)
    conn = connect(db_path)
    try:
        with conn:
            # 1. STUDENT (student_name always NULL per SDD Section 2.1.1 & privacy rules)
            conn.executemany(
                "INSERT INTO STUDENT (user_id, student_name) VALUES (?, NULL)",
                [(sid,) for sid in cleaned.student_ids],
            )

            # 2. LMS_LOGS (pseudonymized user_id, normalized UTC ISO 8601 timestamp)
            conn.executemany(
                "INSERT INTO LMS_LOGS (log_id, user_id, timestamp, activity_name) VALUES (?, ?, ?, ?)",
                [
                    (ev.log_id, ev.user_id, ev.timestamp_iso, ev.activity_name)
                    for ev in cleaned.events
                ],
            )

            # 3. TRANSITIONS (one row per student & distinct ordered activity pair)
            if network.student_transitions:
                conn.executemany(
                    "INSERT INTO TRANSITIONS (trans_id, user_id, from_activity, to_activity, weight) "
                    "VALUES (?, ?, ?, ?, ?)",
                    network.student_transitions,
                )

            # 4. CLUSTERS (populated only when valid 3-cluster solution exists)
            if clustering.available and clustering.cluster_summaries:
                conn.executemany(
                    "INSERT INTO CLUSTERS (cluster_id, behavior_label, description) VALUES (?, ?, ?)",
                    [
                        (cs.cluster_id, cs.behavior_label, cs.description)
                        for cs in clustering.cluster_summaries
                    ],
                )

            # 5. NETWORK_METRICS (one row per student; cluster_id NULL if clustering unavailable)
            metric_rows = []
            for sid in cleaned.student_ids:
                in_deg, out_deg = metrics.student_mean_degrees[sid]
                cid = clustering.cluster_assignments.get(sid) if clustering.available else None
                metric_rows.append((sid, float(in_deg), float(out_deg), cid))
            conn.executemany(
                "INSERT INTO NETWORK_METRICS (user_id, in_degree, out_degree, cluster_id) VALUES (?, ?, ?, ?)",
                metric_rows,
            )
    finally:
        conn.close()


def verify_database_integrity(db_path: Path | str) -> dict[str, object]:
    """Run SQLite foreign-key check and return row counts for all 5 entities."""
    conn = connect(db_path)
    try:
        fk_violations = [dict(r) for r in conn.execute("PRAGMA foreign_key_check;").fetchall()]
        tables = ("STUDENT", "LMS_LOGS", "TRANSITIONS", "NETWORK_METRICS", "CLUSTERS")
        counts = {
            tbl: int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]) for tbl in tables
        }
        non_null_names = int(
            conn.execute("SELECT COUNT(*) FROM STUDENT WHERE student_name IS NOT NULL").fetchone()[0]
        )
        return {
            "foreign_key_violations": fk_violations,
            "row_counts": counts,
            "non_null_student_names": non_null_names,
        }
    finally:
        conn.close()
