"""Flask application factory for Transition Network Analysis of Course Interaction Data."""

from __future__ import annotations

import atexit
import secrets
from io import BytesIO
from pathlib import Path
from typing import Any

from flask import Flask, Request, render_template, request

import config
from app.controllers.analysis_controller import analysis_bp
from app.controllers.export_controller import export_bp
from app.controllers.upload_controller import upload_bp
from app.data.run_store import RunStore


class _MemoryRequest(Request):
    """Keep bounded multipart uploads off the filesystem, including large CSVs."""

    def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
        return BytesIO()


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the modular Flask application with isolated temp-run lifecycle."""
    app = Flask(__name__, template_folder="templates", static_folder="static")

    app.request_class = _MemoryRequest
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        MAX_UPLOAD_BYTES=config.MAX_UPLOAD_BYTES,
        MAX_CONTENT_LENGTH=config.MAX_UPLOAD_BYTES + 1024 * 1024,  # slight overhead for multipart headers
        TEMP_RUNS_ROOT=config.TEMP_RUNS_ROOT,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    run_store = RunStore(root_dir=Path(app.config["TEMP_RUNS_ROOT"]))
    # Clean up any abandoned temporary runs left over from a prior crash or restart (SDD Section 7)
    run_store.cleanup_all_runs(ignore_errors=True)

    app.extensions["run_store"] = run_store
    app.extensions["run_cache"] = {}

    if not app.config.get("TESTING"):
        atexit.register(run_store.cleanup_all_runs, ignore_errors=True)

    app.register_blueprint(upload_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(export_bp)

    @app.after_request
    def prevent_result_caching(response):
        # A previous run may have been cleared or replaced since the last request.
        if request.endpoint not in {"static", "upload.serve_plotly_js"}:
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.errorhandler(400)
    def bad_request(error):
        return (
            render_template(
                "error.html",
                code=400,
                title="Bad Request",
                message=getattr(error, "description", "The request could not be processed."),
            ),
            400,
        )

    @app.errorhandler(404)
    def not_found(error):
        return (
            render_template(
                "error.html",
                code=404,
                title="Page Not Found",
                message=getattr(error, "description", "The requested page or resource does not exist."),
            ),
            404,
        )

    @app.errorhandler(413)
    def payload_too_large(_error):
        limit_mb = app.config["MAX_UPLOAD_BYTES"] // (1024 * 1024)
        return (
            render_template(
                "error.html",
                code=413,
                title="File Too Large",
                message=f"Uploaded file exceeds the maximum allowed size of {limit_mb} MB.",
            ),
            413,
        )

    @app.errorhandler(500)
    def internal_error(_error):
        return (
            render_template(
                "error.html",
                code=500,
                title="Internal Server Error",
                message="An unexpected error occurred while processing the request.",
            ),
            500,
        )

    return app
