# TNA 6.5 verification record

30 December 2026 · Linux test environment · Python 3.12.16 · headless Chromium 158.0.8127.0 at 1366 × 850 · AMD EPYC 9V45 virtual host, about 9.7 GiB visible memory. Runtime and test packages are pinned in the requirements files. OpenBLAS and OpenMP were limited to one thread.

## Results

- Automated regression suite — 47 passed. Run `python -m pytest -q` after installing requirements-dev.txt.
- Synthetic browser workflow — upload, repeated replacement, four Plotly subplots and six summary values rendered. Clear Run emptied the cache and a fresh dashboard request redirected to Upload.
- Restart — stopped run.py with an active synthetic course using SIGINT, restarted with the same temporary root and reused the client session. Dashboard, report and export redirected to Upload. No prior SQLite run remained.
- Supplied Windows screenshots show Chrome and Edge passing the synthetic browser checks. These were earlier checks. Safari and Windows Firefox were not verified. Linux timings do not establish Windows performance.
- Print — the included three-page sample uses synthetic data. Disable browser headers and footers and enable background graphics when saving a PDF.

## Synthetic performance test

One course, 20 ordered events per student, 12 module labels, four fixed event intervals. The full workload has 9,500 transitions. Times in seconds. Pipeline includes ingestion through SQLite writes. Dashboard includes navigation through four rendered chart subplots and six summary values followed by two animation frames. A single browser session allows asset caching.

| Students | Events | Trial | Pipeline | Dashboard |
| ---: | ---: | --- | ---: | ---: |
| 500 | 10000 | 1 | 0.326 | 2.467 |
| 500 | 10000 | 2 | 0.143 | 0.982 |
| 500 | 10000 | 3 | 0.386 | 1.454 |
| 500 | 10000 | 4 | 0.219 | 1.299 |
| 500 | 10000 | 5 | 0.460 | 1.461 |
| 500 | 10000 | Median | 0.326 | 1.461 |
| 500 | 10000 | Maximum | 0.460 | 2.467 |
| 50 | 1000 | 1 | 0.056 | 1.537 |
| 100 | 2000 | 1 | 0.059 | 1.747 |

Both full-workload medians meet the design targets of 5 s for processing and 3 s for the dashboard. The separate Moodle case study in the README uses different data.

## Optional reproduction

From the extracted project root with the development environment active, run the commands below. Playwright is only needed for the browser benchmark. The script uses a temporary run directory and local server, then checks Clear Run and application reinitialization. Each output row gives students, pipeline seconds and dashboard seconds. Browser versions and available resources can affect timings.

```sh
python -m pip install playwright
python -m playwright install chromium
python scripts/benchmark.py
```

For a manual restart check, upload data/sample/course-demo.csv, stop the server without clearing, relaunch start.cmd and request /dashboard in the same browser. Expect /upload with no previous analysis. Downloaded files remain on disk.
