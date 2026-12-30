"""Export controller serving CSV, XLSX, and standalone offline HTML Plotly downloads (FR010, UC009)."""

from __future__ import annotations

import io

from flask import Blueprint, abort, redirect, render_template, send_file, url_for

from app.controllers.upload_controller import get_active_result
from app.services.export_service import (
    EXPORT_FIGURES,
    EXPORT_TABLES,
    export_all_tables_xlsx,
    export_figure_html,
    export_table_csv,
    export_table_xlsx,
)

export_bp = Blueprint("export", __name__)


@export_bp.route("/export", methods=["GET"])
def export_page():
    result = get_active_result()
    if result is None or result.clustering is None:
        return redirect(url_for("upload.upload_page"))
    return render_template(
        "export.html",
        active_page="export",
        has_active_run=True,
        export_tables=EXPORT_TABLES,
        export_figures=EXPORT_FIGURES,
        clustering_available=result.clustering.available,
        clustering_unavailable_reason=result.clustering.unavailable_reason,
    )


@export_bp.route("/export/table/<table_name>/<fmt>", methods=["GET"])
def download_table(table_name: str, fmt: str):
    result = get_active_result()
    if result is None:
        return redirect(url_for("upload.upload_page"))

    fmt_clean = fmt.lower().strip()
    if fmt_clean not in ("csv", "xlsx"):
        abort(400, description="Supported table export formats are CSV and XLSX.")

    try:
        if table_name == "all" and fmt_clean == "xlsx":
            payload, filename = export_all_tables_xlsx(result)
            mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        elif fmt_clean == "csv":
            payload, filename = export_table_csv(result, table_name)
            mimetype = "text/csv; charset=utf-8"
        else:
            payload, filename = export_table_xlsx(result, table_name)
            mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    except KeyError:
        abort(404, description="Requested export table was not found.")
    except ValueError as exc:
        abort(400, description=str(exc))

    return send_file(
        io.BytesIO(payload),
        mimetype=mimetype,
        as_attachment=True,
        download_name=filename,
    )


@export_bp.route("/export/figure/<figure_name>", methods=["GET"])
def download_figure(figure_name: str):
    result = get_active_result()
    if result is None:
        return redirect(url_for("upload.upload_page"))
    try:
        payload, filename = export_figure_html(result, figure_name)
    except KeyError:
        abort(404, description="Requested export figure was not found.")
    except ValueError as exc:
        abort(400, description=str(exc))

    return send_file(
        io.BytesIO(payload),
        mimetype="text/html; charset=utf-8",
        as_attachment=True,
        download_name=filename,
    )
