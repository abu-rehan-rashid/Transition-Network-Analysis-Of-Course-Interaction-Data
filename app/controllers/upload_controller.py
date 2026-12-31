"""Upload controller handling file upload, validation preview, run cleanup & local Plotly asset."""

from __future__ import annotations

import time
from dataclasses import replace

import plotly.offline as po
from flask import Blueprint, Response, current_app, redirect, render_template, request, session, url_for

from app.controllers.validation_controller import read_uploaded_dataset
from app.services.ingestion_service import IngestionError
from app.services.pipeline_service import execute_from_raw

upload_bp = Blueprint("upload", __name__)

_PLOTLY_JS_CACHE: bytes | None = None


def get_active_result():
    """Retrieve the active session's isolated PipelineResult, or None if missing/expired."""
    run_id = session.get("run_id")
    if not run_id:
        return None
    cache = current_app.extensions["run_cache"]
    store = current_app.extensions["run_store"]
    result = cache.get(run_id)
    if result is None or store.get_db_path(run_id) is None:
        session.pop("run_id", None)
        cache.pop(run_id, None)
        return None
    return result


def clear_active_run() -> None:
    """Delete only the current session's isolated run directory and cached results."""
    run_id = session.pop("run_id", None)
    if not run_id:
        return
    cache = current_app.extensions["run_cache"]
    store = current_app.extensions["run_store"]
    cache.pop(run_id, None)
    try:
        store.delete_run(run_id)
    except ValueError:
        pass


@upload_bp.route("/assets/plotly.js", methods=["GET"])
def serve_plotly_js() -> Response:
    """Serve Plotly.js from the installed package so the dashboard works fully offline without CDNs."""
    global _PLOTLY_JS_CACHE
    if _PLOTLY_JS_CACHE is None:
        _PLOTLY_JS_CACHE = po.get_plotlyjs().encode("utf-8")
    return Response(
        _PLOTLY_JS_CACHE,
        mimetype="application/javascript",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@upload_bp.route("/", methods=["GET"])
@upload_bp.route("/upload", methods=["GET"])
def upload_page():
    active_result = get_active_result()
    return render_template(
        "upload.html",
        active_page="upload",
        has_active_run=active_result is not None,
        result=active_result,
        validation_error=None,
        max_upload_mb=current_app.config["MAX_UPLOAD_BYTES"] // (1024 * 1024),
    )


@upload_bp.route("/upload", methods=["POST"])
def upload_post():
    started = time.perf_counter()
    file_storage = request.files.get("dataset")
    max_bytes = int(current_app.config["MAX_UPLOAD_BYTES"])
    try:
        raw = read_uploaded_dataset(file_storage, max_bytes=max_bytes)
    except IngestionError as exc:
        return (
            render_template(
                "upload.html",
                active_page="upload",
                has_active_run=get_active_result() is not None,
                result=None,
                validation_error=str(exc),
                max_upload_mb=max_bytes // (1024 * 1024),
            ),
            400,
        )

    store = current_app.extensions["run_store"]
    cache = current_app.extensions["run_cache"]
    raw = replace(raw, filename="upload." + raw.file_format)
    result = execute_from_raw(
        raw, run_store=store, persist=True, consume_rows=True,
        t_start=started, t_after_ingest=time.perf_counter(),
    )
    del raw

    if result.validation.status == "rejected":
        return (
            render_template(
                "upload.html",
                active_page="upload",
                has_active_run=get_active_result() is not None,
                result=result,
                validation_error=None,
                max_upload_mb=max_bytes // (1024 * 1024),
            ),
            400,
        )

    clear_active_run()
    assert result.run_id is not None
    session["run_id"] = result.run_id
    cache[result.run_id] = result

    return render_template(
        "upload.html",
        active_page="upload",
        has_active_run=True,
        result=result,
        validation_error=None,
        max_upload_mb=max_bytes // (1024 * 1024),
    )


@upload_bp.route("/clear", methods=["POST"])
def clear_run():
    clear_active_run()
    return redirect(url_for("upload.upload_page"))
