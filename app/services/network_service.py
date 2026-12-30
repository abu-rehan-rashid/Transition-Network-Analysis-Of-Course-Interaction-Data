"""Directed weighted transition network construction (FR005, UC005, SDD Section 5.1)."""

from __future__ import annotations

from collections import Counter

import networkx as nx
import numpy as np
import pandas as pd

from app.services.models import NetworkResult, SequenceResult


def build_transition_network(seq_result: SequenceResult) -> NetworkResult:
    """Build aggregate directed weighted graph, transition matrix, and per-student transitions.

    - Retains all observed standardized activities as nodes, including isolated nodes.
    - Retains self-loops (a -> a) and transitions across session boundaries.
    - Never connects events belonging to different students.
    """
    activity_set: set[str] = set()
    aggregate_weights: Counter[tuple[str, str]] = Counter()
    student_transitions: list[tuple[int, str, str, str, float]] = []
    student_graph_stats: dict[str, tuple[int, int, int]] = {}
    next_trans_id = 1

    for sid in sorted(seq_result.sequences.keys()):
        events = seq_result.sequences[sid]
        student_nodes: set[str] = set()
        pair_counts: Counter[tuple[str, str]] = Counter()

        for ev in events:
            activity_set.add(ev.activity_name)
            student_nodes.add(ev.activity_name)

        n_events = len(events)
        for idx in range(n_events - 1):
            src = events[idx].activity_name
            dst = events[idx + 1].activity_name
            pair_counts[(src, dst)] += 1
            aggregate_weights[(src, dst)] += 1

        # Deterministic ordering of student transitions
        for (src, dst) in sorted(pair_counts.keys()):
            w = pair_counts[(src, dst)]
            student_transitions.append((next_trans_id, sid, src, dst, float(w)))
            next_trans_id += 1

        n_u = len(student_nodes)
        e_u = len(pair_counts)  # distinct directed edges incl. self-loops
        total_t_u = sum(pair_counts.values())
        student_graph_stats[sid] = (n_u, e_u, total_t_u)

    activities = sorted(activity_set)
    act_index = {act: i for i, act in enumerate(activities)}

    graph = nx.DiGraph()
    graph.add_nodes_from(activities)

    n_acts = len(activities)
    mat = np.zeros((n_acts, n_acts), dtype=np.int64)
    for (src, dst) in sorted(aggregate_weights.keys()):
        w = int(aggregate_weights[(src, dst)])
        graph.add_edge(src, dst, weight=w)
        mat[act_index[src], act_index[dst]] = w

    transition_matrix = pd.DataFrame(mat, index=activities, columns=activities)
    transition_matrix.index.name = "from_activity"

    return NetworkResult(
        graph=graph,
        activities=activities,
        transition_matrix=transition_matrix,
        student_transitions=student_transitions,
        student_graph_stats=student_graph_stats,
    )
