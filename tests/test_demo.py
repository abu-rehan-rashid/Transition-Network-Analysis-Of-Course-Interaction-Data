from pathlib import Path
from app import create_app

ROOT = Path(__file__).resolve().parents[1]


def test_demo_end_to_end(tmp_path):
    app = create_app({"TESTING": True, "TEMP_RUNS_ROOT": tmp_path})
    client = app.test_client()
    with (ROOT / "data/sample/course-demo.csv").open("rb") as demo:
        response = client.post("/upload", data={"dataset": (demo, "demo.csv")}, follow_redirects=True)
    assert response.status_code == 200
    result, = app.extensions["run_cache"].values()
    assert len(result.cleaned.student_ids) == 18
    assert result.metrics.total_transition_weight == 720
    assert len(set(result.clustering.cluster_assignments.values())) == 3
    assert client.get("/report").status_code == 200
    assert client.get("/export/table/all/xlsx").data.startswith(b"PK")
    client.post("/clear")
    assert not app.extensions["run_cache"]


def test_share_list():
    names = (ROOT / "scripts/share-files.txt").read_text().splitlines()
    assert len(names) == len(set(names))
    assert all((ROOT / name).is_file() for name in names)
    assert [name for name in names if name.startswith("data/")] == ["data/sample/course-demo.csv"]
    assert not any(name.startswith((".venv/", "docs/private/", "temp_runs/", "exports/"))
                   or name.endswith((".sqlite", ".xlsx", ".docx", ".env")) for name in names)
