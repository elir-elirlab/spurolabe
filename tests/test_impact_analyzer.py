"""Tests for `spurolabe.model.impact_analyzer`, `spurolabe impact` CLI, and TS parity."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.model import (
    IMPACT_SCHEMA_VERSION,
    ImpactAnalysisError,
    analyze_git_impact,
    analyze_whatif_impact,
    compute_semantic_diff,
    format_impact_summary,
    format_impact_tests_only,
    resolve_whatif_targets,
    validate_ir,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"
PARITY_FIXTURE_PATH = (
    REPO_ROOT / "frontend" / "src" / "utils" / "__fixtures__" / "impactParityIr.json"
)

runner = CliRunner()


def _load_parity_ir() -> dict[str, Any]:
    """Load the shared Python/TypeScript golden IR fixture and assert schema validity."""
    ir = json.loads(PARITY_FIXTURE_PATH.read_text(encoding="utf-8"))
    assert validate_ir(ir) == []
    return ir


def _assert_no_snippet_key(payload: Any) -> None:
    """Recursively verify that compact impact JSON never embeds code snippet text."""
    if isinstance(payload, dict):
        assert "snippet" not in payload
        assert "snippet_truncated" not in payload
        for value in payload.values():
            _assert_no_snippet_key(value)
    elif isinstance(payload, list):
        for item in payload:
            _assert_no_snippet_key(item)


def _git(cwd: Path, *args: str) -> None:
    """Execute a git command in a temporary test repository."""
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)


# @req REQ-CLI-0006
def test_impact_parity_with_typescript_engine() -> None:
    """Verify Python impact_analyzer matches impactAnalysis.ts on the shared golden IR fixture."""
    ir = _load_parity_ir()

    git_report = analyze_git_impact(ir)
    assert git_report["schema_version"] == IMPACT_SCHEMA_VERSION
    _assert_no_snippet_key(git_report)

    file_statuses = {entry["path"]: entry["status"] for entry in git_report["changed_files"]}
    assert file_statuses == {
        "src/engine.py": "impl",
        ".spurolabe/model/system.sysml": "model",
        ".spurolabe/docs/decisions/0002-old-sync.md": "decision",
        ".spurolabe/attachments/REQ-PAR-0001/spec.md": "attachment",
        "tests/test_engine.py": "test",
        "scripts/misc.py": "unmapped",
    }
    assert git_report["unmapped_files"] == ["scripts/misc.py"]
    assert [c["id"] for c in git_report["direct_impact"]["components"]] == [
        "ParityApp::sys::engine"
    ]
    direct_funcs = [
        fn["func_id"]
        for comp in git_report["direct_impact"]["components"]
        for fn in comp["functions"]
    ]
    assert direct_funcs == ["FUNC-PAR-0002"]
    assert [
        fn["func_id"]
        for comp in git_report["direct_impact"]["components"]
        for fn in comp["functions"]
        if fn["changed"]
    ] == ["FUNC-PAR-0002"]
    assert [r["req_id"] for r in git_report["direct_impact"]["requirements"] if r["changed"]] == [
        "REQ-PAR-0001",
        "REQ-PAR-0002",
    ]
    assert [tc["test_id"] for tc in git_report["affected_test_cases"] if tc["changed"]] == [
        "tests/test_engine.py::test_process"
    ]
    assert [
        (c["id"], c["direction"], c["connection_label"])
        for c in git_report["indirect_impact"]["components"]
    ] == [
        ("ParityApp::sys::storage", "downstream", "StorePayload"),
        ("ParityApp::sys::gateway", "upstream", "AnalyzeRequest"),
    ]
    assert [
        (f["func_id"], f["direction"], f["edge_kind"], f["item_label"], f["guard"])
        for f in git_report["indirect_impact"]["functions"]
    ] == [
        ("FUNC-PAR-0003", "downstream", "control", None, "valid"),
        ("FUNC-PAR-0001", "upstream", "flow", "JobPayload", None),
    ]
    assert [d["adr_id"] for d in git_report["affected_decisions"]] == ["ADR-0001", "ADR-0002"]
    assert [b["id"] for b in git_report["affected_behaviors"]] == ["ParityApp::EngineLifecycle"]
    assert git_report["affected_test_files"] == ["tests/test_engine.py", "tests/test_publish.py"]

    feat_report = analyze_whatif_impact(ir, targets=["FUNC-PAR-0002"])
    _assert_no_snippet_key(feat_report)
    assert feat_report["counts"]["functions"] == 1
    assert [
        (f["func_id"], f["direction"]) for f in feat_report["indirect_impact"]["functions"]
    ] == [
        ("FUNC-PAR-0003", "downstream"),
        ("FUNC-PAR-0001", "upstream"),
    ]
    assert [d["adr_id"] for d in feat_report["affected_decisions"]] == ["ADR-0001"]
    assert feat_report["affected_test_files"] == ["tests/test_engine.py"]

    group_report = analyze_whatif_impact(ir, targets=["REQ-SYS-0001"])
    assert sorted(
        fn["func_id"]
        for comp in group_report["direct_impact"]["components"]
        for fn in comp["functions"]
    ) == ["FUNC-PAR-0002", "FUNC-PAR-0003"]
    assert [
        (f["func_id"], f["direction"]) for f in group_report["indirect_impact"]["functions"]
    ] == [
        ("FUNC-PAR-0004", "downstream"),
        ("FUNC-PAR-0001", "upstream"),
    ]
    assert group_report["affected_test_files"] == ["tests/test_engine.py", "tests/test_publish.py"]


# @req REQ-CLI-0006
def test_whatif_target_resolution_and_errors(tmp_path: Path) -> None:
    """Verify REQ/FUNC/Component resolution forms, explicit prefixes, and error paths."""
    ir = _load_parity_ir()

    resolved = resolve_whatif_targets(
        ir,
        [
            "REQ-PAR-0001",
            "requirement:REQ-PAR-0001",  # duplicate should be deduped
            "FUNC-PAR-0002",
            "ParityApp::sys::gateway",
            "CoreEngine",
            "resultstore",
            "component:ApiGateway",
        ],
    )
    assert [(t.kind, t.id) for t in resolved] == [
        ("requirement", "REQ-PAR-0001"),
        ("feature", "FUNC-PAR-0002"),
        ("component", "ParityApp::sys::gateway"),
        ("component", "ParityApp::sys::engine"),
        ("component", "ParityApp::sys::storage"),
    ]

    # Combined --target and --file What-If analysis.
    combined = analyze_whatif_impact(
        ir,
        targets=["FUNC-PAR-0001"],
        simulated_files=["src/publish.py", "notes/untracked.txt"],
        workspace_root=tmp_path,
    )
    assert combined["mode"] == "whatif"
    assert combined["unmapped_files"] == ["notes/untracked.txt"]
    assert combined["affected_test_files"] == ["tests/test_publish.py"]
    summary = format_impact_summary(combined)
    assert "Simulated Files (2):" in summary
    assert "tests/test_publish.py" in summary

    # Unknown target fails cleanly.
    with pytest.raises(ImpactAnalysisError, match="not found"):
        resolve_whatif_targets(ir, ["FUNC-NOPE-9999"])

    # Ambiguous component name fails with candidate IDs.
    ambig_ir = copy.deepcopy(ir)
    dup_node = copy.deepcopy(ambig_ir["architecture"]["nodes"][0])
    dup_node["id"] = "ParityApp::sys::gateway_dup"
    dup_node["qname"] = "ParityApp::sys::gateway_dup"
    ambig_ir["architecture"]["nodes"].append(dup_node)
    with pytest.raises(ImpactAnalysisError, match="Ambiguous component target"):
        resolve_whatif_targets(ambig_ir, ["ApiGateway"])

    # Out-of-workspace simulated file is rejected.
    with pytest.raises(ImpactAnalysisError, match="escapes workspace"):
        analyze_whatif_impact(
            ir,
            simulated_files=["../outside.py"],
            workspace_root=tmp_path,
        )


# @req REQ-CLI-0006
def test_fallback_architecture_and_baseline_model_diff_seeds() -> None:
    """Verify virtual component fallback and Git-mode --baseline semantic diff seeding."""
    ir = _load_parity_ir()
    # Empty architecture triggers virtual::<file> fallback grouping.
    fallback_ir = copy.deepcopy(ir)
    fallback_ir["architecture"] = {"nodes": [], "connections": [], "mermaid": None}
    for fn in fallback_ir["functions"]:
        fn["owner_component_id"] = None
    fallback_report = analyze_whatif_impact(fallback_ir, targets=["virtual::src/engine.py"])
    assert [c["id"] for c in fallback_report["direct_impact"]["components"]] == [
        "virtual::src/engine.py"
    ]
    assert fallback_report["affected_test_files"] == ["tests/test_engine.py"]

    # Baseline semantic diff seeds added/modified elements and logs removed ones.
    base_ir = copy.deepcopy(ir)
    curr_ir = copy.deepcopy(ir)
    curr_ir["provenance"]["git_changed_files"] = [".spurolabe/model/system.sysml"]
    curr_ir["requirements"][1]["title"] = "Process Job (updated)"
    curr_ir["requirements"] = [r for r in curr_ir["requirements"] if r["req_id"] != "REQ-PAR-0002"]
    curr_ir["functions"].append(
        {
            "func_id": "FUNC-PAR-0005",
            "qname": "ParityApp::sys::engine::notify",
            "title": "Notify",
            "description": None,
            "review_status": "confirmed",
            "inferred_source": None,
            "kind": "perform action",
            "owner_component_id": "ParityApp::sys::engine",
            "allocated_req_ids": [],
            "impl_links": [],
            "overall_status": "none",
            "location": {
                "file": ".spurolabe/model/system.sysml",
                "line": 28,
                "column": None,
                "end_line": None,
                "end_column": None,
            },
        }
    )
    curr_ir["diff"] = compute_semantic_diff(base_ir, curr_ir)

    diff_report = analyze_git_impact(curr_ir)
    assert diff_report["model_diff_seeds"]["modified_req_ids"] == ["REQ-PAR-0001"]
    assert diff_report["model_diff_seeds"]["removed_req_ids"] == ["REQ-PAR-0002"]
    assert diff_report["model_diff_seeds"]["added_func_ids"] == ["FUNC-PAR-0005"]
    assert diff_report["affected_test_files"] == ["tests/test_engine.py"]
    summary = format_impact_summary(diff_report)
    assert "Model Diff Seeds:" in summary
    assert "Modified requirements: REQ-PAR-0001" in summary
    assert "Removed requirements: REQ-PAR-0002" in summary
    assert "Added functions: FUNC-PAR-0005" in summary


# @req REQ-CLI-0006
def test_cli_impact_with_ir_file_and_live_workspace(tmp_path: Path) -> None:
    """Verify `spurolabe impact` CLI with --ir, --target, --tests-only, --format json, --output."""
    exported_ir = tmp_path / "ir.json"
    export_res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(exported_ir),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert export_res.exit_code == 0, export_res.output

    # Fast --ir What-If JSON output.
    json_out = tmp_path / "impact.json"
    json_res = runner.invoke(
        app,
        [
            "impact",
            "--ir",
            str(exported_ir),
            "--target",
            "REQ-SYS-0001",
            "--format",
            "json",
            "--output",
            str(json_out),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert json_res.exit_code == 0, json_res.output
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["schema_version"] == IMPACT_SCHEMA_VERSION
    assert payload["source"]["ir_source"] == "file"
    assert payload["mode"] == "whatif"
    assert payload["counts"]["test_files"] >= 1
    _assert_no_snippet_key(payload)

    # --tests-only emits strictly one test file per line with no extra blank lines.
    tests_res = runner.invoke(
        app,
        [
            "impact",
            "--ir",
            str(exported_ir),
            "--target",
            "REQ-SYS-0001",
            "--tests-only",
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert tests_res.exit_code == 0, tests_res.output
    lines = tests_res.output.splitlines()
    assert lines == payload["affected_test_files"]
    assert all(line.strip() == line and line for line in lines)

    # Live run (without --ir) works end-to-end.
    live_res = runner.invoke(
        app,
        [
            "impact",
            "--target",
            "FUNC-API-0001",
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert live_res.exit_code == 0, live_res.output
    assert "Impact Analysis (mode=whatif, targets=FUNC-API-0001, source=live)" in live_res.output
    assert "FUNC-API-0001" in live_res.output

    # Format helper for empty test list returns empty string.
    empty_report = analyze_whatif_impact(_load_parity_ir(), simulated_files=["only/unmapped.py"])
    assert format_impact_tests_only(empty_report) == ""


# @req REQ-CLI-0006
def test_cli_impact_git_mode_clean_dirty_and_baseline(tmp_path: Path) -> None:
    """Verify Git mode covers clean state, dirty file, --git-base, and --baseline."""
    ir = _load_parity_ir()
    clean_ir = copy.deepcopy(ir)
    clean_ir["provenance"]["git_changed_files"] = []
    clean_ir_path = tmp_path / "clean_ir.json"
    clean_ir_path.write_text(json.dumps(clean_ir), encoding="utf-8")

    # Clean Git state prints hint and exits 0.
    clean_res = runner.invoke(app, ["impact", "--ir", str(clean_ir_path)])
    assert clean_res.exit_code == 0, clean_res.output
    assert "No changed files detected." in clean_res.output

    clean_tests_res = runner.invoke(app, ["impact", "--ir", str(clean_ir_path), "--tests-only"])
    assert clean_tests_res.exit_code == 0, clean_tests_res.output
    assert clean_tests_res.output == ""

    # --ir + --baseline works for Git-mode model diff seeding.
    curr_ir = copy.deepcopy(clean_ir)
    curr_ir["requirements"][1]["title"] = "Process Job v2"
    curr_ir_path = tmp_path / "curr_ir.json"
    curr_ir_path.write_text(json.dumps(curr_ir), encoding="utf-8")

    baseline_res = runner.invoke(
        app,
        [
            "impact",
            "--ir",
            str(curr_ir_path),
            "--baseline",
            str(clean_ir_path),
            "--format",
            "json",
        ],
    )
    assert baseline_res.exit_code == 0, baseline_res.output
    baseline_payload = json.loads(baseline_res.output)
    assert baseline_payload["source"]["baseline_used"] is True
    assert baseline_payload["model_diff_seeds"]["modified_req_ids"] == ["REQ-PAR-0001"]
    assert baseline_payload["affected_test_files"] == ["tests/test_engine.py"]

    # Mutually exclusive CLI flags fail cleanly with exit code 1.
    for bad_args in (
        ["impact", "--target", "FUNC-PAR-0001", "--git-base", "main"],
        ["impact", "--file", "src/a.py", "--baseline", str(clean_ir_path)],
        ["impact", "--ir", str(clean_ir_path), "--git-base", "main"],
        ["impact", "--ir", str(clean_ir_path), "--junit", "*.xml"],
        ["impact", "--tests-only", "--format", "json"],
    ):
        res = runner.invoke(app, bad_args)
        assert res.exit_code == 1, f"Expected exit 1 for {bad_args}, got {res.output}"
        assert "Error:" in res.output

    # Real temporary git repo smoke check with dirty working tree & --git-base.
    repo = tmp_path / "git_ws"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    (repo / "README.md").write_text("init\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial")
    init_res = runner.invoke(app, ["init", "--target", "none", "--workspace", str(repo)])
    assert init_res.exit_code == 0, init_res.output
    dirty_res = runner.invoke(
        app, ["impact", "--git-base", "main", "--format", "json", "--workspace", str(repo)]
    )
    assert dirty_res.exit_code == 0, dirty_res.output
    dirty_payload = json.loads(dirty_res.output)
    assert dirty_payload["mode"] == "git"
    assert dirty_payload["source"]["git_base_ref"] == "main"
    assert ".spurolabe/model/system.sysml" in [c["path"] for c in dirty_payload["changed_files"]]
