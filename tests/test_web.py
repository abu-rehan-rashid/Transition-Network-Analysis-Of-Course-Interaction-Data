"""Exercise the documented workflow through the Flask routes."""
import csv
import io

import openpyxl
import pytest

from app import create_app
from app.services.export_service import EXPORT_FIGURES, EXPORT_TABLES


@pytest.fixture
def site(tmp_path):
    return create_app({"TESTING": True, "TEMP_RUNS_ROOT": tmp_path})


HEADER = "user_id,activity_name,timestamp,student_name\n"
ROWS = HEADER + "".join(
    f"private-{i},{activity},2025-01-01T00:0{j}:00Z,PrivateName\n"
    for i, seq in enumerate([["Lecture", "Quiz", "Lecture"], ["Lecture", "Quiz"], ["Reading"]])
    for j, activity in enumerate(seq)
)


def upload(client, content=ROWS, suffix="csv"):
    if isinstance(content, str):
        content = content.encode()
    return client.post("/upload", data={"dataset": (io.BytesIO(content), "private-1." + suffix)})


def test_workflow(site):
    client = site.test_client()
    preview = upload(client)
    assert preview.status_code == 200
    result, = site.extensions["run_cache"].values()
    assert not result.validation.validated_rows
    for path in ["/", "/dashboard", "/report", "/export"]:
        response = client.get(path)
        assert response.status_code == 200
        assert b"private-" not in response.data and b"PrivateName" not in response.data
        assert b"silhouette" not in response.data.lower()
    for key, *_ in EXPORT_TABLES:
        base = "/export/table/" + key
        table = client.get(base + "/csv")
        assert table.status_code == 200 and b"private-" not in table.data
        rows = list(csv.reader(io.StringIO(table.data.decode("utf-8-sig"))))
        book = openpyxl.load_workbook(io.BytesIO(client.get(base + "/xlsx").data))
        assert len(rows) == book.active.max_row
        if key == "transition_matrix":
            assert rows[1] == ["lecture", "0", "2", "0"]
            assert book.active["C2"].value == 2
    combined = client.get("/export/table/all/xlsx")
    assert openpyxl.load_workbook(io.BytesIO(combined.data)).sheetnames == [t[0] for t in EXPORT_TABLES]
    for key, *_ in EXPORT_FIGURES:
        html = client.get("/export/figure/" + key)
        assert html.status_code == 200 and b"Plotly.newPlot" in html.data
        assert b'<script src="https://' not in html.data
    assert client.get("/export/table/missing/csv").status_code == 404
    assert client.get("/export/table/transitions/pdf").status_code == 400


def test_singleton_and_isolation(site):
    a, b = site.test_client(), site.test_client()
    assert upload(a, HEADER + "A,Quiz,2025-01-01T00:00Z,Name\n").status_code == 200
    assert b"No Valid Transitions" in a.get("/dashboard").data
    assert a.get("/report").status_code == 200
    assert a.get("/export/figure/cluster_distribution").status_code == 400
    assert b.get("/dashboard").status_code == 302
    upload(b)
    upload(a)
    store = site.extensions["run_store"]
    assert len(store.list_runs()) == 2
    a.post("/clear")
    assert len(store.list_runs()) == 1
    assert a.get("/export").status_code == 302
    assert b.get("/export").status_code == 200
    b.post("/clear")
    assert not store.list_runs()


@pytest.mark.parametrize("content,ext", [(b"", "csv"), (b"broken", "xlsx"), (ROWS, "txt"),
    (b"\xff", "csv"), (HEADER, "csv"), ('"unclosed', "csv"), ("x,y\n1,2", "csv")])
def test_invalid(site, content, ext):
    client = site.test_client()
    assert upload(client, content, ext).status_code == 400
    assert not site.extensions["run_cache"]


def test_spreadsheet_round_trip(site):
    client = site.test_client()
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["user_id", "activity_name", "timestamp", "log_id"])
    sheet.append(["002", "Lecture", "2025-03-01T11:00Z", "9223372036854775807"])
    buffer = io.BytesIO()
    book.save(buffer)
    assert upload(client, buffer.getvalue(), "xlsx").status_code == 200
    download = client.get("/export/table/cleaned_logs/xlsx")
    row = openpyxl.load_workbook(io.BytesIO(download.data)).active
    assert row["A2"].value == "9223372036854775807"
    assert row["B2"].value == "S000001"


def test_literal_matrix_headers(site):
    client = site.test_client()
    assert upload(client, ROWS.replace("Lecture", "=1+2")).status_code == 200
    path = "/export/table/transition_matrix/"
    assert b"'=1+2" in client.get(path + "csv").data
    sheet = openpyxl.load_workbook(io.BytesIO(client.get(path + "xlsx").data)).active
    assert sheet["B1"].value == "=1+2" and sheet["B1"].data_type == "s"


def test_bad_replacement_preserves_usable_run(site):
    client = site.test_client()
    upload(client)
    assert upload(client, "a,b\n1,2").status_code == 400
    assert client.get("/dashboard").status_code == 200
    assert len(site.extensions["run_store"].list_runs()) == 1


def test_upload_limits(site):
    client = site.test_client()
    assert client.post("/upload").status_code == 400
    site.config["MAX_CONTENT_LENGTH"] = 10
    assert upload(client).status_code == 413


def test_single_course_benchmark_labels(site):
    client = site.test_client()
    content = HEADER + "".join(
        f"u{i},Quiz,2025-01-01T00:{minute:02}:00Z,PrivateName\n"
        for i in (1, 10, 40) for minute in (0, i)
    )
    assert upload(client, content).status_code == 200
    result, = site.extensions["run_cache"].values()
    assert result.clustering.available
    for summary in result.clustering.cluster_summaries:
        assert summary.behavior_label == f"Cluster {summary.cluster_id} (mean 2.0 events)"


@pytest.mark.parametrize("stamp", ["2024-03-01T12:00+01:75", "0001-01-01T00:00+01:00"])
def test_unrepresentable_utc(site, stamp):
    assert upload(site.test_client(), HEADER + f"a,quiz,{stamp},x").status_code == 400


def test_graph_limit_preserves_complete_matrix(site):
    from app.services.visualization_service import build_network_figure

    client = site.test_client()
    activities = ["a0"] + [f"a{i}" for i in range(45)]
    data = HEADER + "".join(
        f"abc,{name},2025-01-01T00:{i:02}:00Z,PrivateName\n"
        for i, name in enumerate(activities)
    )
    assert upload(client, data).status_code == 200
    result, = site.extensions["run_cache"].values()
    fig, limited, shown, total = build_network_figure(result.network, result.metrics, edge_limit=40)
    assert limited and shown == len(fig.layout.annotations) == 40 and total == 45
    assert result.network.transition_matrix.to_numpy().sum() == 45
    assert result.metrics.self_loop_total_weight == 1
    assert b"Display Simplified" in client.get("/dashboard").data
    assert b"top 40 of 45" in client.get("/report").data
    assert client.get("/assets/plotly.js").status_code == 200


def test_dashboard_after_cleanup(site):
    client = site.test_client()
    upload(client)
    site.extensions["run_store"].cleanup_all_runs()
    for path in ["/dashboard", "/report", "/export/table/all/xlsx", "/export/figure/network_graph"]:
        assert client.get(path).status_code == 302
    assert not site.extensions["run_cache"]


def test_overview_layout_preserves_all_nodes_and_weights(site):
    from app.services.visualization_service import build_network_figure

    client = site.test_client()
    data = HEADER + "".join(
        f"student,activity {i},2025-01-01T00:{i:02}:00Z,Name\n" for i in range(18)
    )
    assert upload(client, data).status_code == 200
    result, = site.extensions["run_cache"].values()
    fig, limited, shown, total = build_network_figure(result.network, result.metrics, edge_limit=12)
    nodes = [trace for trace in fig.data if trace.name in ("Linked activity", "Links outside top edges")]
    assert limited and (shown, total) == (12, 17)
    assert len({xy for trace in nodes for xy in zip(trace.x, trace.y)}) == 18
    assert result.network.transition_matrix.to_numpy().sum() == 17


def test_workbook_navigation_and_numeric_cells(site):
    client = site.test_client()
    assert upload(client).status_code == 200
    workbook = openpyxl.load_workbook(io.BytesIO(client.get("/export/table/all/xlsx").data))
    for sheet in workbook:
        assert sheet.freeze_panes == "B2"
        assert sheet.auto_filter.ref == sheet.dimensions
        assert sheet["A1"].font.bold
    assert workbook["transition_matrix"]["C2"].data_type == "n"


@pytest.mark.parametrize("usable", [False, True])
def test_exclusion_reasons_beyond_preview_limit(site, usable):
    content = HEADER + "person-secret,quiz,invalid,HiddenName\n" * 501
    if usable:
        content += "student,quiz,2025-01-01T00:00:00Z,HiddenName\n"
    response = site.test_client().post("/upload", data={
        "dataset": (io.BytesIO(content.encode()), "test.csv")
    })
    assert response.status_code == (200 if usable else 400)
    text = response.get_data(as_text=True)
    assert "person-secret" not in text and "HiddenName" not in text
    rows = text.split('id="exclusion-data">')[1].split('</script>')[0].splitlines()
    assert rows == ["source_row,reason"] + [f"{i},invalid_timestamp" for i in range(2, 503)]


def test_large_upload_buffer_is_memory_only_and_closed(site):
    from flask import request
    from app.controllers.validation_controller import read_uploaded_dataset
    content = (ROWS + "x,quiz,2025-01-01T01:00:00Z,PrivateName\n" * 16000).encode()
    assert len(content) > 512000
    with site.test_request_context("/upload", method="POST", data={
        "dataset": (io.BytesIO(content), "logs.csv")
    }):
        uploaded = request.files["dataset"]
        assert isinstance(uploaded.stream, io.BytesIO)
        read_uploaded_dataset(uploaded, max_bytes=len(content))
        assert uploaded.stream.closed


def test_private_responses_and_public_assets(site):
    client = site.test_client()
    preview = upload(client)
    assert preview.cache_control.no_store
    assert b"TNA &middot;" in preview.data
    for path in ("/upload", "/dashboard", "/report", "/export",
                 "/export/table/all/xlsx", "/export/table/transition_matrix/csv",
                 "/export/figure/" + EXPORT_FIGURES[0][0]):
        response = client.get(path)
        assert response.status_code == 200
        assert response.cache_control.no_store and response.cache_control.private
    assert client.get("/assets/plotly.js").cache_control.public


@pytest.mark.parametrize("action", ["clear", "restart"])
def test_old_session_cannot_retrieve_results(site, action):
    client = site.test_client()
    assert upload(client).status_code == 200
    key = site.config["SESSION_COOKIE_NAME"]
    cookie = client.get_cookie(key).value
    store = site.extensions["run_store"]
    assert len(store.list_runs()) == 1
    if action == "clear":
        client.post("/clear")
    else:
        site = create_app({"TESTING": True, "TEMP_RUNS_ROOT": site.config["TEMP_RUNS_ROOT"]})
    assert not store.list_runs()
    assert not site.extensions["run_cache"]
    replay = site.test_client()
    replay.set_cookie(key, cookie)
    for path in ("/dashboard", "/report", "/export", "/export/table/all/xlsx",
                 "/export/table/transition_matrix/csv", "/export/figure/" + EXPORT_FIGURES[0][0]):
        response = replay.get(path)
        assert response.status_code == 302 and response.location == "/upload"


@pytest.mark.parametrize("content, status", [(ROWS, 200), (HEADER, 400)])
def test_release_upload_rows_and_header_metadata(site, monkeypatch, content, status):
    from app.controllers import upload_controller

    execute = upload_controller.execute_from_raw

    def check(raw, **kwargs):
        result = execute(raw, **kwargs)
        assert not raw.rows
        assert not result.validation.raw_headers
        assert not result.validation.ignored_columns
        return result

    monkeypatch.setattr(upload_controller, "execute_from_raw", check)
    assert upload(site.test_client(), content, "csv").status_code == status


def test_network_labels_and_directed_arrows(site):
    from app.services.visualization_service import build_network_figure, figure_to_standalone_html

    client = site.test_client()
    data = HEADER + "".join(
        f"student,activity {min(i, 11)},2025-01-01T00:{i:02}:00Z,Name\n" for i in range(13)
    )
    assert upload(client, data).status_code == 200
    result, = site.extensions["run_cache"].values()
    fig, limited, shown, total = build_network_figure(result.network, result.metrics)
    assert not limited and shown == total == 12
    labels = next(t for t in fig.data if t.name == "Activity labels")
    assert set(labels.text) == {f"activity {i}" for i in range(12)}
    assert labels.textfont.size >= 18
    assert len(fig.layout.annotations) == shown
    assert all(a.arrowhead and a.arrowwidth >= 3 for a in fig.layout.annotations)
    assert len({a.arrowcolor for a in fig.layout.annotations}) == 2
    assert "min-width:1200px" in figure_to_standalone_html(fig)


def test_filtered_rows_leave_room_for_three_line_labels():
    from app.services.visualization_service import _compute_layout

    ring = [f"linked {i}" for i in range(17)]
    others = [f"workshop submission reassessed {i}" for i in range(38)]
    pos = _compute_layout(ring + others, [(ring[0], n, 1) for n in ring[1:]])
    rows = sorted({pos[n][1] for n in others})
    assert len(rows) == 7
    assert min(b - a for a, b in zip(rows, rows[1:])) * 78 >= 105


def test_print_guide_uses_current_run(site):
    client = site.test_client()
    data = HEADER + "".join(
        f"student,reading,2025-01-01T00:0{i}:00Z,Name\n" for i in range(3)
    )
    assert upload(client, data).status_code == 200
    report = client.get("/report").data
    assert b"Save as PDF" in report
    assert b"2 (100.0%) repeated that activity" in report
