# TNA verification record

31 December 2026 · Linux test environment · Python 3.12.16 · headless Chromium 158.0.8127.0 at 1366 × 850 · AMD EPYC 9V45 virtual host, about 9.7 GiB visible memory. Runtime and test packages are pinned in the requirements files. OpenBLAS and OpenMP were limited to one thread.

## Results

- Automated regression suite — 50 passed. Run `python -m pytest -q` after installing requirements-dev.txt.
- Synthetic browser workflow — upload, repeated replacement, four Plotly subplots and six summary values rendered. Clear Run emptied the cache and a fresh dashboard request redirected to Upload.
- Restart — in the earlier process test, stopped run.py with an active synthetic course using SIGINT, restarted with the same temporary root and reused the client session. Dashboard, report and export redirected to Upload. No prior SQLite run remained.
- Supplied Windows screenshots show Chrome and Edge passing the synthetic browser checks. These were earlier checks. Safari and Windows Firefox were not verified. Linux timings do not establish Windows performance.
- Print — the included three-page sample uses synthetic data. Disable browser headers and footers and enable background graphics when saving a PDF.

## Requirements and test evidence

The reference documents are the final SRS and SDD in the repository root at commit `1af0e0a`. Paths below are relative to `tests/`. Pass refers to the stated scope. Browser coverage and user acceptance remain open.

| SDD test | SRS scope | Expected and observed | Result |
| --- | --- | --- | --- |
| T01 | FR001–003, NFR002/003/006 | Valid CSV and XLSX produced usable rows. Invalid headers, timestamps, duplicate IDs and mixed courses followed the rejection or exclusion rules. See `test_validation_preprocessing.py` and `test_web.py`. | Pass |
| T02 | FR004–006 | The worked example, ties, loops, isolated nodes and paths matched `test_sequences_network_metrics.py`. The independent matrix comparison below found zero mismatches. | Pass |
| T03 | FR008, NFR003 | Eight features, session boundary, reproducibility and insufficient samples matched `test_clustering.py`. Evaluation-only silhouette scores were 0.6389 for the demo and 0.2712 for Moodle. | Pass |
| T04 | FR007/009/010, NFR002/006 | The synthetic dashboard rendered in Chromium. Report, workbook, CSV and standalone Plotly responses passed `test_web.py`. Native Safari and Windows Firefox remain unverified. | Partial |
| T05 | NFR005 | Schema, pseudonyms and run separation passed `test_schema_privacy_lifecycle.py`. After Clear Run or app recreation, an old cookie could not load results or downloads. Dynamic responses now request private, no-store caching. Files deliberately saved by users remain on disk. | Pass locally |
| T06 | NFR001/004 | Both measured medians meet the limits below. | Pass on reference host |
| T07 | NFR007 | Reviewed controllers, services, storage and `config.py`. All 50 local tests passed. Windows and Linux CI results for each revision are recorded in GitHub Actions. | Pass locally |

### Independent check of exported counts

For each course, keep the first occurrence of each event ID (demo) or normalized student, activity and timestamp tuple (Moodle, no event IDs). Sort each student's events by timestamp and input position. Count adjacent pairs including repeats, then compare every source and target with the exported CSV. The demo matched 196/196 cells and 720 transitions. The separate Moodle run matched 3,025/3,025 cells and 180,184 transitions. Private input is excluded from the repository.

### Remaining user checks

On each outstanding browser, upload the synthetic demo and confirm 18 students and 738 events. Check the arrow from feedback viewed to course viewed and matrix row 4, column 2 (66). Confirm the course viewed loop (6), a legible print preview and matching spreadsheet values. Open the downloaded graph offline. Record OS, browser version and any failures. For usability, observe an unaided first-time user uploading the demo, locating the strongest transition and saving the report. No participant trial is claimed.

## Synthetic performance test

One course, 20 ordered events per student, 12 module labels, four fixed event intervals. The full workload has 9,500 transitions. Times in seconds. Pipeline includes ingestion through SQLite writes. Dashboard includes navigation through four rendered chart subplots and six summary values followed by two animation frames. A single browser session allows asset caching.

| Students | Events | Trial | Pipeline | Dashboard |
| ---: | ---: | --- | ---: | ---: |
| 500 | 10000 | 1 | 0.1341 | 1.1097 |
| 500 | 10000 | 2 | 0.0984 | 0.5552 |
| 500 | 10000 | 3 | 0.2689 | 0.5603 |
| 500 | 10000 | 4 | 0.0988 | 0.4842 |
| 500 | 10000 | 5 | 0.2697 | 0.5026 |
| 500 | 10000 | Median | 0.1341 | 0.5552 |
| 500 | 10000 | Maximum | 0.2697 | 1.1097 |
| 50 | 1000 | 1 | 0.0185 | 0.5164 |
| 100 | 2000 | 1 | 0.0286 | 0.4961 |

Both full-workload medians meet the design targets of 5 s for processing and 3 s for the dashboard. The separate Moodle case study in the README uses different data.

## Optional reproduction

From the extracted project root with the development environment active, run the commands below. Playwright is only needed for the browser benchmark. The script uses a temporary run directory and local server, then checks Clear Run and application reinitialization. Each output row gives students, pipeline seconds and dashboard seconds. Browser versions and available resources can affect timings.

```sh
python -m pip install playwright
python -m playwright install chromium
python scripts/benchmark.py
```

For a manual restart check, upload data/sample/course-demo.csv, stop the server without clearing, relaunch start.cmd and request /dashboard in the same browser. Expect /upload with no previous analysis. Downloaded files remain on disk.
