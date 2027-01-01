# TNA verification record

## 1 January 2027 review

The two root specifications are unchanged. FR001–FR010 and SDD T01–T07 were checked against the evidence below. **NFR002 remains partially verified.** Native Safari, Windows Firefox and an unaided first-time user trial are outstanding. The earlier Chrome, Edge and WPS screenshots apply to the preceding revision. Hosted CI is separate.

- **T01–T03, T05 and T07.** The pinned Python suite passed 57 tests with 95% app statement coverage. Two added checks cover spacing for wrapped labels and data-dependent print text. The private Moodle evaluation repeated twice with identical pseudonyms, transitions and cluster assignments, zero foreign key errors and 180,184 transitions. Pipeline times were 3.7161 and 3.6048 seconds. The browser benchmark checked matrix hover, Clear Run and restart.
- **T04.** Chromium 158 on Linux rendered the four offline HTML charts with browser networking disabled. The workbook contained all nine sheets and 180,331 cleaned events. In the Moodle dashboard, report, enlarged report (1366 px), and offline network (1920 and 900 px), each expanded view had 40 arrow groups. Bounding rectangles of all 38 grey labels were checked against other grey labels and markers. Zero collisions were found. The narrow view scrolls horizontally. The A4 demo and Moodle PDFs each had four pages. Text extraction confirmed the Moodle totals, repeated pair and triple, and the 59.3% share of outgoing course views that repeated. The diagram remains a static image in print.
- **T06.** Same workload and host class as below, Python 3.12.16 with one OpenBLAS and OpenMP thread, Chromium 158 at 1366 × 850. Five 500-student pipeline times in seconds were 0.1183, 0.1148, 0.2798, 0.1018, 0.2764 (median 0.1183, max 0.2798). Dashboard times were 1.7670, 0.5820, 0.5559, 0.5347, 0.5020 (median 0.5559, max 1.7670). Both medians meet the 5 s and 3 s targets. Smaller runs took 0.0169 / 0.5102 seconds for 50 students and 0.0258 / 0.4226 for 100 students (pipeline / dashboard).

The dated records below describe previous builds. The current synthetic PDF has a separate network page and a separate rankings page.

## Previous results

31 December 2026 · Linux test environment · Python 3.12.16 · headless Chromium 158.0.8127.0 at 1366 × 850 · AMD EPYC 9V45 virtual host, about 9.7 GiB visible memory. Runtime and test packages are pinned in the requirements files. OpenBLAS and OpenMP were limited to one thread.

## Final specification audit • 31 December 2026

**Decision** — The tested workflows pass locally. Full acceptance remains open under NFR002. The specification baseline is the pair of root Word documents on main at `92e7918`. The SRS Git blob starts with `51798f4` and the SDD with `3abcfb2`. Neither document was changed. Results here apply to the revision containing this record. GitHub Actions is the separate record for hosted checks.

### Rechecked requirements

| Requirement | Implementation and evidence | Local result |
| --- | --- | --- |
| FR001 / UC001 | Upload and ingestion accept UTF-8 CSV and the first XLSX worksheet. A new regression opens a workbook with a leading chart sheet and preserves text ID 001. | Pass |
| FR002 / UC002 | Validation checks headers, mixed courses, conflicting IDs, unreadable and empty inputs. Web tests exercise rejection and the complete exclusion download. | Pass |
| FR003 / UC003 | Normalize whitespace, case and UTC. Preserve distinct event IDs and collapse duplicate tuples without IDs. Moodle retained 180,331 of 182,114 rows. All 1,783 exclusions were matching tuples. | Pass |
| FR004 / UC004 | Per-user timestamp order with input position for ties. The case study recorded 13,185 tie groups across 138 IDs. The true order within each tie is unknown. | Pass |
| FR005 / UC005 | Directed adjacent pairs include loops and span sessions. The reference fixture yields Lecture → Quiz twice, Quiz → Lecture once and Reading isolated. Moodle yielded 180,331 − 147 = 180,184 transitions. | Pass |
| FR006 / UC006 | Independent pair counts match both matrices. The 55-node case has 469 non-loop edges, 30 loop edges and 70,052 loop occurrences. Density is 469 / (55 × 54) = 0.157912. Tests cover both degree types, non-loop centralities, contiguous pairs/triples and undefined density. | Pass |
| FR007 / UC007 | Plotly graph shows the 40 highest-weight edges of 499 with disclosure. The heatmap retains all 55 × 55 cells. Reproduced numeric hover labels and verified activity names after correction. | Pass in Chromium |
| FR008 | Eight standardized features, one mean degree, K=3, seed 42 and ten starts. Tests cover entropy, singleton sessions, 30-minute boundary and unavailable clusters. Two identical profiles now correctly report one distinct vector. | Pass |
| FR009 / UC008 | Dashboard and report agree on the dominant repeated pair (53,094) and triple (31,947). Cluster counts 54 + 70 + 23 = 147. Windows screenshots support the previous build. | Pass locally |
| FR010 / UC009 | Parsed and compared all nine CSV tables against the combined workbook from the Moodle run, allowing numeric rounding. Opened all four downloaded plots in offline Chromium. | Pass |
| NFR001, NFR004 | Five full trials and two smaller runs below. The larger Moodle run also completed. Storage for a dense matrix grows with the square of activity count. No unrestricted scale claim. | Pass on reference host |
| NFR002 | Errors, labels and legends inspected. Native Safari and a first-time user trial remain unverified. Earlier Windows evidence does not cover this patch. | Partial |
| NFR003 | Repeated input, isolation, singletons, rejected replacement and clustering fallback covered by regression tests. | Pass |
| NFR005 | Five SQLite entities, foreign keys, pair uniqueness, null names, pseudonyms, separate runs, clear/replacement/restart. Web upload rows are released after validation and unused header text is dropped before caching. | Pass locally |
| NFR006 | UTF-8 and XLSX round trips, literal text labels and numeric workbook cells checked with openpyxl. Native desktop Excel rendering was not measured. | Pass for file formats |
| NFR007 | Reviewed controllers, services, configuration, data layer, tests and package allowlist. Python statement coverage for app was 95% (1,513 of 1,601 statements). | Pass |

### Interpretation and limits

The case study lacks course and role columns. Confirm single-course scope and user roles from the data provider before treating all 147 IDs as enrolled students. Without log IDs, legitimate identical events may be collapsed. These limitations remain visible in the analysis where detectable. No missing identifiers were fabricated. K-Means WCSS was 21.6453 on the synthetic sample and 480.5232 on Moodle. Silhouettes were 0.6389 and 0.2712 respectively. The latter suggests overlap. Neither measurement establishes an optimal K or predicts achievement.

For reproduction, run the regression suite and browser benchmark below. With an authorized local canonical CSV, run `python scripts/evaluate_phase3_real.py` to repeat the two-run analysis and integrity checks. Compare the downloaded CSV tables to their corresponding workbook sheets in row order and open each exported HTML with networking disabled. Keep private logs, workbooks and downloaded reports outside the public package.


## Results

- Two Moodle runs took 2.5450 and 2.4411 seconds and returned identical pseudonyms, total transition counts and cluster assignments. SQLite contained 147 student records with zero stored names, 180,331 logs, 14,517 per-student transition records, 147 metrics and three clusters. Foreign key violations were zero.

- Automated regression suite — 55 passed. Run `python -m pytest -q` after installing requirements-dev.txt.
- Synthetic browser workflow — upload, repeated replacement, four Plotly subplots and six summary values rendered. Clear Run emptied the cache and a fresh dashboard request redirected to Upload.
- Restart — in the earlier process test, stopped run.py with an active synthetic course using SIGINT, restarted with the same temporary root and reused the client session. Dashboard, report and export redirected to Upload. No prior SQLite run remained.
- Supplied Windows screenshots show Chrome and Edge passing the synthetic browser checks. These were earlier checks. Safari and Windows Firefox were not verified. Linux timings do not establish Windows performance.
- Print — the previous three-page sample uses synthetic data. Disable browser headers and footers and enable background graphics when saving a PDF.

## Requirements and test evidence

The reference documents are the final SRS and SDD in the repository root at commit `92e7918`. Paths below are relative to `tests/`. Pass refers to the stated scope. Browser coverage and user acceptance remain open.

| SDD test | SRS scope | Expected and observed | Result |
| --- | --- | --- | --- |
| T01 | FR001–003, NFR002/003/006 | Valid CSV and XLSX produced usable rows. Invalid headers, timestamps, duplicate IDs and mixed courses followed the rejection or exclusion rules. See `test_validation_preprocessing.py` and `test_web.py`. | Pass |
| T02 | FR004–006 | The worked example, ties, loops, isolated nodes and paths matched `test_sequences_network_metrics.py`. The independent matrix comparison below found zero mismatches. | Pass |
| T03 | FR008, NFR003 | Eight features, session boundary, reproducibility and insufficient samples matched `test_clustering.py`. Evaluation-only silhouette scores were 0.6389 for the demo and 0.2712 for Moodle. | Pass |
| T04 | FR007/009/010, NFR002/006 | The synthetic dashboard rendered in Chromium. Report, workbook, CSV and standalone Plotly responses passed `test_web.py`. Native Safari and Windows Firefox remain unverified. | Partial |
| T05 | NFR005 | Schema, pseudonyms and run separation passed `test_schema_privacy_lifecycle.py`. After Clear Run or app recreation, an old cookie could not load results or downloads. Dynamic responses now request private, no-store caching. Files deliberately saved by users remain on disk. | Pass locally |
| T06 | NFR001/004 | Both measured medians meet the limits below. | Pass on reference host |
| T07 | NFR007 | Reviewed controllers, services, storage and `config.py`. All 55 local tests passed. Windows and Linux CI results for each revision are recorded in GitHub Actions. | Pass locally |

### Independent check of exported counts

For each course, keep the first occurrence of each event ID (demo) or normalized student, activity and timestamp tuple (Moodle, no event IDs). Sort each student's events by timestamp and input position. Count adjacent pairs including repeats, then compare every source and target with the exported CSV. The demo matched 196/196 cells and 720 transitions. The separate Moodle run matched 3,025/3,025 cells and 180,184 transitions. Private input is excluded from the repository.

### Remaining user checks

On each outstanding browser, upload the synthetic demo and confirm 18 students and 738 events. Check the arrow from feedback viewed to course viewed and matrix row 4, column 2 (66). Confirm the course viewed loop (6), a legible print preview and matching spreadsheet values. Open the downloaded graph offline. Record OS, browser version and any failures. For usability, observe an unaided first-time user uploading the demo, locating the strongest transition and saving the report. No participant trial is claimed.

## Synthetic performance test

One course, 20 ordered events per student, 12 module labels, four fixed event intervals. The full workload has 9,500 transitions. Times in seconds. Pipeline includes ingestion through SQLite writes. Dashboard includes navigation through four rendered chart subplots and six summary values followed by two animation frames. A single browser session allows asset caching.

| Students | Events | Trial | Pipeline | Dashboard |
| ---: | ---: | --- | ---: | ---: |
| 500 | 10000 | 1 | 0.2005 | 0.8009 |
| 500 | 10000 | 2 | 0.0896 | 0.5385 |
| 500 | 10000 | 3 | 0.0961 | 0.4170 |
| 500 | 10000 | 4 | 0.2143 | 0.4134 |
| 500 | 10000 | 5 | 0.0933 | 0.3805 |
| 500 | 10000 | Median | 0.0961 | 0.4170 |
| 500 | 10000 | Maximum | 0.2143 | 0.8009 |
| 50 | 1000 | 1 | 0.0156 | 0.3770 |
| 100 | 2000 | 1 | 0.0253 | 0.3962 |

Both full-workload medians meet the design targets of 5 s for processing and 3 s for the dashboard. The separate Moodle case study in the README uses different data.

## Network readability

Chromium checks at 1500, 1280 and 390 CSS pixels covered the Moodle overview (40 arrows) and the synthetic demo (20 arrows). The two overview graphs had no overlapping activity label boxes or horizontal label clipping within the plot. At narrow widths the chart scrolls horizontally. The Moodle run also exercised activity highlighting, the printable image and offline HTML. These checks cover the two example layouts. Other activity names and graph structures can change spacing.

## Optional reproduction

From the extracted project root with the development environment active, run the commands below. Playwright is only needed for the browser benchmark. The script uses a temporary run directory and local server, then checks Clear Run and application reinitialization. Each output row gives students, pipeline seconds and dashboard seconds. Browser versions and available resources can affect timings.

```sh
python -m pip install playwright
python -m playwright install chromium
python scripts/benchmark.py
```

For a manual restart check, upload data/sample/course-demo.csv, stop the server without clearing, relaunch start.cmd and request /dashboard in the same browser. Expect /upload with no previous analysis. Downloaded files remain on disk.
