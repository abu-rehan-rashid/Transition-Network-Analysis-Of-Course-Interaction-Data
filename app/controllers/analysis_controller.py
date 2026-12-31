"""Analysis controller rendering the dashboard and structured HTML report (UC007, UC008, D6, D7)."""

from __future__ import annotations

from flask import Blueprint, redirect, render_template, url_for

from app.controllers.upload_controller import get_active_result
from app.services.report_service import build_analytical_report
from app.services.visualization_service import (
    build_activity_degree_figure,
    build_cluster_distribution_figure,
    build_network_figure,
    build_transition_matrix_figure,
    figure_to_div,
    select_display_edges,
)
from config import CLUSTERING_FEATURES, VISUAL_SIMPLIFICATION_EDGE_LIMIT

analysis_bp = Blueprint("analysis", __name__)

_MATRIX_TABLE_NODE_LIMIT = 20
_STUDENT_PREVIEW_LIMIT = 50


@analysis_bp.route("/dashboard", methods=["GET"])
def dashboard():
    result = get_active_result()
    if result is None or result.cleaned is None or result.network is None or result.metrics is None or result.clustering is None:
        return redirect(url_for("upload.upload_page"))

    net_fig, is_simplified, shown_edges, total_edges = build_network_figure(
        result.network,
        result.metrics,
        edge_limit=VISUAL_SIMPLIFICATION_EDGE_LIMIT,
    )
    mat_fig = build_transition_matrix_figure(result.network)
    deg_fig = build_activity_degree_figure(result.metrics)
    clu_fig = build_cluster_distribution_figure(result.clustering)

    # Cap inline HTML table dimensions so large matrices/cohorts render well under 3 s (NFR001)
    show_matrix_table = result.metrics.node_count <= _MATRIX_TABLE_NODE_LIMIT
    matrix_activities = list(result.network.transition_matrix.index) if show_matrix_table else []
    matrix_rows = (
        [
            (act, [int(v) for v in result.network.transition_matrix.loc[act].tolist()])
            for act in matrix_activities
        ]
        if show_matrix_table
        else []
    )

    label_by_id = {cs.cluster_id: cs.behavior_label for cs in result.clustering.cluster_summaries}
    student_rows = []
    for sid in result.cleaned.student_ids[:_STUDENT_PREVIEW_LIMIT]:
        in_deg, out_deg = result.metrics.student_mean_degrees[sid]
        feat = result.clustering.student_features.loc[sid]
        cid = result.clustering.cluster_assignments.get(sid) if result.clustering.available else None
        student_rows.append(
            {
                "user_id": sid,
                "in_degree": in_deg,
                "out_degree": out_deg,
                "features": [float(feat[col]) for col in CLUSTERING_FEATURES],
                "cluster_id": cid,
                "behavior_label": label_by_id[cid] if cid is not None else None,
            }
        )

    return render_template(
        "dashboard.html",
        active_page="dashboard",
        has_active_run=True,
        result=result,
        network_div=figure_to_div(net_fig),
        is_simplified=is_simplified,
        shown_edges=shown_edges,
        total_edges=total_edges,
        matrix_div=figure_to_div(mat_fig),
        degree_div=figure_to_div(deg_fig),
        cluster_div=figure_to_div(clu_fig) if clu_fig is not None else None,
        show_matrix_table=show_matrix_table,
        matrix_activities=matrix_activities,
        matrix_rows=matrix_rows,
        clustering_features=CLUSTERING_FEATURES,
        student_rows=student_rows,
        total_student_count=len(result.cleaned.student_ids),
        student_preview_limit=_STUDENT_PREVIEW_LIMIT,
        top_2_paths=result.metrics.common_2_paths[:15],
        top_3_paths=result.metrics.common_3_paths[:15],
    )


@analysis_bp.route("/report", methods=["GET"])
def report():
    result = get_active_result()
    if result is None:
        return redirect(url_for("upload.upload_page"))
    report_data = build_analytical_report(result)
    figure, simplified, shown, total = build_network_figure(
        result.network, result.metrics, edge_limit=VISUAL_SIMPLIFICATION_EDGE_LIMIT)
    links, _, _ = select_display_edges(result.network.graph, edge_limit=VISUAL_SIMPLIFICATION_EDGE_LIMIT)
    visible = {n for a, b, _ in links for n in (a, b)}
    outside = [name for name in result.network.activities
               if name not in visible and name not in report_data["isolated_activities"]]
    return render_template(
        "report.html",
        active_page="report",
        has_active_run=True,
        report=report_data, network_div=figure_to_div(figure),
        outside=outside, is_simplified=simplified, shown_edges=shown, total_edges=total,
    )
