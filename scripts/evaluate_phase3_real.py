"""Offline Phase Three evaluation script for the approved real-world Zenodo dataset.

Runs data/processed/uca_moodle_canonical.csv through the exact Phase Three pipeline,
verifies SQLite integrity and deterministic reproducibility, saves measured JSON metrics
to scratch storage, and cleans up all temporary run databases afterwards.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.data.db import verify_database_integrity
from app.data.run_store import RunStore
from app.services.pipeline_service import run_pipeline_file


def main() -> int:
    csv_path = ROOT / "data" / "processed" / "uca_moodle_canonical.csv"
    out_json = ROOT / "temp_runs" / "phase3_real_metrics.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)

    store = RunStore(root_dir=ROOT / "temp_runs" / "_phase3_eval")
    try:
        r1 = run_pipeline_file(csv_path, run_store=store, persist=True)
        r2 = run_pipeline_file(csv_path, run_store=store, persist=True)

        assert r1.validation.status in ("accepted", "accepted_with_exclusions")
        assert r1.cleaned and r1.sequences and r1.network and r1.metrics and r1.clustering

        reproducible_clusters = r1.clustering.cluster_assignments == r2.clustering.cluster_assignments
        reproducible_pseudonyms = r1.cleaned.student_ids == r2.cleaned.student_ids
        reproducible_transitions = r1.metrics.total_transition_weight == r2.metrics.total_transition_weight

        db_check = verify_database_integrity(r1.db_path)

        top_activities = sorted(
            r1.metrics.activity_metrics,
            key=lambda a: (-a.weighted_in_degree - a.weighted_out_degree, a.activity_name),
        )[:10]

        report = {
            "dataset_type": "real_world_primary",
            "source_doi": "10.5281/zenodo.21410580",
            "license": "CC BY 4.0",
            "input_file": str(csv_path.relative_to(ROOT)),
            "validation": {
                "status": r1.validation.status,
                "input_row_count": r1.validation.input_row_count,
                "retained_row_count": r1.validation.retained_row_count,
                "excluded_row_count": r1.validation.excluded_row_count,
                "deduplication_pct": round(r1.validation.excluded_row_count / r1.validation.input_row_count * 100, 4),
                "exclusion_counts": r1.validation.exclusion_counts,
                "course_id_status": r1.validation.course_id_status,
                "has_log_id_column": r1.validation.has_log_id_column,
            },
            "sequences": {
                "distinct_students": len(r1.cleaned.student_ids),
                "single_interaction_students": len(r1.sequences.single_interaction_students),
                "tied_group_count": r1.sequences.tie_summary.tied_group_count,
                "excess_tied_row_count": r1.sequences.tie_summary.excess_tied_row_count,
                "affected_student_count": r1.sequences.tie_summary.affected_student_count,
                "affected_student_pct": round(
                    r1.sequences.tie_summary.affected_student_count / len(r1.cleaned.student_ids) * 100, 2
                ),
            },
            "network_metrics": {
                "node_count": r1.metrics.node_count,
                "edge_count": r1.metrics.edge_count,
                "non_loop_edge_count": r1.metrics.non_loop_edge_count,
                "self_loop_edge_count": r1.metrics.self_loop_edge_count,
                "self_loop_total_weight": r1.metrics.self_loop_total_weight,
                "total_transition_weight": r1.metrics.total_transition_weight,
                "directed_density_excl_loops": r1.metrics.directed_density,
                "transition_prob_max_row_error": r1.metrics.transition_prob_max_row_error,
                "top_10_activities_by_total_weighted_degree": [
                    {
                        "activity": a.activity_name,
                        "w_in": a.weighted_in_degree,
                        "w_out": a.weighted_out_degree,
                        "u_in": a.unweighted_in_degree,
                        "u_out": a.unweighted_out_degree,
                        "self_loop_w": a.self_loop_weight,
                        "in_cent": a.in_degree_centrality,
                        "out_cent": a.out_degree_centrality,
                    }
                    for a in top_activities
                ],
                "top_10_2_paths": [{"path": list(p), "count": c} for p, c in r1.metrics.common_2_paths[:10]],
                "top_10_3_paths": [{"path": list(p), "count": c} for p, c in r1.metrics.common_3_paths[:10]],
            },
            "clustering_evaluation_only": {
                "available": r1.clustering.available,
                "feature_count": len(r1.clustering.feature_names),
                "feature_names": list(r1.clustering.feature_names),
                "k_configured": r1.clustering.k_configured,
                "random_seed": r1.clustering.random_seed,
                "n_init": r1.clustering.n_init,
                "distinct_standardized_vectors": r1.clustering.distinct_standardized_vectors,
                "wcss_inertia": r1.clustering.wcss,
                "silhouette_score": r1.clustering.silhouette_score,
                "clusters": [
                    {
                        "cluster_id": cs.cluster_id,
                        "behavior_label": cs.behavior_label,
                        "student_count": cs.student_count,
                        "proportion": round(cs.proportion, 4),
                        "feature_means": {k: round(v, 4) for k, v in cs.feature_means.items()},
                    }
                    for cs in r1.clustering.cluster_summaries
                ],
            },
            "reproducibility": {
                "identical_pseudonyms": reproducible_pseudonyms,
                "identical_total_transitions": reproducible_transitions,
                "identical_cluster_assignments": reproducible_clusters,
            },
            "database_integrity": db_check,
            "timings_run1_seconds": {k: round(v, 4) for k, v in r1.timings_seconds.items()},
            "timings_run2_seconds": {k: round(v, 4) for k, v in r2.timings_seconds.items()},
        }
        out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        store.cleanup_all_runs()
        try:
            store.root_dir.rmdir()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
