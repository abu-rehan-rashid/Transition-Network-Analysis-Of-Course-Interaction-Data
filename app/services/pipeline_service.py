"""End-to-end Phase Three analytical pipeline orchestrator."""

from __future__ import annotations

import time
from pathlib import Path

from app.data.db import persist_analysis_run
from app.data.run_store import RunStore
from app.services.clustering_service import cluster_students
from app.services.ingestion_service import ingest_bytes, ingest_file
from app.services.metrics_service import compute_metrics
from app.services.models import PipelineResult, RawDataset
from app.services.network_service import build_transition_network
from app.services.preprocessing_service import preprocess_and_pseudonymize
from app.services.sequence_service import generate_sequences
from app.services.validation_service import validate_dataset


def execute_from_raw(
    raw: RawDataset,
    *,
    run_store: RunStore | None = None,
    persist: bool = True,
    consume_rows: bool = False,
    t_start: float,
    t_after_ingest: float,
) -> PipelineResult:
    timings: dict[str, float] = {"ingestion_s": t_after_ingest - t_start}

    t0 = time.perf_counter()
    try:
        validation = validate_dataset(raw)
    finally:
        if consume_rows:
            raw.rows.clear()
    # Unrecognized header text may itself contain personal data.
    validation.raw_headers = ()
    validation.ignored_columns = ()
    timings["validation_s"] = time.perf_counter() - t0

    if validation.status == "rejected":
        timings["total_pipeline_s"] = time.perf_counter() - t_start
        return PipelineResult(
            run_id=None,
            db_path=None,
            validation=validation,
            cleaned=None,
            sequences=None,
            network=None,
            metrics=None,
            clustering=None,
            timings_seconds=timings,
        )

    t0 = time.perf_counter()
    cleaned = preprocess_and_pseudonymize(validation)
    # Cached results must not keep original identifiers after pseudonymization.
    validation.validated_rows.clear()
    timings["preprocessing_s"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    sequences = generate_sequences(cleaned)
    timings["sequencing_s"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    network = build_transition_network(sequences)
    timings["network_s"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    metrics = compute_metrics(sequences, network)
    timings["metrics_s"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    clustering = cluster_students(sequences, network)
    timings["clustering_s"] = time.perf_counter() - t0

    run_id: str | None = None
    db_path_str: str | None = None
    if persist:
        store = run_store or RunStore()
        t0 = time.perf_counter()
        run_id, _, db_path = store.create_run()
        try:
            persist_analysis_run(db_path, cleaned, network, metrics, clustering)
        except Exception:
            store.delete_run(run_id)
            raise
        db_path_str = str(db_path)
        timings["db_write_s"] = time.perf_counter() - t0
    else:
        timings["db_write_s"] = 0.0

    timings["total_pipeline_s"] = time.perf_counter() - t_start

    return PipelineResult(
        run_id=run_id,
        db_path=db_path_str,
        validation=validation,
        cleaned=cleaned,
        sequences=sequences,
        network=network,
        metrics=metrics,
        clustering=clustering,
        timings_seconds=timings,
    )


def run_pipeline_bytes(
    content: bytes,
    filename: str,
    *,
    run_store: RunStore | None = None,
    persist: bool = True,
) -> PipelineResult:
    """Execute complete analytical pipeline from uploaded raw bytes (in memory)."""
    t_start = time.perf_counter()
    raw = ingest_bytes(content, filename)
    t_after_ingest = time.perf_counter()
    return execute_from_raw(
        raw,
        run_store=run_store,
        persist=persist,
        t_start=t_start,
        t_after_ingest=t_after_ingest,
    )


def run_pipeline_file(
    path: Path | str,
    *,
    run_store: RunStore | None = None,
    persist: bool = True,
) -> PipelineResult:
    """Execute complete analytical pipeline from a local CSV or XLSX file."""
    t_start = time.perf_counter()
    raw = ingest_file(path)
    t_after_ingest = time.perf_counter()
    return execute_from_raw(
        raw,
        run_store=run_store,
        persist=persist,
        t_start=t_start,
        t_after_ingest=t_after_ingest,
    )
