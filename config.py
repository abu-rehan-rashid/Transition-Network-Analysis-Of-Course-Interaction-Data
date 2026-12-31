"""Externalized configuration for Transition Network Analysis of Course Interaction Data.

Values correspond strictly to SDD Appendix B and approved Phase One/Two decisions.
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# SDD Appendix B — Analytical & Clustering Configuration (fixed per specification)
K_MEANS_N_CLUSTERS: int = 3
RANDOM_SEED: int = 42
K_MEANS_N_INIT: int = 10
SESSION_GAP_MINUTES: int = 30
TIMESTAMP_TIMEZONE: str = "UTC"
FIGURE_EXPORT_FORMAT: str = "html"

# Canonical input schema (SDD Section 5.1)
REQUIRED_COLUMNS: tuple[str, ...] = ("user_id", "activity_name", "timestamp")
OPTIONAL_COLUMNS: tuple[str, ...] = ("log_id", "course_id")

# Fixed 8 student-level clustering features in exact documented order (SDD Section 5.1 & Appendix A)
CLUSTERING_FEATURES: tuple[str, ...] = (
    "activity_count",
    "study_session_count",
    "average_session_duration",
    "entropy_daily_activity",
    "median_session_length",
    "mean_unweighted_out_degree",
    "unique_activity_count",
    "mean_weighted_edge_frequency",
)

# Pseudonymization format (SDD Section 5.1)
PSEUDONYM_PREFIX: str = "S"
PSEUDONYM_MIN_DIGITS: int = 6

# Operational upload & presentation settings (D7, D8)
ALLOWED_EXTENSIONS: tuple[str, ...] = (".csv", ".xlsx")
MAX_UPLOAD_BYTES: int = int(os.environ.get("TNA_MAX_UPLOAD_BYTES", 50 * 1024 * 1024))
PREVIEW_ROW_LIMIT: int = 20
VISUAL_SIMPLIFICATION_EDGE_LIMIT: int = int(os.environ.get("TNA_VISUAL_EDGE_LIMIT", 40))

# Temporary isolated per-run storage root (excluded from Git)
TEMP_RUNS_ROOT: Path = Path(os.environ.get("TNA_TEMP_RUNS_ROOT", BASE_DIR / "temp_runs"))

# SQLite signed 64-bit integer bounds for log_id validation (D3)
SQLITE_INT64_MIN: int = -(2**63)
SQLITE_INT64_MAX: int = 2**63 - 1
# Largest exact integer representable without precision loss in IEEE-754 float64
FLOAT64_EXACT_INT_MAX: int = 2**53
