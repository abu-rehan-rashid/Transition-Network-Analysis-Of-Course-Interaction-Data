"""Transition network metrics and observed contiguous pathways (FR006, UC006, SDD Section 5.1)."""

from __future__ import annotations

from collections import Counter

from app.services.models import ActivityMetricRow, MetricsResult, NetworkResult, SequenceResult


def compute_metrics(seq_result: SequenceResult, net_result: NetworkResult) -> MetricsResult:
    """Compute exact activity-level, graph-level, pathway, and student-level metrics.

    Definitions strictly follow SDD Section 5.1:
      - Unweighted/weighted in- and out-degrees include self-loops (each loop counts once in each).
      - Directed density excludes self-loops: E_nonloop / [N * (N - 1)] for N > 1, else undefined (None).
      - Directed in/out-degree centrality uses unweighted non-loop degree / (N - 1) for N > 1, else None.
      - Common 2- and 3-activity paths count observed contiguous subsequences per student sequence
        (including overlapping occurrences and self-loops), never arbitrary graph walks.
    """
    graph = net_result.graph
    activities = net_result.activities
    n_nodes = len(activities)
    n_edges = graph.number_of_edges()

    self_loop_edge_count = 0
    self_loop_total_weight = 0
    total_transition_weight = 0
    for u, v, data in graph.edges(data=True):
        w = int(data["weight"])
        total_transition_weight += w
        if u == v:
            self_loop_edge_count += 1
            self_loop_total_weight += w

    non_loop_edge_count = n_edges - self_loop_edge_count
    directed_density = (
        non_loop_edge_count / (n_nodes * (n_nodes - 1)) if n_nodes > 1 else None
    )

    activity_metrics: list[ActivityMetricRow] = []
    max_row_prob_error = 0.0

    for act in activities:
        u_in = int(graph.in_degree(act))
        u_out = int(graph.out_degree(act))
        w_in = int(graph.in_degree(act, weight="weight"))
        w_out = int(graph.out_degree(act, weight="weight"))
        has_loop = graph.has_edge(act, act)
        loop_count = 1 if has_loop else 0
        loop_weight = int(graph[act][act]["weight"]) if has_loop else 0
        non_loop_in = u_in - loop_count
        non_loop_out = u_out - loop_count

        in_cent = non_loop_in / (n_nodes - 1) if n_nodes > 1 else None
        out_cent = non_loop_out / (n_nodes - 1) if n_nodes > 1 else None

        if w_out > 0:
            prob_sum = sum(int(d["weight"]) / w_out for _, _, d in graph.out_edges(act, data=True))
            max_row_prob_error = max(max_row_prob_error, abs(prob_sum - 1.0))

        activity_metrics.append(
            ActivityMetricRow(
                activity_name=act,
                unweighted_in_degree=u_in,
                unweighted_out_degree=u_out,
                weighted_in_degree=w_in,
                weighted_out_degree=w_out,
                non_loop_unweighted_in_degree=non_loop_in,
                non_loop_unweighted_out_degree=non_loop_out,
                self_loop_count=loop_count,
                self_loop_weight=loop_weight,
                in_degree_centrality=in_cent,
                out_degree_centrality=out_cent,
            )
        )

    # Observed contiguous 2-activity and 3-activity pathways across complete student sequences
    paths_2: Counter[tuple[str, str]] = Counter()
    paths_3: Counter[tuple[str, str, str]] = Counter()
    for sid in sorted(seq_result.sequences.keys()):
        labels = [ev.activity_name for ev in seq_result.sequences[sid]]
        m = len(labels)
        for i in range(m - 1):
            paths_2[(labels[i], labels[i + 1])] += 1
        for i in range(m - 2):
            paths_3[(labels[i], labels[i + 1], labels[i + 2])] += 1

    common_2 = sorted(paths_2.items(), key=lambda item: (-item[1], item[0]))
    common_3 = sorted(paths_3.items(), key=lambda item: (-item[1], item[0]))

    # Student-level mean unweighted in-degree and out-degree (both equal E_u / N_u)
    student_mean_degrees: dict[str, tuple[float, float]] = {}
    for sid, (n_u, e_u, _) in net_result.student_graph_stats.items():
        mean_deg = float(e_u / n_u) if n_u > 0 else 0.0
        student_mean_degrees[sid] = (mean_deg, mean_deg)

    return MetricsResult(
        node_count=n_nodes,
        edge_count=n_edges,
        non_loop_edge_count=non_loop_edge_count,
        self_loop_edge_count=self_loop_edge_count,
        self_loop_total_weight=self_loop_total_weight,
        total_transition_weight=total_transition_weight,
        directed_density=directed_density,
        has_transitions=total_transition_weight > 0,
        activity_metrics=activity_metrics,
        common_2_paths=common_2,
        common_3_paths=common_3,
        student_mean_degrees=student_mean_degrees,
        transition_prob_max_row_error=max_row_prob_error,
    )
