# Transition Network Analysis of Course Interaction Data · TNA 6.5

Explore how students move between course activities. Upload a single course log, inspect the most common paths, compare three descriptive activity groups, and export the results as tables, offline charts or a printable report.

[Validation results](docs/Acceptance.md) · [Example PDF report](docs/Demo-Report.pdf)

## Moodle case study

Which activities do students visit in succession? The pipeline retained 180,331 of 182,114 input events across 147 student IDs. It counted 180,184 transitions across 55 activities and 499 distinct directed pairs. An independent recount matched all 3,025 matrix cells. The three exploratory groups had a silhouette score of 0.2712, suggesting limited separation. These results describe one dataset. See the source and limitations below.

[Architecture and checks](docs/Architecture.md) · [Synthetic course log](data/sample/course-demo.csv) · [License](LICENSE)

![Dashboard generated from the included synthetic course](docs/Demo.png)

## Run on Windows

Extract the entire archive to a writable permanent location. Use 64-bit Python 3.14 with the Windows Python launcher, or Python 3.12–3.14 on PATH. Internet access is required for the first dependency installation.

1. Double-click **start.cmd**. On first launch it calls setup.cmd to create a local .venv and install the runtime dependencies. Later launches reuse that environment.
2. Keep the console open. If the browser does not open, visit [the local upload page](http://127.0.0.1:5055/upload).
3. Select **data/sample/course-demo.csv** and choose **Upload & Analyze**. The synthetic demo has 18 students, 738 events, 14 activities, 20 edges and 720 transitions. Try highlighting “course viewed” and hovering over matrix cells.
4. Save any exports, choose **Clear Run**, then press Ctrl+C in the console. A new launch starts with an empty upload page.

If port 5055 is occupied, stop the previous TNA server before starting another. For an interrupted installation run setup.cmd again. After relocating the project, recreate its local .venv. Never transfer a virtual environment between machines.

## Share a demo

Double-click **share.cmd** after setup. Review the timestamped ZIP in **exports** and send only that archive. The packager uses a fixed list of source files, tests, instructions and synthetic examples. Keep the sample file synthetic. Real logs, previous exports, local environments, databases and private academic documents are excluded. The recipient can run start.cmd after extraction with Python installed. The local browser address works only on the host machine.

## Developer setup

From the project root on Windows, run the following PowerShell commands after setup.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe run.py --no-browser
~~~

On Linux or macOS, create a virtual environment with Python 3.12, install dependencies and run the same application.

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python run.py
~~~

The local development server is for authorized use on one machine. Configuration defaults live in config.py. See .env.example for optional process settings.

## Input and interpretation

Use UTF-8 CSV or the first worksheet in an XLSX file. The following synthetic example matches the worked SDD case.

```csv
user_id,activity_name,timestamp
A,Lecture,2026-01-01T09:00:00Z
A,Quiz,2026-01-01T09:10:00Z
A,Lecture,2026-01-01T09:20:00Z
B,Lecture,2026-01-01T09:00:00Z
B,Quiz,2026-01-01T09:30:00Z
C,Reading,2026-01-01T10:00:00Z
```

Expect two Lecture → Quiz transitions, one Quiz → Lecture transition and an isolated Reading node. Input is case-folded. Store identifiers as text to preserve leading zeros. Use ISO date-times or Excel datetimes. Naive values use UTC. Optional course_id must identify one course when populated. Without that column the uploader must verify scope.

Supply an integer log_id to distinguish repeated events. Without it, identical normalized student, time and activity tuples collapse to the first occurrence. Timestamp ties follow file order. Sessions split at gaps exceeding 30 minutes, but adjacent events across sessions still count. The overview shows at most 40 edges by default. Tables and heatmap retain the full network. The lower rows of larger diagrams can include nodes whose incident edges were omitted from the view.

Eight standardized features feed K-Means (K=3, seed 42, 10 initializations). Cluster IDs are arbitrary. Group descriptions reflect observed activity only. Insufficient distinct profiles leave clustering unavailable without suppressing valid network results.

## Files and privacy

- app/controllers handles uploads, dashboard, report and downloads.
- app/services handles validation, pseudonymization, sequencing, network metrics, clustering, plots and exports.
- app/data manages per-run temporary SQLite storage. config.py contains operational limits.
- tests includes worked examples, edge cases and Flask integration tests.

Use authorized course data only. Keep personal information out of activity labels and event IDs, which appear in outputs. Pseudonymization does not guarantee anonymity. Closing a tab may leave a run until server shutdown or restart. Keep local datasets, downloads and temporary databases outside version control.

## Reproduce the Moodle evaluation

The source ZIP excludes real logs. Copy your existing data/processed folder here, or use the original dataset-anon.csv and moodle_activity_mapping_EN.json in data/raw and run the first command below. If you already have the canonical CSV, run only the second command.

```powershell
.\.venv\Scripts\python.exe scripts/prepare_dataset.py --raw-dir data/raw
.\.venv\Scripts\python.exe scripts/evaluate_phase3_real.py
```

The evaluation writes aggregate results to temp_runs/phase3_real_metrics.json. To try the web workflow, upload data/processed/uca_moodle_canonical.csv.

Source per supplied conversion manifest: Caballero-Hernández et al. (2026), Universidad de Cádiz, *Moodle Event Logs for Reproducing LLM-Assisted Educational Process Mining Experiments*, https://doi.org/10.5281/zenodo.21410580 (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). Conversion maps event labels, disambiguates Page viewed and Feedback activity viewed and converts Unix seconds to UTC. The supplied export lacks course and role fields. Membership of a possible performance-selected subset is unresolved. Do not generalize to an entire course or use clusters to infer academic performance.
