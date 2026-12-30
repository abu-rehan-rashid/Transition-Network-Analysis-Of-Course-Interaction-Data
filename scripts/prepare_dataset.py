"""Offline conversion script for the approved Universidad de Cádiz Moodle dataset.

DOI: 10.5281/zenodo.21410580 (Version 1.0.0, CC BY 4.0)

This script lives strictly OUTSIDE the Flask application so the canonical application
input schema (user_id, activity_name, timestamp; optional log_id, course_id) remains unchanged.

Approved transformations:
  - userid       -> user_id (trimmed text)
  - timecreated  -> timestamp (Unix epoch seconds -> ISO 8601 UTC YYYY-MM-DDTHH:MM:SSZ)
  - eventname    -> activity_name using moodle_activity_mapping_EN.json with the approved
                    2-label disambiguation preserving all 55 distinct Moodle event types:
                      \\mod_page\\event\\course_module_viewed     -> Page viewed
                      \\mod_feedback\\event\\course_module_viewed -> Feedback activity viewed
  - log_id and course_id are omitted (absent in source; never fabricated).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

EXPECTED_CSV_MD5 = "a181c4a4559ffe6bec5d81ee97fe4a6b"
EXPECTED_MAP_MD5 = "f1eb32cf04d3226c30e49e49bef99b19"

APPROVED_DISAMBIGUATION: dict[str, str] = {
    r"\mod_page\event\course_module_viewed": "Page viewed",
    r"\mod_feedback\event\course_module_viewed": "Feedback activity viewed",
}


def md5_hex(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def convert_dataset(raw_dir: Path, out_csv: Path, out_manifest: Path) -> dict:
    src_csv = raw_dir / "dataset-anon.csv"
    src_map = raw_dir / "moodle_activity_mapping_EN.json"

    if not src_csv.exists():
        raise FileNotFoundError(f"Source CSV not found: {src_csv}")
    if not src_map.exists():
        raise FileNotFoundError(f"Source mapping JSON not found: {src_map}")

    csv_md5 = md5_hex(src_csv)
    map_md5 = md5_hex(src_map)
    if csv_md5 != EXPECTED_CSV_MD5:
        raise ValueError(f"dataset-anon.csv MD5 mismatch: expected {EXPECTED_CSV_MD5}, got {csv_md5}")
    if map_md5 != EXPECTED_MAP_MD5:
        raise ValueError(f"moodle_activity_mapping_EN.json MD5 mismatch: expected {EXPECTED_MAP_MD5}, got {map_md5}")

    with src_map.open("r", encoding="utf-8") as f:
        raw_mapping: dict[str, str] = json.load(f)

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_manifest.parent.mkdir(parents=True, exist_ok=True)

    rows_written = 0
    distinct_users: set[str] = set()
    distinct_raw_events: set[str] = set()
    distinct_mapped_events: set[str] = set()
    min_ts: int | None = None
    max_ts: int | None = None
    unmapped_events: set[str] = set()

    with src_csv.open("r", encoding="utf-8", newline="") as fin, out_csv.open(
        "w", encoding="utf-8", newline=""
    ) as fout:
        reader = csv.DictReader(fin)
        writer = csv.writer(fout, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(["user_id", "activity_name", "timestamp"])

        for row in reader:
            raw_event = row["eventname"].strip()
            user_id = row["userid"].strip()
            ts_int = int(row["timecreated"].strip())

            distinct_raw_events.add(raw_event)
            distinct_users.add(user_id)
            if min_ts is None or ts_int < min_ts:
                min_ts = ts_int
            if max_ts is None or ts_int > max_ts:
                max_ts = ts_int

            if raw_event in APPROVED_DISAMBIGUATION:
                activity_name = APPROVED_DISAMBIGUATION[raw_event]
            elif raw_event in raw_mapping:
                activity_name = raw_mapping[raw_event]
            else:
                unmapped_events.add(raw_event)
                activity_name = raw_event

            distinct_mapped_events.add(activity_name.casefold())
            iso_utc = datetime.fromtimestamp(ts_int, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            writer.writerow([user_id, activity_name, iso_utc])
            rows_written += 1

    if unmapped_events:
        raise ValueError(f"Unmapped Moodle events encountered: {sorted(unmapped_events)}")

    manifest = {
        "source_doi": "10.5281/zenodo.21410580",
        "concept_doi": "10.5281/zenodo.21410579",
        "license": "CC BY 4.0",
        "source_csv": src_csv.name,
        "source_csv_md5": csv_md5,
        "source_mapping": src_map.name,
        "source_mapping_md5": map_md5,
        "output_csv": str(out_csv),
        "output_csv_md5": md5_hex(out_csv),
        "output_csv_bytes": out_csv.stat().st_size,
        "rows_converted": rows_written,
        "distinct_users": len(distinct_users),
        "distinct_raw_events": len(distinct_raw_events),
        "distinct_mapped_casefolded_activities": len(distinct_mapped_events),
        "timestamp_min_utc": datetime.fromtimestamp(min_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if min_ts is not None
        else None,
        "timestamp_max_utc": datetime.fromtimestamp(max_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if max_ts is not None
        else None,
        "disambiguations_applied": APPROVED_DISAMBIGUATION,
        "omitted_optional_columns": ["log_id", "course_id"],
        "provenance_limitations": [
            "No course_id column or .meta.json published; single-course status is supported by companion exporter code (WHERE log.courseid = %s) rather than direct export metadata.",
            "No role column published; student-only status is supported by companion exporter code (r.shortname = 'student') rather than row-level role labels.",
            "Companion publication (Caballero-Hernandez et al., 2026) demonstrates its workflow on a subset of low-performing students; whether dataset-anon.csv is that subset or a full cohort is unconfirmed.",
            "Timestamp precision is 1 second (Unix epoch); distinct events at the same second have uncertain sub-second ordering.",
            "Automated Moodle side-effect events (e.g., user_graded triggered on quiz submission) and course_viewed events (49.44%) are retained unmodified.",
        ],
    }

    with out_manifest.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Zenodo 10.5281/zenodo.21410580 to canonical CSV schema.")
    parser.add_argument("--raw-dir", type=Path, required=True, help="Directory with original dataset-anon.csv and JSON.")
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=Path("data/processed/uca_moodle_canonical.csv"),
        help="Destination canonical UTF-8 CSV path (gitignored).",
    )
    parser.add_argument(
        "--out-manifest",
        type=Path,
        default=Path("data/processed/uca_moodle_conversion_manifest.json"),
        help="Destination JSON conversion manifest path (gitignored).",
    )
    args = parser.parse_args()
    manifest = convert_dataset(args.raw_dir, args.out_csv, args.out_manifest)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
