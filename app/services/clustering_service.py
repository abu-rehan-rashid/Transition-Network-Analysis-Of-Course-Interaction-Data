"""Student feature engineering and K-Means clustering (FR008, SDD Section 5.1 & Appendix A, D5, D6)."""

from __future__ import annotations

import math
from collections import Counter
from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from app.services.models import (
    CleanedEvent,
    ClusteringResult,
    ClusterSummary,
    NetworkResult,
    SequenceResult,
)
from config import (
    CLUSTERING_FEATURES,
    K_MEANS_N_CLUSTERS,
    K_MEANS_N_INIT,
    RANDOM_SEED,
    SESSION_GAP_MINUTES,
)


def compute_student_features(
    events: list[CleanedEvent],
    n_u: int,
    e_u: int,
    total_transitions_u: int,
    session_gap_minutes: int = SESSION_GAP_MINUTES,
) -> dict[str, float]:
    """Compute the exact 8 student-level clustering features (SDD Section 5.1 & Appendix A)."""
    if not events:
        raise ValueError("Empty student history is not eligible for clustering.")

    activity_count = float(len(events))
    unique_activity_count = float(len({ev.activity_name for ev in events}))

    # Sessionization: new session ONLY when gap strictly exceeds threshold (> 30 min)
    threshold = timedelta(minutes=session_gap_minutes)
    session_durations: list[float] = []
    sess_start = events[0].timestamp_utc
    sess_prev = events[0].timestamp_utc
    for ev in events[1:]:
        ts = ev.timestamp_utc
        if (ts - sess_prev) > threshold:
            session_durations.append((sess_prev - sess_start).total_seconds() / 60.0)
            sess_start = ts
        sess_prev = ts
    session_durations.append((sess_prev - sess_start).total_seconds() / 60.0)

    study_session_count = float(len(session_durations))
    average_session_duration = float(sum(session_durations) / study_session_count)
    median_session_length = float(np.median(np.array(session_durations, dtype=np.float64)))

    # Shannon entropy (bits) of interaction counts grouped by UTC date
    day_counts = Counter(ev.timestamp_utc.date() for ev in events)
    total = float(len(events))
    entropy = 0.0
    for cnt in day_counts.values():
        p = cnt / total
        if p > 0.0:
            entropy -= p * math.log2(p)
    if entropy == 0.0:
        entropy = 0.0  # avoid -0.0

    # Student graph degree features (mean_unweighted_out_degree = E_u / N_u)
    mean_unweighted_out_degree = float(e_u / n_u) if n_u > 0 else 0.0
    mean_weighted_edge_frequency = float(total_transitions_u / e_u) if e_u > 0 else 0.0

    return {
        "activity_count": activity_count,
        "study_session_count": study_session_count,
        "average_session_duration": average_session_duration,
        "entropy_daily_activity": entropy,
        "median_session_length": median_session_length,
        "mean_unweighted_out_degree": mean_unweighted_out_degree,
        "unique_activity_count": unique_activity_count,
        "mean_weighted_edge_frequency": mean_weighted_edge_frequency,
    }


def _describe_cluster(
    cluster_id: int,
    subset: pd.DataFrame,
    cohort_means: dict[str, float],
) -> tuple[str, str]:
    """Build deterministic, strictly descriptive, non-evaluative label & summary (D5)."""
    key_descriptors = [
        ("activity_count", "Activity Count"),
        ("study_session_count", "Session Count"),
        ("average_session_duration", "Session Duration"),
        ("unique_activity_count", "Activity Variety"),
    ]
    detail_parts = [
        f"{short_name}: mean {float(subset[col].mean()):.2f} (cohort mean {cohort_means[col]:.2f})"
        for col, short_name in key_descriptors
    ]

    # Equal activity means can still describe distinct patterns of study.
    c_act = float(subset["activity_count"].mean())
    label = f"Cluster {cluster_id} (mean {c_act:.1f} events)"

    description = (
        f"Descriptive group of {len(subset)} student(s) (raw K-Means ID {cluster_id}) "
        f"characterized by observed interaction features: " + "; ".join(detail_parts) + ". "
        "Descriptive grouping only; does not indicate academic ability, grades, or risk."
    )
    return label, description


def cluster_students(
    seq_result: SequenceResult,
    net_result: NetworkResult,
    *,
    n_clusters: int = K_MEANS_N_CLUSTERS,
    random_seed: int = RANDOM_SEED,
    n_init: int = K_MEANS_N_INIT,
    session_gap_minutes: int = SESSION_GAP_MINUTES,
) -> ClusteringResult:
    """Standardize the exact 8 student features and fit K-Means (K=3, seed=42, n_init=10)."""
    student_ids = sorted(seq_result.sequences.keys())
    rows: list[dict[str, float]] = []
    for sid in student_ids:
        n_u, e_u, total_t_u = net_result.student_graph_stats[sid]
        rows.append(
            compute_student_features(
                seq_result.sequences[sid],
                n_u=n_u,
                e_u=e_u,
                total_transitions_u=total_t_u,
                session_gap_minutes=session_gap_minutes,
            )
        )

    features_df = pd.DataFrame(rows, index=student_ids, columns=list(CLUSTERING_FEATURES))
    features_df.index.name = "user_id"
    unassigned = {sid: None for sid in student_ids}

    scaler = StandardScaler()
    values = features_df.to_numpy(dtype=np.float64)
    z_matrix = scaler.fit_transform(values) if student_ids else values
    distinct_count = int(len(np.unique(z_matrix, axis=0)))

    if len(student_ids) < n_clusters:
        return ClusteringResult(
            available=False,
            unavailable_reason=(
                f"Clustering unavailable: at least {n_clusters} students are required, "
                f"found {len(student_ids)}."
            ),
            student_features=features_df,
            cluster_assignments=unassigned,
            cluster_summaries=[],
            feature_names=CLUSTERING_FEATURES,
            k_configured=n_clusters,
            random_seed=random_seed,
            n_init=n_init,
            distinct_standardized_vectors=distinct_count,
        )

    if distinct_count < n_clusters:
        return ClusteringResult(
            available=False,
            unavailable_reason=(
                f"Clustering unavailable: at least {n_clusters} distinct standardized student "
                f"feature vectors are required, found {distinct_count}."
            ),
            student_features=features_df,
            cluster_assignments=unassigned,
            cluster_summaries=[],
            feature_names=CLUSTERING_FEATURES,
            k_configured=n_clusters,
            random_seed=random_seed,
            n_init=n_init,
            distinct_standardized_vectors=distinct_count,
        )

    km = KMeans(n_clusters=n_clusters, random_state=random_seed, n_init=n_init)
    labels = km.fit_predict(z_matrix)
    unique_labels = sorted({int(lbl) for lbl in labels})

    if len(unique_labels) < n_clusters:
        return ClusteringResult(
            available=False,
            unavailable_reason=(
                f"Clustering unavailable: K-Means produced {len(unique_labels)} populated "
                f"cluster(s) instead of {n_clusters}."
            ),
            student_features=features_df,
            cluster_assignments=unassigned,
            cluster_summaries=[],
            feature_names=CLUSTERING_FEATURES,
            k_configured=n_clusters,
            random_seed=random_seed,
            n_init=n_init,
            distinct_standardized_vectors=distinct_count,
            wcss=float(km.inertia_),
        )

    wcss = float(km.inertia_)
    sil: float | None = None
    if 1 < len(unique_labels) < len(z_matrix):
        sil = float(silhouette_score(z_matrix, labels))

    assignments: dict[str, int | None] = {
        sid: int(lbl) for sid, lbl in zip(student_ids, labels)
    }

    # Build deterministic descriptive summaries ordered by observed activity volume
    cohort_means = {col: float(features_df[col].mean()) for col in CLUSTERING_FEATURES}

    total_students = len(student_ids)
    cluster_rows: list[tuple[tuple[float, float, float, float, int], int, pd.DataFrame]] = []
    for cid in unique_labels:
        mask = labels == cid
        subset = features_df.iloc[mask]
        sort_key = (
            -float(subset["activity_count"].mean()),
            -float(subset["study_session_count"].mean()),
            -float(subset["unique_activity_count"].mean()),
            -float(subset["average_session_duration"].mean()),
            cid,
        )
        cluster_rows.append((sort_key, cid, subset))
    cluster_rows.sort(key=lambda item: item[0])

    summaries: list[ClusterSummary] = []
    for _, cid, subset in cluster_rows:
        label, desc = _describe_cluster(cid, subset, cohort_means)
        summaries.append(
            ClusterSummary(
                cluster_id=cid,
                behavior_label=label,
                description=desc,
                student_count=len(subset),
                proportion=float(len(subset) / total_students),
                feature_means={col: float(subset[col].mean()) for col in CLUSTERING_FEATURES},
                feature_medians={col: float(subset[col].median()) for col in CLUSTERING_FEATURES},
            )
        )

    return ClusteringResult(
        available=True,
        unavailable_reason=None,
        student_features=features_df,
        cluster_assignments=assignments,
        cluster_summaries=summaries,
        feature_names=CLUSTERING_FEATURES,
        k_configured=n_clusters,
        random_seed=random_seed,
        n_init=n_init,
        distinct_standardized_vectors=distinct_count,
        wcss=wcss,
        silhouette_score=sil,
    )
