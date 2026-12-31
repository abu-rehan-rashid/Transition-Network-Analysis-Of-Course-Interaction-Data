"""Phase Three math & algorithm tests for sequences, network, metrics & pathways (T02, FR004-FR006)."""

from __future__ import annotations

import pytest

from app.services.ingestion_service import ingest_bytes
from app.services.metrics_service import compute_metrics
from app.services.network_service import build_transition_network
from app.services.preprocessing_service import preprocess_and_pseudonymize
from app.services.sequence_service import generate_sequences
from app.services.validation_service import validate_dataset


def _run_from_csv(csv_text: str):
    raw = ingest_bytes(csv_text.encode("utf-8"), "fixture.csv")
    val = validate_dataset(raw)
    cleaned = preprocess_and_pseudonymize(val)
    seq = generate_sequences(cleaned)
    net = build_transition_network(seq)
    met = compute_metrics(seq, net)
    return val, cleaned, seq, net, met


class TestWorkedReferenceFixture:
    """Exact verification of SDD Section 5.1 worked reference example."""

    def test_sdd_worked_example_exact_values(self) -> None:
        # Deliberately unsorted input rows to verify chronological sorting
        csv_text = "\n".join(
            [
                "user_id,activity_name,timestamp",
                "A,Lecture,2024-01-01T10:10:00Z",  # 3rd event for A
                "B,Quiz,2024-01-01T11:05:00Z",     # 2nd event for B
                "A,Lecture,2024-01-01T10:00:00Z",  # 1st event for A
                "C,Reading,2024-01-01T12:00:00Z",  # single event for C
                "B,Lecture,2024-01-01T11:00:00Z",  # 1st event for B
                "A,Quiz,2024-01-01T10:05:00Z",     # 2nd event for A
            ]
        )
        _, _, seq, net, met = _run_from_csv(csv_text)

        assert seq.single_interaction_students == ["S000003"]  # C
        assert seq.tie_summary.tied_group_count == 0

        # Matrix rows = source, cols = target (canonical lowercase per D2)
        mat = net.transition_matrix
        assert list(mat.index) == ["lecture", "quiz", "reading"]
        assert list(mat.columns) == ["lecture", "quiz", "reading"]
        assert int(mat.loc["lecture", "quiz"]) == 2
        assert int(mat.loc["quiz", "lecture"]) == 1
        assert int(mat.loc["lecture", "lecture"]) == 0
        assert int(mat.loc["reading", :].sum()) == 0
        assert int(mat.loc[:, "reading"].sum()) == 0

        # Graph aggregates
        assert met.node_count == 3
        assert met.edge_count == 2
        assert met.non_loop_edge_count == 2
        assert met.self_loop_edge_count == 0
        assert met.total_transition_weight == 3
        assert met.directed_density == pytest.approx(2 / (3 * 2))
        assert met.transition_prob_max_row_error == pytest.approx(0.0)
        assert met.has_transitions is True

        by_act = {row.activity_name: row for row in met.activity_metrics}
        assert by_act["lecture"].weighted_out_degree == 2
        assert by_act["lecture"].weighted_in_degree == 1
        assert by_act["lecture"].unweighted_out_degree == 1
        assert by_act["lecture"].unweighted_in_degree == 1
        assert by_act["quiz"].weighted_out_degree == 1
        assert by_act["quiz"].weighted_in_degree == 2
        assert by_act["reading"].weighted_in_degree == 0
        assert by_act["reading"].weighted_out_degree == 0
        assert by_act["lecture"].in_degree_centrality == pytest.approx(0.5)
        assert by_act["lecture"].out_degree_centrality == pytest.approx(0.5)

        # Observed contiguous pathways (never graph walks)
        assert met.common_2_paths == [
            (("lecture", "quiz"), 2),
            (("quiz", "lecture"), 1),
        ]
        assert met.common_3_paths == [
            (("lecture", "quiz", "lecture"), 1),
        ]

        # Student-level mean unweighted degrees (E_u / N_u)
        assert met.student_mean_degrees["S000001"] == (1.0, 1.0)  # A: E=2, N=2
        assert met.student_mean_degrees["S000002"] == (0.5, 0.5)  # B: E=1, N=2
        assert met.student_mean_degrees["S000003"] == (0.0, 0.0)  # C: E=0, N=1


class TestEdgeCasesAndSelfLoops:
    def test_self_loops_cross_session_and_overlapping_paths(self) -> None:
        csv_text = "\n".join(
            [
                "log_id,user_id,activity_name,timestamp",
                "1,A,Quiz,2024-01-01T10:00:00Z",
                "2,A,Quiz,2024-01-01T10:00:00Z",  # distinct ID -> kept, tied timestamp
                "3,A,Quiz,2024-01-01T15:00:00Z",  # 5h gap -> cross-session self-loop kept
                "4,A,Video,2024-01-01T15:01:00Z",
            ]
        )
        _, _, seq, net, met = _run_from_csv(csv_text)

        assert seq.tie_summary.tied_group_count == 1
        assert seq.tie_summary.excess_tied_row_count == 1
        assert seq.tie_summary.affected_student_count == 1

        assert met.node_count == 2
        assert met.edge_count == 2  # (quiz, quiz) and (quiz, video)
        assert met.non_loop_edge_count == 1
        assert met.self_loop_edge_count == 1
        assert met.self_loop_total_weight == 2
        assert met.total_transition_weight == 3
        # Density EXCLUDES self-loops: 1 / (2 * 1) = 0.5
        assert met.directed_density == pytest.approx(0.5)

        by_act = {row.activity_name: row for row in met.activity_metrics}
        # Self-loop counts once to unweighted in/out and its weight once to weighted in/out
        assert by_act["quiz"].unweighted_in_degree == 1
        assert by_act["quiz"].unweighted_out_degree == 2
        assert by_act["quiz"].weighted_in_degree == 2
        assert by_act["quiz"].weighted_out_degree == 3
        # Centrality uses NON-loop unweighted degree / (N - 1)
        assert by_act["quiz"].in_degree_centrality == pytest.approx(0.0)
        assert by_act["quiz"].out_degree_centrality == pytest.approx(1.0)

        # Overlapping 2- and 3-paths preserved
        assert dict(met.common_2_paths) == {("quiz", "quiz"): 2, ("quiz", "video"): 1}
        assert dict(met.common_3_paths) == {("quiz", "quiz", "quiz"): 1, ("quiz", "quiz", "video"): 1}

    def test_no_transition_single_node_undefined_density_and_centrality(self) -> None:
        csv_text = "\n".join(
            [
                "user_id,activity_name,timestamp",
                "A,Reading,2024-01-01T10:00:00Z",
                "B,Reading,2024-01-01T11:00:00Z",
            ]
        )
        _, _, seq, _, met = _run_from_csv(csv_text)
        assert len(seq.single_interaction_students) == 2
        assert met.has_transitions is False
        assert met.node_count == 1
        assert met.edge_count == 0
        assert met.directed_density is None  # undefined for N <= 1
        assert met.activity_metrics[0].in_degree_centrality is None
        assert met.activity_metrics[0].out_degree_centrality is None
        assert met.common_2_paths == []
        assert met.common_3_paths == []

    def test_tied_timestamps_resolved_by_stable_input_order(self) -> None:
        csv_text = "\n".join(
            [
                "log_id,user_id,activity_name,timestamp",
                "10,A,Alpha,2024-01-01T10:00:00Z",
                "11,A,Beta,2024-01-01T10:00:00Z",
                "12,A,Gamma,2024-01-01T10:00:00Z",
            ]
        )
        _, _, seq, _, met = _run_from_csv(csv_text)
        assert [e.activity_name for e in seq.sequences["S000001"]] == ["alpha", "beta", "gamma"]
        assert seq.tie_summary.tied_group_count == 1
        assert seq.tie_summary.excess_tied_row_count == 2
        assert met.common_3_paths == [(("alpha", "beta", "gamma"), 1)]
        # Verify NO arbitrary walk (alpha, gamma) exists
        assert ("alpha", "gamma") not in dict(met.common_2_paths)
