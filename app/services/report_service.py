"""Structured academic analytical report compiler (FR009, UC008, D6)."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Any

from app.services.models import PipelineResult
from app.services.visualization_service import build_static_network_png
from config import CLUSTERING_FEATURES, SESSION_GAP_MINUTES, VISUAL_SIMPLIFICATION_EDGE_LIMIT


def build_analytical_report(result: PipelineResult) -> dict[str, Any]:
    """Compile structured, descriptive report content from completed analysis (no WCSS/silhouette per D6)."""
    if not (result.cleaned and result.sequences and result.network and result.metrics and result.clustering):
        raise ValueError("Cannot generate a report without completed analysis results.")

    val = result.validation
    cln = result.cleaned
    seq = result.sequences
    net = result.network
    met = result.metrics
    clu = result.clustering

    disclosures: list[str] = list(val.warnings)
    if seq.tie_summary.tied_group_count > 0:
        disclosures.append(
            f"Uncertain timestamp ordering: {seq.tie_summary.tied_group_count:,} within-student "
            f"equal-timestamp group(s) ({seq.tie_summary.excess_tied_row_count:,} excess tied row(s)) "
            f"affecting {seq.tie_summary.affected_student_count} student(s) were resolved by stable input row order."
        )
    if not met.has_transitions:
        disclosures.append(
            "No valid transitions were observed in the retained sequences; descriptive activity counts "
            "and isolated nodes are preserved."
        )
    if met.edge_count > VISUAL_SIMPLIFICATION_EDGE_LIMIT:
        disclosures.append(
            f"Network overview diagram displays the top {VISUAL_SIMPLIFICATION_EDGE_LIMIT} of "
            f"{met.edge_count} directed edges by weight for readability. All metrics, matrices, "
            "and tabular exports reflect the complete graph."
        )

    static_png = build_static_network_png(net, met)
    static_png_b64 = base64.b64encode(static_png).decode("ascii")

    top_activities = sorted(
        met.activity_metrics,
        key=lambda r: (-(r.weighted_in_degree + r.weighted_out_degree), r.activity_name),
    )[:15]

    isolated_activities = [
        r.activity_name for r in met.activity_metrics
        if r.unweighted_in_degree == 0 and r.unweighted_out_degree == 0
    ]

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "filename": val.filename,
        "validation_status": val.status,
        "input_row_count": val.input_row_count,
        "retained_row_count": val.retained_row_count,
        "excluded_row_count": val.excluded_row_count,
        "exclusion_counts": val.exclusion_counts,
        "student_count": len(cln.student_ids),
        "single_interaction_count": len(seq.single_interaction_students),
        "node_count": met.node_count,
        "edge_count": met.edge_count,
        "non_loop_edge_count": met.non_loop_edge_count,
        "self_loop_edge_count": met.self_loop_edge_count,
        "self_loop_total_weight": met.self_loop_total_weight,
        "total_transition_weight": met.total_transition_weight,
        "directed_density": met.directed_density,
        "has_transitions": met.has_transitions,
        "isolated_activities": isolated_activities,
        "top_activities": top_activities,
        "common_2_paths": met.common_2_paths[:15],
        "common_3_paths": met.common_3_paths[:15],
        "clustering_available": clu.available,
        "clustering_unavailable_reason": clu.unavailable_reason,
        "clustering_summaries": clu.cluster_summaries,
        "clustering_features": CLUSTERING_FEATURES,
        "session_gap_minutes": SESSION_GAP_MINUTES,
        "disclosures": disclosures,
        "static_network_png_b64": static_png_b64,
        "tie_summary": seq.tie_summary,
    }
