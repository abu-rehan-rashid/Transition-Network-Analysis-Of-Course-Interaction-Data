"""Export service for CSV, XLSX, and standalone offline HTML Plotly figures (FR010, UC009, D6, D9)."""

from __future__ import annotations

import csv
import io
from typing import Any

import openpyxl

from app.services.models import PipelineResult
from app.services.visualization_service import (
    build_activity_degree_figure,
    build_cluster_distribution_figure,
    build_network_figure,
    build_transition_matrix_figure,
    figure_to_standalone_html,
)
from config import CLUSTERING_FEATURES

EXPORT_TABLES: tuple[tuple[str, str, str], ...] = (
    ("cleaned_logs", "Cleaned Interaction Logs (LMS_LOGS)", "Pseudonymized, UTC-normalized retained events."),
    ("transitions", "Student Transitions (TRANSITIONS)", "Directed activity-pair counts per pseudonymized student."),
    ("transition_matrix", "Transition Frequency Matrix", "Aggregate matrix (rows = source, columns = target)."),
    ("activity_metrics", "Activity Network Metrics", "Unweighted/weighted in & out degrees, loops, and non-loop centrality."),
    ("common_2_paths", "Observed 2-Activity Pathways", "All contiguous 2-activity subsequences sorted by frequency."),
    ("common_3_paths", "Observed 3-Activity Pathways", "All contiguous 3-activity subsequences sorted by frequency."),
    ("student_metrics", "Student Metrics & Features", "Mean degrees, 8 clustering features, and cluster assignment."),
    ("cluster_summary", "Cluster Summary", "Descriptive cluster sizes and feature means/medians (when available)."),
    ("course_summary", "Course Summary & Validation", "Validation counts, exclusions, tie summary, and graph aggregates."),
)

EXPORT_FIGURES: tuple[tuple[str, str, str], ...] = (
    ("network_graph", "Transition Network Graph", "Interactive directed weighted activity network."),
    ("transition_matrix", "Transition Frequency Heatmap", "Heatmap of source-to-target transition frequencies."),
    ("activity_degrees", "Activity Weighted Degrees", "Grouped weighted in-degree and out-degree bar chart."),
    ("cluster_distribution", "Cluster Distribution Chart", "Student distribution across K = 3 behavior clusters."),
)

_UNDEFINED = "Undefined"
_UNASSIGNED = "Unassigned"


def _require_complete(result: PipelineResult) -> None:
    if not (result.cleaned and result.sequences and result.network and result.metrics and result.clustering):
        raise ValueError("No completed analysis results are available for export.")


def build_table_rows(result: PipelineResult, table_name: str) -> tuple[list[str], list[list[Any]]]:
    """Return exact (headers, rows) matching computed analytical results."""
    _require_complete(result)
    assert result.cleaned and result.sequences and result.network and result.metrics and result.clustering

    val = result.validation
    cln = result.cleaned
    seq = result.sequences
    net = result.network
    met = result.metrics
    clu = result.clustering

    if table_name == "cleaned_logs":
        headers = ["log_id", "user_id", "timestamp", "activity_name"]
        rows = [[ev.log_id, ev.user_id, ev.timestamp_iso, ev.activity_name] for ev in cln.events]
        return headers, rows

    if table_name == "transitions":
        headers = ["trans_id", "user_id", "from_activity", "to_activity", "weight"]
        rows = [[tid, uid, src, dst, int(w)] for tid, uid, src, dst, w in net.student_transitions]
        return headers, rows

    if table_name == "transition_matrix":
        mat = net.transition_matrix
        headers = ["from_activity", *list(mat.columns)]
        rows = [[act, *[int(v) for v in mat.loc[act].tolist()]] for act in mat.index]
        return headers, rows

    if table_name == "activity_metrics":
        headers = [
            "activity_name",
            "unweighted_in_degree",
            "unweighted_out_degree",
            "weighted_in_degree",
            "weighted_out_degree",
            "non_loop_unweighted_in_degree",
            "non_loop_unweighted_out_degree",
            "self_loop_count",
            "self_loop_weight",
            "in_degree_centrality",
            "out_degree_centrality",
        ]
        rows = [
            [
                r.activity_name,
                r.unweighted_in_degree,
                r.unweighted_out_degree,
                r.weighted_in_degree,
                r.weighted_out_degree,
                r.non_loop_unweighted_in_degree,
                r.non_loop_unweighted_out_degree,
                r.self_loop_count,
                r.self_loop_weight,
                round(r.in_degree_centrality, 8) if r.in_degree_centrality is not None else _UNDEFINED,
                round(r.out_degree_centrality, 8) if r.out_degree_centrality is not None else _UNDEFINED,
            ]
            for r in met.activity_metrics
        ]
        return headers, rows

    if table_name == "common_2_paths":
        headers = ["step_1", "step_2", "count"]
        rows = [[a, b, c] for (a, b), c in met.common_2_paths]
        return headers, rows

    if table_name == "common_3_paths":
        headers = ["step_1", "step_2", "step_3", "count"]
        rows = [[a, b, d, c] for (a, b, d), c in met.common_3_paths]
        return headers, rows

    if table_name == "student_metrics":
        label_by_id = {cs.cluster_id: cs.behavior_label for cs in clu.cluster_summaries}
        headers = ["user_id", "in_degree", "out_degree", *list(CLUSTERING_FEATURES), "cluster_id", "behavior_label"]
        rows = []
        for sid in cln.student_ids:
            in_deg, out_deg = met.student_mean_degrees[sid]
            feat_row = clu.student_features.loc[sid]
            cid = clu.cluster_assignments.get(sid) if clu.available else None
            rows.append(
                [
                    sid,
                    round(float(in_deg), 8),
                    round(float(out_deg), 8),
                    *[round(float(feat_row[col]), 8) for col in CLUSTERING_FEATURES],
                    cid if cid is not None else _UNASSIGNED,
                    label_by_id[cid] if cid is not None else _UNASSIGNED,
                ]
            )
        return headers, rows

    if table_name == "cluster_summary":
        if not clu.available:
            return ["status", "reason"], [["Unavailable", clu.unavailable_reason or "Clustering unavailable."]]
        mean_headers = [f"mean_{col}" for col in CLUSTERING_FEATURES]
        med_headers = [f"median_{col}" for col in CLUSTERING_FEATURES]
        headers = ["cluster_id", "behavior_label", "description", "student_count", "proportion", *mean_headers, *med_headers]
        rows = [
            [
                cs.cluster_id,
                cs.behavior_label,
                cs.description,
                cs.student_count,
                round(cs.proportion, 6),
                *[round(cs.feature_means[col], 6) for col in CLUSTERING_FEATURES],
                *[round(cs.feature_medians[col], 6) for col in CLUSTERING_FEATURES],
            ]
            for cs in clu.cluster_summaries
        ]
        return headers, rows

    if table_name == "course_summary":
        headers = ["metric", "value"]
        density_val: Any = round(met.directed_density, 8) if met.directed_density is not None else _UNDEFINED
        rows = [
            ["filename", val.filename],
            ["validation_status", val.status],
            ["course_id_status", val.course_id_status],
            ["log_id_generated", cln.log_id_generated],
            ["input_row_count", val.input_row_count],
            ["retained_row_count", val.retained_row_count],
            ["excluded_row_count", val.excluded_row_count],
            ["distinct_students", len(cln.student_ids)],
            ["single_interaction_students", len(seq.single_interaction_students)],
            ["timestamp_tie_groups", seq.tie_summary.tied_group_count],
            ["timestamp_tie_excess_rows", seq.tie_summary.excess_tied_row_count],
            ["timestamp_tie_affected_students", seq.tie_summary.affected_student_count],
            ["node_count", met.node_count],
            ["edge_count_incl_loops", met.edge_count],
            ["non_loop_edge_count", met.non_loop_edge_count],
            ["self_loop_edge_count", met.self_loop_edge_count],
            ["self_loop_total_weight", met.self_loop_total_weight],
            ["total_transition_weight", met.total_transition_weight],
            ["directed_density_excl_loops", density_val],
            ["has_transitions", met.has_transitions],
            ["clustering_available", clu.available],
            ["clustering_note", clu.unavailable_reason or "K-Means (K=3) populated."],
        ]
        for reason, cnt in sorted(val.exclusion_counts.items()):
            rows.append([f"excluded_{reason}", cnt])
        return headers, rows

    raise KeyError(f"Unknown export table: {table_name}")


def _csv_safe_cell(value: Any) -> Any:
    """Prevent spreadsheet formula injection on untrusted text labels while leaving numbers intact."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def export_table_csv(result: PipelineResult, table_name: str) -> tuple[bytes, str]:
    headers, rows = build_table_rows(result, table_name)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([_csv_safe_cell(v) for v in headers])
    for row in rows:
        writer.writerow([_csv_safe_cell(v) for v in row])
    # UTF-8 with BOM opens cleanly in Microsoft Excel as well as standard spreadsheet tools (NFR006)
    return buf.getvalue().encode("utf-8-sig"), f"tna_{table_name}.csv"


def _write_sheet(ws, headers, rows):
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    # Set the view before streaming the first row to the worksheet.
    ws.freeze_panes = "B2"
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 0 if len(headers) > 12 else 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = ws.page_margins.right = 0.35
    ws.page_margins.top = ws.page_margins.bottom = 0.65
    ws.oddHeader.left.text = "&B&A"
    ws.oddHeader.right.text = "Course interaction analysis"
    ws.sheet_format.defaultRowHeight = 18
    if rows and ws.title in ("common_2_paths", "common_3_paths", "cluster_summary"):
        from openpyxl.formatting.rule import DataBarRule
        field = "count" if "count" in headers else "proportion"
        if field in headers:
            col = get_column_letter(headers.index(field) + 1)
            ws.conditional_formatting.add(f"{col}2:{col}{len(rows)+1}", DataBarRule(
                start_type="num", start_value=0, end_type="max", color="8CD6CC", showValue=True))
    ws.print_title_rows = "1:1"
    ws.print_title_cols = "A:A"
    ws.oddFooter.right.text = "Page &P of &N"
    ws.oddFooter.left.text = "Transition Network Analysis"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    ws.row_dimensions[1].height = 42
    ws.sheet_properties.tabColor = "098478" if ws.title.endswith("summary") else "185782"
    for i, name in enumerate(headers, 1):
        sample = [len(str(row[i-1])) for row in rows[:150] if isinstance(row[i-1], str)]
        width = max(14, min(42, len(name)+5), min(52, max(sample, default=0)+4))
        ws.column_dimensions[get_column_letter(i)].width = 72 if name == "description" else width

    navy = PatternFill("solid", fgColor="143C55")
    teal = PatternFill("solid", fgColor="08766F")
    stripe = PatternFill("solid", fgColor="EFF6F9")
    heading = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    wrap = Alignment(vertical="center", wrap_text=True)
    for i, row in enumerate([headers] + rows):
        cells = []
        for j, value in enumerate(row):
            # Preserve long identifiers and prevent formula interpretation.
            if isinstance(value, int) and abs(value) >= 10**15:
                value = str(value)
            item = WriteOnlyCell(ws, value=value)
            if isinstance(value, str):
                item.data_type = "s"
            if i == 0:
                item.fill = teal if j == 0 else navy
                item.font = heading
                item.alignment = wrap
            else:
                if i % 2 == 0:
                    item.fill = stripe
                if isinstance(value, str) and len(value) > 42:
                    item.alignment = wrap
                if headers[j] == "description":
                    ws.row_dimensions[i+1].height = 108
                if type(value) is float:
                    item.number_format = "0.00%" if headers[j] == "proportion" else "#,##0.00######"
                elif type(value) is int and not headers[j].endswith("_id"):
                    item.number_format = "#,##0"
            cells.append(item)
        ws.append(cells)


def export_table_xlsx(result: PipelineResult, table_name: str) -> tuple[bytes, str]:
    headers, rows = build_table_rows(result, table_name)
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet(table_name[:31])
    _write_sheet(ws, headers, rows)
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue(), f"tna_{table_name}.xlsx"


def export_all_tables_xlsx(result: PipelineResult) -> tuple[bytes, str]:
    """Combine all analytical tables into one multi-sheet XLSX workbook (strictly XLSX format)."""
    _require_complete(result)
    wb = openpyxl.Workbook(write_only=True)
    for key, _, _ in EXPORT_TABLES:
        headers, rows = build_table_rows(result, key)
        ws = wb.create_sheet(key[:31])
        _write_sheet(ws, headers, rows)
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue(), "tna_all_results.xlsx"


def export_figure_html(result: PipelineResult, figure_name: str) -> tuple[bytes, str]:
    """Export standalone offline HTML Plotly figure (D9)."""
    _require_complete(result)
    assert result.network and result.metrics and result.clustering

    if figure_name == "network_graph":
        fig, _, _, _ = build_network_figure(result.network, result.metrics)
    elif figure_name == "transition_matrix":
        fig = build_transition_matrix_figure(result.network)
    elif figure_name == "activity_degrees":
        fig = build_activity_degree_figure(result.metrics)
    elif figure_name == "cluster_distribution":
        fig = build_cluster_distribution_figure(result.clustering)
        if fig is None:
            raise ValueError("Cluster distribution chart is unavailable for this dataset.")
    else:
        raise KeyError(f"Unknown export figure: {figure_name}")

    html = figure_to_standalone_html(fig)
    return html.encode("utf-8"), f"tna_{figure_name}.html"
