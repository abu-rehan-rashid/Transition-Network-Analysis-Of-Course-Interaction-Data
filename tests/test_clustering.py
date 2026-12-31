"""Phase Three tests for exact 8 features, session boundary, and K-Means clustering (T03, FR008, D5, D6)."""

from __future__ import annotations

import math

import pytest

from app.services.clustering_service import cluster_students, compute_student_features
from app.services.ingestion_service import ingest_bytes
from app.services.network_service import build_transition_network
from app.services.preprocessing_service import preprocess_and_pseudonymize
from app.services.sequence_service import generate_sequences
from app.services.validation_service import validate_dataset
from config import CLUSTERING_FEATURES


def _run_to_clusters(csv_text: str):
    raw = ingest_bytes(csv_text.encode("utf-8"), "cluster_fixture.csv")
    val = validate_dataset(raw)
    cleaned = preprocess_and_pseudonymize(val)
    seq = generate_sequences(cleaned)
    net = build_transition_network(seq)
    cl = cluster_students(seq, net)
    return seq, net, cl


class TestHandCalculatedFeatures:
    def test_exact_30_minute_boundary_and_all_8_features(self) -> None:
        # Student A:
        #   Day 1 (2024-01-01):
        #     10:00 lecture
        #     10:30 quiz      (gap = EXACTLY 30 min -> SAME session!)
        #     11:00:01 quiz   (gap = 30 min 1 sec -> NEW session!)
        #   Day 2 (2024-01-02):
        #     00:00 reading   (gap > 30 min -> NEW session!)
        #
        # Sessions:
        #   s1 = [10:00, 10:30]     -> duration = 30.0 min
        #   s2 = [11:00:01]         -> singleton duration = 0.0 min
        #   s3 = [00:00]            -> singleton duration = 0.0 min
        #
        # Sorted durations = [0.0, 0.0, 30.0]:
        #   study_session_count      = 3.0
        #   average_session_duration = 10.0
        #   median_session_length    = 0.0
        #
        # UTC dates: Day 1 has 3 events (p=3/4), Day 2 has 1 event (p=1/4)
        #   entropy = -(0.75*log2(0.75) + 0.25*log2(0.25))
        #
        # Graph: nodes = {lecture, quiz, reading} (N=3)
        #        edges = {(lecture,quiz), (quiz,quiz), (quiz,reading)} (E=3, total_transitions=3)
        #   mean_unweighted_out_degree   = 3/3 = 1.0
        #   mean_weighted_edge_frequency = 3/3 = 1.0
        csv_text = "\n".join(
            [
                "log_id,user_id,activity_name,timestamp",
                "1,A,Lecture,2024-01-01T10:00:00Z",
                "2,A,Quiz,2024-01-01T10:30:00Z",
                "3,A,Quiz,2024-01-01T11:00:01Z",
                "4,A,Reading,2024-01-02T00:00:00Z",
            ]
        )
        seq, net, _ = _run_to_clusters(csv_text)
        n_u, e_u, tot_u = net.student_graph_stats["S000001"]
        feats = compute_student_features(seq.sequences["S000001"], n_u, e_u, tot_u)

        expected_entropy = -(0.75 * math.log2(0.75) + 0.25 * math.log2(0.25))
        assert tuple(feats.keys()) == CLUSTERING_FEATURES
        assert feats["activity_count"] == pytest.approx(4.0)
        assert feats["study_session_count"] == pytest.approx(3.0)
        assert feats["average_session_duration"] == pytest.approx(10.0)
        assert feats["entropy_daily_activity"] == pytest.approx(expected_entropy, abs=1e-12)
        assert feats["median_session_length"] == pytest.approx(0.0)
        assert feats["mean_unweighted_out_degree"] == pytest.approx(1.0)
        assert feats["unique_activity_count"] == pytest.approx(3.0)
        assert feats["mean_weighted_edge_frequency"] == pytest.approx(1.0)

    def test_edgeless_student_zero_entropy_and_zero_mean_edge_freq(self) -> None:
        csv_text = "user_id,activity_name,timestamp\nA,Reading,2024-01-01T10:00:00Z\n"
        seq, net, cl = _run_to_clusters(csv_text)
        row = cl.student_features.loc["S000001"]
        assert list(cl.student_features.columns) == list(CLUSTERING_FEATURES)
        assert row["activity_count"] == 1.0
        assert row["study_session_count"] == 1.0
        assert row["average_session_duration"] == 0.0
        assert row["entropy_daily_activity"] == 0.0
        assert row["median_session_length"] == 0.0
        assert row["mean_unweighted_out_degree"] == 0.0
        assert row["unique_activity_count"] == 1.0
        assert row["mean_weighted_edge_frequency"] == 0.0


class TestClusteringAvailabilityAndReproducibility:
    def test_fewer_than_3_students_unavailable(self) -> None:
        csv_text = "\n".join(
            [
                "user_id,activity_name,timestamp",
                "A,Lecture,2024-01-01T10:00:00Z",
                "B,Quiz,2024-01-01T11:00:00Z",
            ]
        )
        _, _, cl = _run_to_clusters(csv_text)
        assert cl.available is False
        assert "3 students" in (cl.unavailable_reason or "")
        assert all(v is None for v in cl.cluster_assignments.values())
        assert cl.cluster_summaries == []

    def test_constant_features_less_than_3_distinct_vectors_unavailable(self) -> None:
        # 4 students with identical single-event histories (all constant features!)
        csv_text = "\n".join(
            [
                "user_id,activity_name,timestamp",
                "A,Lecture,2024-01-01T10:00:00Z",
                "B,Lecture,2024-01-01T11:00:00Z",
                "C,Lecture,2024-01-01T12:00:00Z",
                "D,Lecture,2024-01-01T13:00:00Z",
            ]
        )
        _, _, cl = _run_to_clusters(csv_text)
        assert cl.available is False
        assert cl.distinct_standardized_vectors == 1
        assert all(v is None for v in cl.cluster_assignments.values())

    def test_three_populated_clusters_reproducible_and_descriptive_labels_d5(self) -> None:
        rows = ["user_id,activity_name,timestamp"]
        # Group 1: low activity (1 event each)
        for u in ("S1", "S2"):
            rows.append(f"{u},Reading,2024-01-01T10:00:00Z")
        # Group 2: medium activity (3 events, 2 activities, 2 days)
        for u in ("M1", "M2"):
            rows.append(f"{u},Lecture,2024-01-01T10:00:00Z")
            rows.append(f"{u},Quiz,2024-01-01T10:20:00Z")
            rows.append(f"{u},Lecture,2024-01-02T10:00:00Z")
        # Group 3: high activity (8 events, 4 activities, 3 days, multiple sessions)
        for u in ("H1", "H2"):
            rows.append(f"{u},Lecture,2024-01-01T09:00:00Z")
            rows.append(f"{u},Video,2024-01-01T09:15:00Z")
            rows.append(f"{u},Quiz,2024-01-01T09:40:00Z")
            rows.append(f"{u},Forum,2024-01-02T10:00:00Z")
            rows.append(f"{u},Lecture,2024-01-02T10:25:00Z")
            rows.append(f"{u},Quiz,2024-01-02T10:50:00Z")
            rows.append(f"{u},Video,2024-01-03T14:00:00Z")
            rows.append(f"{u},Forum,2024-01-03T14:20:00Z")
        csv_text = "\n".join(rows)

        _, _, cl1 = _run_to_clusters(csv_text)
        _, _, cl2 = _run_to_clusters(csv_text)

        assert cl1.available is True
        assert len(cl1.cluster_summaries) == 3
        assert sum(cs.student_count for cs in cl1.cluster_summaries) == 6
        assert cl1.cluster_assignments == cl2.cluster_assignments
        assert cl1.wcss is not None and cl1.wcss >= 0.0
        assert cl1.silhouette_score is not None and -1.0 <= cl1.silhouette_score <= 1.0

        # Ensure descriptive labels are unique and avoid forbidden evaluative terms (D5)
        assert len({cs.behavior_label for cs in cl1.cluster_summaries}) == 3
        forbidden = ("high-achieving", "at-risk", "weak", "strong", "failing", "excellent", "poor")
        for cs in cl1.cluster_summaries:
            low = cs.behavior_label.lower()
            for word in forbidden:
                assert word not in low


def test_two_identical_students_have_one_distinct_vector():
    _, _, result = _run_to_clusters(
        "user_id,activity_name,timestamp\n"
        "A,Lecture,2026-01-01T09:00Z\n"
        "B,Lecture,2026-01-01T09:00Z\n"
    )
    assert not result.available
    assert result.distinct_standardized_vectors == 1
    assert set(result.cluster_assignments.values()) == {None}
