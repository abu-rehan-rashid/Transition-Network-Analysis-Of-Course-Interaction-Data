"""Structured dataclasses passed cleanly between pipeline services."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import networkx as nx
import pandas as pd


@dataclass(frozen=True)
class RawDataset:
    """Result of reading an uploaded CSV or XLSX file before validation."""

    filename: str
    file_format: str  # "csv" | "xlsx"
    headers: tuple[str, ...]
    rows: list[tuple[int, list[Any]]]  # (1-based file row number, raw cell values)
    raw_byte_count: int


@dataclass(frozen=True)
class RowExclusion:
    """Safe, privacy-preserving description of a single excluded row (no raw user_id)."""

    row_number: int  # 1-based source file row number (header = row 1)
    reason: str
    detail: str


@dataclass(frozen=True)
class ValidatedRow:
    """Row that passed structural and field validation (still holds original user_id only transiently)."""

    row_number: int
    input_index: int
    log_id: int | None
    user_id: str
    activity_name: str
    timestamp_utc: datetime


@dataclass
class ValidationResult:
    """Validation outcome per FR002 and SDD Section 5.1."""

    status: str  # "accepted" | "accepted_with_exclusions" | "rejected"
    filename: str
    file_format: str
    input_row_count: int
    retained_row_count: int
    excluded_row_count: int
    has_log_id_column: bool
    course_id_status: str  # "absent" | "all_blank_treated_as_absent" | "single_course_verified_by_column"
    exclusion_counts: dict[str, int] = field(default_factory=dict)
    exclusions: list[RowExclusion] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    validated_rows: list[ValidatedRow] = field(default_factory=list)
    raw_headers: tuple[str, ...] = ()
    ignored_columns: tuple[str, ...] = ()


@dataclass(frozen=True)
class CleanedEvent:
    """Cleaned, normalized, and pseudonymized event (no original user_id retained)."""

    log_id: int
    user_id: str  # deterministic pseudonym e.g. S000001
    timestamp_utc: datetime
    timestamp_iso: str
    activity_name: str
    input_index: int


@dataclass
class CleanedDataset:
    """Preprocessed dataset ready for storage, preview, and sequence generation."""

    events: list[CleanedEvent]
    student_ids: list[str]  # sorted pseudonyms
    preview_rows: list[dict[str, Any]]
    log_id_generated: bool
    duplicate_assumption_applies: bool
    uploader_single_course_notice: bool
    course_id_status: str


@dataclass(frozen=True)
class TimestampTieSummary:
    """Disclosure of within-student equal-timestamp events resolved by input row order."""

    tied_group_count: int
    excess_tied_row_count: int
    affected_student_count: int
    affected_students_sample: list[str]


@dataclass
class SequenceResult:
    """Chronologically ordered activity sequences per pseudonymized student."""

    sequences: dict[str, list[CleanedEvent]]  # student_id -> sorted events
    single_interaction_students: list[str]
    tie_summary: TimestampTieSummary


@dataclass
class NetworkResult:
    """Directed weighted transition network and matrix built from student sequences."""

    graph: nx.DiGraph
    activities: list[str]  # sorted canonical standardized activity labels
    transition_matrix: pd.DataFrame  # rows = source, cols = target, integer counts
    student_transitions: list[tuple[int, str, str, str, float]]  # (trans_id, user_id, from, to, weight)
    student_graph_stats: dict[str, tuple[int, int, int]]  # user_id -> (N_u, E_u, total_transitions_u)


@dataclass(frozen=True)
class ActivityMetricRow:
    """Activity-level graph metrics per FR006 and SDD Section 5.1."""

    activity_name: str
    unweighted_in_degree: int
    unweighted_out_degree: int
    weighted_in_degree: int
    weighted_out_degree: int
    non_loop_unweighted_in_degree: int
    non_loop_unweighted_out_degree: int
    self_loop_count: int
    self_loop_weight: int
    in_degree_centrality: float | None
    out_degree_centrality: float | None


@dataclass
class MetricsResult:
    """Aggregate, activity-level, pathway, and student-level graph metrics."""

    node_count: int
    edge_count: int
    non_loop_edge_count: int
    self_loop_edge_count: int
    self_loop_total_weight: int
    total_transition_weight: int
    directed_density: float | None  # undefined (None) when N <= 1
    has_transitions: bool
    activity_metrics: list[ActivityMetricRow]
    common_2_paths: list[tuple[tuple[str, str], int]]
    common_3_paths: list[tuple[tuple[str, str, str], int]]
    student_mean_degrees: dict[str, tuple[float, float]]  # user_id -> (in_degree, out_degree)
    transition_prob_max_row_error: float  # 0.0 when all out>0 rows sum to 1.0


@dataclass(frozen=True)
class ClusterSummary:
    """Descriptive summary for one populated behavior cluster."""

    cluster_id: int
    behavior_label: str
    description: str
    student_count: int
    proportion: float
    feature_means: dict[str, float]
    feature_medians: dict[str, float]


@dataclass
class ClusteringResult:
    """K-Means clustering outcome (WCSS & silhouette are evaluation-only per D6)."""

    available: bool
    unavailable_reason: str | None
    student_features: pd.DataFrame  # indexed/sorted by pseudonym, exact 8 features
    cluster_assignments: dict[str, int | None]  # user_id -> cluster_id or None
    cluster_summaries: list[ClusterSummary]
    feature_names: tuple[str, ...]
    k_configured: int
    random_seed: int
    n_init: int
    distinct_standardized_vectors: int
    # Technical evaluation only — NOT user-facing dashboard features (D6)
    wcss: float | None = None
    silhouette_score: float | None = None


@dataclass
class PipelineResult:
    """Complete output of an isolated Phase Three analytical run."""

    run_id: str | None
    db_path: str | None
    validation: ValidationResult
    cleaned: CleanedDataset | None
    sequences: SequenceResult | None
    network: NetworkResult | None
    metrics: MetricsResult | None
    clustering: ClusteringResult | None
    timings_seconds: dict[str, float] = field(default_factory=dict)
