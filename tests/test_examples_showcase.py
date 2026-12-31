"""Regression tests ensuring the examples/task_app showcase covers all Spurolabe features."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import load_config
from spurolabe.dashboard import create_app
from spurolabe.model import (
    CommentCodeScanner,
    count_inferred_elements,
    load_baseline_ir,
    validate_ir,
)
from spurolabe.service import AnalysisOptions, run_analysis
from spurolabe.workspace_sync import inspect_workspace_sync

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_ROOT = REPO_ROOT / "examples" / "task_app"
BASELINE_PATH = EXAMPLE_ROOT / "baseline.json"

EXTERNAL_SCRIPT_RE = re.compile(r"<script\b[^>]*\bsrc\s*=", re.IGNORECASE)
EXTERNAL_STYLESHEET_RE = re.compile(
    r"<link\b[^>]*\brel\s*=\s*[\"']?stylesheet[\"']?[^>]*\bhref\s*=",
    re.IGNORECASE,
)

runner = CliRunner()


# @req REQ-CLI-0004
# @req REQ-MOD-0005
# @req REQ-MOD-0006
# @req REQ-MOD-0012
# @req REQ-MOD-0013
def test_examples_task_app_is_synced_and_covers_all_features() -> None:
    """Verify examples/task_app is clean and exercises Activity, State, ADR, @attach, INFERRED."""
    sync_report = inspect_workspace_sync(EXAMPLE_ROOT)
    assert sync_report.is_stale is False

    config = load_config(EXAMPLE_ROOT)
    ir = run_analysis(EXAMPLE_ROOT, config).ir
    assert validate_ir(ir) == []

    counts = ir["summary"]["counts"]
    assert counts["leaf_requirements_total"] == 9
    assert counts["pass"] == 7
    assert counts["warn"] == 1
    assert counts["fail"] == 0
    assert counts["unlinked"] == 1
    assert counts["orphan_code_links"] == 0
    assert counts["structural_errors"] == 0
    assert ir["diagnostics"] == []

    reqs = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs["REQ-API-0002"]["model_check_status"] == "holds"
    assert reqs["REQ-API-0003"]["overall_status"] == "warn"
    assert reqs["REQ-API-0003"]["warning_reasons"] == ["W3_PARTIAL_SKIP"]
    assert reqs["REQ-UI-0002"]["overall_status"] == "unlinked"

    # Activity Flows (Ext-A)
    activities = {act["name"]: act for act in ir["activities"]}
    assert set(activities) == {"CreateAndNotifyTaskFlow", "CompleteAndArchiveTaskFlow"}
    create_flow = activities["CreateAndNotifyTaskFlow"]
    create_kinds = {n["node_kind"] for n in create_flow["nodes"]}
    assert {"start", "decision", "merge", "fork", "join", "action", "end"} <= create_kinds
    flow_edges = [e for e in create_flow["edges"] if e["edge_kind"] == "flow"]
    assert len(flow_edges) == 2
    assert {e["item_label"] for e in flow_edges} == {"TaskPayload", "ReminderEvent"}
    assert activities["CompleteAndArchiveTaskFlow"]["review_status"] == "inferred"

    # State Machine owned by taskApi
    assert len(ir["behaviors"]) == 1
    beh = ir["behaviors"][0]
    assert beh["id"] == "TaskApp::TaskLifecycle"
    assert beh["owner_component_id"] == "TaskApp::taskApp::taskApi"
    assert len(beh["states"]) == 5
    assert len(beh["transitions"]) == 5

    # ADRs (accepted + superseded history)
    decisions = {d["adr_id"]: d for d in ir["decisions"]}
    assert set(decisions) == {"ADR-0001", "ADR-0002", "ADR-0003"}
    assert decisions["ADR-0001"]["status"] == "accepted"
    assert decisions["ADR-0002"]["status"] == "accepted"
    assert decisions["ADR-0003"]["status"] == "superseded"
    assert decisions["ADR-0003"]["superseded_by"] == "ADR-0002"

    # Requirement attachments (@attach)
    api_atts = {a["kind"]: a for a in reqs["REQ-API-0001"]["attachments"]}
    assert set(api_atts) == {"markdown", "json"}
    assert all(a["exists"] is True for a in api_atts.values())
    ui_atts = reqs["REQ-UI-0001"]["attachments"]
    assert len(ui_atts) == 1 and ui_atts[0]["kind"] == "image" and ui_atts[0]["exists"] is True
    for req_id in ("REQ-NTF-0001", "REQ-UI-0003"):
        atts = reqs[req_id]["attachments"]
        assert len(atts) == 1
        assert atts[0]["path"] == ".spurolabe/attachments/shared/reminder-policy.md"
        assert atts[0]["exists"] is True

    # [INFERRED] draft review counts
    assert count_inferred_elements(ir) == {
        "requirements": 2,
        "functions": 1,
        "components": 0,
        "use_cases": 0,
        "total": 3,
    }

    # Actors & UseCases
    assert {a["name"] for a in ir["actors"]} == {"TeamMember", "ReminderScheduler"}
    assert {u["uc_id"] for u in ir["use_cases"]} == {"UC-TSK-0001", "UC-TSK-0002"}


# @req REQ-CLI-0002
# @req REQ-MOD-0004
def test_examples_task_app_cli_baseline_and_html_export(tmp_path: Path) -> None:
    """Verify check, --strict, --baseline diff, and standalone HTML export on the showcase."""
    baseline = load_baseline_ir(BASELINE_PATH)
    assert baseline["workspace_root"] == "/workspace/examples/task_app"
    assert validate_ir(baseline) == []

    default_res = runner.invoke(app, ["check", "--workspace", str(EXAMPLE_ROOT)])
    assert default_res.exit_code == 0, default_res.output
    assert "Workspace out of sync" not in default_res.output
    assert "Note: 1 unlinked leaf requirement(s) remaining" in default_res.output
    assert (
        "Note: 3 AI-inferred item(s) awaiting human review (reqs=2, features=1, components=0)."
        in default_res.output
    )

    strict_res = runner.invoke(app, ["check", "--strict", "--workspace", str(EXAMPLE_ROOT)])
    assert strict_res.exit_code == 1, strict_res.output
    assert "--strict" in strict_res.output

    baseline_res = runner.invoke(
        app,
        ["check", "--baseline", str(BASELINE_PATH), "--workspace", str(EXAMPLE_ROOT)],
    )
    assert baseline_res.exit_code == 0, baseline_res.output
    assert "Requirements: +1 / -0 / ~2 modified" in baseline_res.output
    assert "Improvement: REQ-STR-0002 (unlinked -> pass)" in baseline_res.output
    assert "Structure: nodes +1/-0, connections +1/-0" in baseline_res.output

    html_out = tmp_path / "showcase.html"
    export_res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "html",
            "--baseline",
            str(BASELINE_PATH),
            "--output",
            str(html_out),
            "--workspace",
            str(EXAMPLE_ROOT),
        ],
    )
    assert export_res.exit_code == 0, export_res.output
    html = html_out.read_text(encoding="utf-8")
    assert "CreateAndNotifyTaskFlow" in html
    assert "TaskLifecycle" in html
    assert "ADR-0002" in html
    assert "REQ-NTF-0001" in html
    assert not EXTERNAL_SCRIPT_RE.search(html)
    assert not EXTERNAL_STYLESHEET_RE.search(html)


# @req REQ-MOD-0006
# @req REQ-API-0001
def test_examples_task_app_attachment_previews_via_api() -> None:
    """Verify GET /api/attachments serves all showcase attachments cleanly with nosniff."""
    config = load_config(EXAMPLE_ROOT)
    client = TestClient(create_app(EXAMPLE_ROOT, config))

    expected_kinds = [
        (".spurolabe/attachments/REQ-API-0001/task-api-spec.md", "markdown"),
        (".spurolabe/attachments/REQ-API-0001/task-payload-sample.json", "json"),
        (".spurolabe/attachments/shared/reminder-policy.md", "markdown"),
    ]
    for rel_path, expected_kind in expected_kinds:
        res = client.get("/api/attachments", params={"path": rel_path})
        assert res.status_code == 200, res.text
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.json()["kind"] == expected_kind

    img_res = client.get(
        "/api/attachments",
        params={"path": ".spurolabe/attachments/REQ-UI-0001/board-wireframe.png"},
    )
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/png"
    assert img_res.headers.get("x-content-type-options") == "nosniff"
    assert img_res.content.startswith(b"\x89PNG\r\n\x1a\n")


# @req REQ-API-0001
# @req REQ-MOD-0004
def test_examples_task_app_dashboard_api_accepts_cwd_relative_baseline(monkeypatch) -> None:
    """GET /api/ir resolves CWD-relative --baseline alongside --workspace cleanly."""
    monkeypatch.chdir(REPO_ROOT)
    config = load_config(EXAMPLE_ROOT)
    client = TestClient(
        create_app(
            EXAMPLE_ROOT,
            config,
            AnalysisOptions(baseline_path=Path("examples/task_app/baseline.json")),
        )
    )
    res = client.get("/api/ir")
    assert res.status_code == 200, res.text
    ir = res.json()
    assert validate_ir(ir) == []
    assert ir["diff"] is not None
    assert "REQ-NTF-0001" in ir["diff"]["requirements"]["added"]


# @req REQ-MOD-0002
def test_root_dogfooding_config_excludes_examples_directory() -> None:
    """Root dogfooding scan must ignore examples/ even with repo-wide test_paths globs.

    Glob patterns such as '**/*.test.*' walk from the repository root, so without
    excluding 'examples', files like examples/task_app/tests/web_client.test.tsx
    get picked up and their @req IDs (REQ-UI-0001, REQ-UI-0003) collide with
    Spurolabe's own model requirements.
    """
    # Confirm the colliding example test file exists so this test cannot pass vacuously.
    assert (EXAMPLE_ROOT / "tests" / "web_client.test.tsx").is_file()

    config = load_config(REPO_ROOT)
    assert "examples" in config.exclude

    scan_result = CommentCodeScanner().scan(
        REPO_ROOT,
        src_paths=config.src_paths,
        test_paths=config.test_paths,
        exclude=config.exclude,
        valid_func_ids=set(),
        valid_req_ids={"REQ-UI-0001", "REQ-UI-0003"},
    )

    assert not any(entry["path"].startswith("examples/") for entry in scan_result.scanned_files)
    assert not any(test.file.startswith("examples/") for test in scan_result.scanned_tests)
    assert not any(link["file"].startswith("examples/") for link in scan_result.impl_links)
    assert not any(
        orphan["file"].startswith("examples/") for orphan in scan_result.orphan_code_links
    )
