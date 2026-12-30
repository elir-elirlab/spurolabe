"""Tests for --baseline semantic diff engine and CLI integration."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import load_config
from spurolabe.model import (
    BaselineLoadError,
    apply_baseline_regression_gate,
    compute_semantic_diff,
    format_connection_semantic_key,
    format_transition_semantic_key,
    get_leaf_regressions,
    load_baseline_ir,
    validate_ir,
)
from spurolabe.service import run_analysis

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"
runner = CliRunner()


@pytest.fixture(scope="module")
def task_app_ir() -> dict[str, object]:
    """Produce a real validated Common IR v0.2.0 snapshot from the TaskApp fixture."""
    config = load_config(TASK_APP_ROOT)
    return run_analysis(TASK_APP_ROOT, config).ir


def test_identical_ir_produces_empty_semantic_diff(task_app_ir: dict) -> None:
    """Identical baseline and current IR should yield zero deltas and validate against schema."""
    baseline = copy.deepcopy(task_app_ir)
    current = copy.deepcopy(task_app_ir)
    # Changing generated_at and requirement line numbers alone must not cause diffs.
    current["generated_at"] = "2026-12-10T20:00:00+09:00"
    for req in current["requirements"]:
        req["location"]["line"] += 10

    diff = compute_semantic_diff(baseline, current)
    current["diff"] = diff
    assert validate_ir(current) == []

    assert diff["baseline_generated_at"] == baseline["generated_at"]
    assert diff["summary_delta"] == {
        "leaf_requirements_total": 0,
        "pass": 0,
        "warn": 0,
        "fail": 0,
        "unlinked": 0,
    }
    assert diff["requirements"] == {"added": [], "removed": [], "modified": []}
    assert diff["vv_transitions"] == {"regressions": [], "improvements": []}
    assert diff["functions"] == {"added": [], "removed": []}
    assert diff["test_cases"] == {"added": [], "removed": []}
    assert diff["architecture"] == {
        "added_nodes": [],
        "removed_nodes": [],
        "added_connections": [],
        "removed_connections": [],
    }
    assert diff["behaviors"] == {
        "added_states": [],
        "removed_states": [],
        "added_transitions": [],
        "removed_transitions": [],
    }


def test_requirements_diff_and_vv_transitions(task_app_ir: dict) -> None:
    """Verify added/removed/modified requirements and regression/improvement classification."""
    baseline = copy.deepcopy(task_app_ir)
    current = copy.deepcopy(task_app_ir)

    # Pick concrete existing requirements from TaskApp for realistic status transitions.
    req_by_id = {r["req_id"]: r for r in current["requirements"]}

    # 1. Regression: pass -> fail on REQ-API-0001, plus title/constraints edit.
    r_regress = req_by_id["REQ-API-0001"]
    r_regress["overall_status"] = "fail"
    r_regress["title"] = "Updated Task Creation Title"
    r_regress["constraints"] = list(r_regress["constraints"]) + ["title_len <= 100"]

    # 2. Improvement: unlinked -> pass on REQ-UI-0002, and warn -> pass on REQ-API-0002.
    req_by_id["REQ-UI-0002"]["overall_status"] = "pass"
    req_by_id["REQ-API-0002"]["overall_status"] = "pass"
    req_by_id["REQ-API-0002"]["warning_reasons"] = []

    # 3. Ignore pure ordering shuffle on list fields without actual value changes.
    req_by_id["REQ-UI-0001"]["allocated_functions"] = list(
        reversed(req_by_id["REQ-UI-0001"]["allocated_functions"])
    )

    # 4. Add a new requirement and remove an existing leaf requirement.
    added_req = copy.deepcopy(r_regress)
    added_req["req_id"] = "REQ-NEW-0099"
    added_req["overall_status"] = "unlinked"
    current["requirements"].append(added_req)
    current["requirements"] = [r for r in current["requirements"] if r["req_id"] != "REQ-STR-0001"]

    # Update summary counts to reflect hypothetical change.
    current["summary"]["counts"]["leaf_requirements_total"] += 0
    current["summary"]["counts"]["pass"] += 0
    current["summary"]["counts"]["warn"] -= 1
    current["summary"]["counts"]["fail"] += 1
    current["summary"]["counts"]["unlinked"] += 0

    diff = compute_semantic_diff(baseline, current)
    current["diff"] = diff
    assert validate_ir(current) == []

    assert diff["requirements"]["added"] == ["REQ-NEW-0099"]
    assert diff["requirements"]["removed"] == ["REQ-STR-0001"]

    modified_by_id = {entry["req_id"]: entry for entry in diff["requirements"]["modified"]}
    assert "REQ-UI-0001" not in modified_by_id
    assert modified_by_id["REQ-API-0001"]["changed_fields"] == [
        "title",
        "constraints",
        "overall_status",
    ]
    assert modified_by_id["REQ-API-0001"]["after"]["title"] == "Updated Task Creation Title"

    assert diff["vv_transitions"]["regressions"] == [
        {"req_id": "REQ-API-0001", "from_status": "pass", "to_status": "fail"}
    ]
    assert diff["vv_transitions"]["improvements"] == [
        {"req_id": "REQ-API-0002", "from_status": "warn", "to_status": "pass"},
        {"req_id": "REQ-UI-0002", "from_status": "unlinked", "to_status": "pass"},
    ]
    assert diff["summary_delta"] == {
        "leaf_requirements_total": 0,
        "pass": 0,
        "warn": -1,
        "fail": 1,
        "unlinked": 0,
    }


# @req REQ-MOD-0004
def test_sequential_id_shift_immunity_for_connections_and_transitions(task_app_ir: dict) -> None:
    """Deleting the first connection/transition must not cause false diffs on shifted items."""
    baseline = copy.deepcopy(task_app_ir)
    current = copy.deepcopy(task_app_ir)

    # Sanity check that TaskApp has at least 2 connections; add a second transition for the test.
    base_conns = baseline["architecture"]["connections"]
    assert len(base_conns) >= 2
    removed_conn_key = format_connection_semantic_key(base_conns[0])

    # Remove the first connection and renumber remaining connections starting at conn_0.
    remaining_conns = copy.deepcopy(base_conns[1:])
    for idx, conn in enumerate(remaining_conns):
        conn["id"] = f"conn_{idx}"
    current["architecture"]["connections"] = remaining_conns

    # Prepare two distinct transitions in baseline behavior[0], then delete tr_0 in current.
    base_machine = baseline["behaviors"][0]
    curr_machine = current["behaviors"][0]
    tr_first = copy.deepcopy(base_machine["transitions"][0])
    tr_second = {
        "id": "tr_1",
        "name": "reopen",
        "from_state_id": tr_first["to_state_id"],
        "to_state_id": tr_first["from_state_id"],
        "trigger": "ReopenTask",
        "location": tr_first["location"],
    }
    base_machine["transitions"] = [tr_first, tr_second]
    tr_second_renumbered = copy.deepcopy(tr_second)
    tr_second_renumbered["id"] = "tr_0"
    curr_machine["transitions"] = [tr_second_renumbered]

    removed_tr_key = format_transition_semantic_key(base_machine["id"], tr_first)

    diff = compute_semantic_diff(baseline, current)
    current["diff"] = diff
    assert validate_ir(current) == []

    # Only the actually deleted first edges should be reported, never the renumbered survivors.
    assert diff["architecture"]["added_connections"] == []
    assert diff["architecture"]["removed_connections"] == [removed_conn_key]
    assert diff["behaviors"]["added_transitions"] == []
    assert diff["behaviors"]["removed_transitions"] == [removed_tr_key]

    # Multiset test: adding a duplicate of an existing connection must be detected cleanly.
    dup_current = copy.deepcopy(baseline)
    dup_edge = copy.deepcopy(base_conns[0])
    dup_edge["id"] = f"conn_{len(base_conns)}"
    dup_current["architecture"]["connections"].append(dup_edge)
    dup_diff = compute_semantic_diff(baseline, dup_current)
    assert dup_diff["architecture"]["added_connections"] == [removed_conn_key]
    assert dup_diff["architecture"]["removed_connections"] == []


def test_functions_test_cases_nodes_and_states_diff(task_app_ir: dict) -> None:
    """Verify structural diffs for functions, test_cases, architecture nodes, and states."""
    baseline = copy.deepcopy(task_app_ir)
    current = copy.deepcopy(task_app_ir)

    # Functions: add FUNC-NEW-0001 and remove FUNC-UI-0001.
    new_func = copy.deepcopy(current["functions"][0])
    new_func["func_id"] = "FUNC-NEW-0001"
    current["functions"].append(new_func)
    current["functions"] = [f for f in current["functions"] if f["func_id"] != "FUNC-UI-0001"]

    # Test cases: remove one and add one.
    removed_tc_id = current["test_cases"][0]["test_id"]
    new_tc = copy.deepcopy(current["test_cases"][0])
    new_tc["test_id"] = "tests/test_extra.py::test_new_behavior"
    current["test_cases"] = current["test_cases"][1:] + [new_tc]

    # Nodes & states: add one node and remove one state.
    new_node = copy.deepcopy(current["architecture"]["nodes"][0])
    new_node["id"] = "TaskApp::taskApp::auditLog"
    current["architecture"]["nodes"].append(new_node)

    removed_state_id = current["behaviors"][0]["states"][-1]["id"]
    current["behaviors"][0]["states"].pop()

    diff = compute_semantic_diff(baseline, current)
    current["diff"] = diff
    assert validate_ir(current) == []

    assert diff["functions"] == {"added": ["FUNC-NEW-0001"], "removed": ["FUNC-UI-0001"]}
    assert diff["test_cases"] == {
        "added": ["tests/test_extra.py::test_new_behavior"],
        "removed": [removed_tc_id],
    }
    assert diff["architecture"]["added_nodes"] == ["TaskApp::taskApp::auditLog"]
    assert diff["architecture"]["removed_nodes"] == []
    assert diff["behaviors"]["added_states"] == []
    assert diff["behaviors"]["removed_states"] == [removed_state_id]


def test_load_baseline_ir_error_cases(tmp_path: Path, task_app_ir: dict) -> None:
    """load_baseline_ir must reject missing, non-JSON, non-object, and schema-invalid files."""
    with pytest.raises(BaselineLoadError, match="does not exist"):
        load_baseline_ir(tmp_path / "missing.json")

    bad_json = tmp_path / "broken.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(BaselineLoadError, match="Failed to read baseline IR JSON"):
        load_baseline_ir(bad_json)

    list_json = tmp_path / "list.json"
    list_json.write_text("[]", encoding="utf-8")
    with pytest.raises(BaselineLoadError, match="must contain a JSON object"):
        load_baseline_ir(list_json)

    invalid_ir = copy.deepcopy(task_app_ir)
    invalid_ir["unexpected_extra_key"] = True
    invalid_path = tmp_path / "invalid_ir.json"
    invalid_path.write_text(json.dumps(invalid_ir), encoding="utf-8")
    with pytest.raises(BaselineLoadError, match="failed ir.schema.json validation"):
        load_baseline_ir(invalid_path)


# @req REQ-MOD-0004
def test_cli_export_and_check_with_baseline_e2e(tmp_path: Path, task_app_ir: dict) -> None:
    """Run CLI export & check with --baseline across identical, mutated, and invalid baselines."""
    baseline_file = tmp_path / "baseline.json"
    baseline_file.write_text(json.dumps(task_app_ir), encoding="utf-8")

    # 1. Identical baseline via `export --format json --baseline`.
    diffed_out = tmp_path / "diffed.json"
    exp_res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(diffed_out),
            "--baseline",
            str(baseline_file),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert exp_res.exit_code == 0, exp_res.output
    exported_ir = json.loads(diffed_out.read_text(encoding="utf-8"))
    assert validate_ir(exported_ir) == []
    assert exported_ir["diff"] is not None
    assert exported_ir["diff"]["requirements"] == {"added": [], "removed": [], "modified": []}

    # 2. Mutated baseline where REQ-API-0001 used to be fail (now pass => improvement)
    # and REQ-UI-0002 used to be pass (now unlinked => regression).
    mutated_baseline = copy.deepcopy(task_app_ir)
    for req in mutated_baseline["requirements"]:
        if req["req_id"] == "REQ-API-0001":
            req["overall_status"] = "fail"
        elif req["req_id"] == "REQ-UI-0002":
            req["overall_status"] = "pass"
    mutated_path = tmp_path / "mutated_baseline.json"
    mutated_path.write_text(json.dumps(mutated_baseline), encoding="utf-8")

    chk_res = runner.invoke(
        app,
        [
            "check",
            "--baseline",
            str(mutated_path),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert chk_res.exit_code == 1, chk_res.output
    assert "Diff vs baseline" in chk_res.output
    assert "1 regressions, 1 improvements" in chk_res.output
    assert "Regression: REQ-UI-0002 (pass -> unlinked)" in chk_res.output
    assert "Improvement: REQ-API-0001 (fail -> pass)" in chk_res.output
    assert (
        "Leaf requirement V&V regressions detected (1): REQ-UI-0002 (pass -> unlinked)"
        in chk_res.output
    )

    # 2b. Explicit --allow-regression permits the leaf regression without failing CI gate.
    allow_res = runner.invoke(
        app,
        [
            "check",
            "--baseline",
            str(mutated_path),
            "--allow-regression",
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert allow_res.exit_code == 0, allow_res.output
    assert "1 regressions, 1 improvements" in allow_res.output
    assert "allowed via --allow-regression" in allow_res.output

    # 3. Missing baseline file should fail cleanly with exit code 1.
    err_res = runner.invoke(
        app,
        [
            "check",
            "--baseline",
            str(tmp_path / "nope.json"),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert err_res.exit_code == 1
    assert "does not exist" in err_res.output


# @req REQ-CLI-0005
def test_regression_gate_blocks_leaf_regressions_and_allows_opt_out(task_app_ir: dict) -> None:
    """Leaf regressions (pass->warn, warn->unlinked, pass->unlinked) block by default."""
    baseline = copy.deepcopy(task_app_ir)
    current = copy.deepcopy(task_app_ir)
    # Start from clean passing ci_gate before applying baseline diff gate.
    current["summary"]["ci_gate"] = {
        "passed": True,
        "exit_code": 0,
        "allow_unlinked": True,
        "blocking_reasons": [],
    }

    base_by_id = {r["req_id"]: r for r in baseline["requirements"]}
    curr_by_id = {r["req_id"]: r for r in current["requirements"]}

    # Simulate 3 non-fail leaf regressions across distinct TaskApp leaf requirements.
    base_by_id["REQ-UI-0001"]["overall_status"] = "pass"
    curr_by_id["REQ-UI-0001"]["overall_status"] = "warn"

    base_by_id["REQ-API-0001"]["overall_status"] = "warn"
    curr_by_id["REQ-API-0001"]["overall_status"] = "unlinked"

    base_by_id["REQ-UI-0002"]["overall_status"] = "pass"
    curr_by_id["REQ-UI-0002"]["overall_status"] = "unlinked"

    current["diff"] = compute_semantic_diff(baseline, current)

    # Opt-out must keep the CI gate green while still returning the leaf regressions.
    allowed_ir = copy.deepcopy(current)
    allowed_regs = apply_baseline_regression_gate(allowed_ir, allow_regression=True)
    assert len(allowed_regs) == 3
    assert allowed_ir["summary"]["ci_gate"]["passed"] is True
    assert allowed_ir["summary"]["ci_gate"]["exit_code"] == 0
    assert allowed_ir["summary"]["ci_gate"]["blocking_reasons"] == []

    # Default behavior blocks CI gate and lists the regressed leaf IDs.
    blocked_ir = copy.deepcopy(current)
    blocked_regs = apply_baseline_regression_gate(blocked_ir, allow_regression=False)
    assert len(blocked_regs) == 3
    assert blocked_ir["summary"]["ci_gate"]["passed"] is False
    assert blocked_ir["summary"]["ci_gate"]["exit_code"] == 1
    reasons = blocked_ir["summary"]["ci_gate"]["blocking_reasons"]
    assert len(reasons) == 1
    assert "Leaf requirement V&V regressions detected (3):" in reasons[0]
    assert "REQ-UI-0001 (pass -> warn)" in reasons[0]
    assert "REQ-API-0001 (warn -> unlinked)" in reasons[0]
    assert "REQ-UI-0002 (pass -> unlinked)" in reasons[0]
    assert validate_ir(blocked_ir) == []


# @req REQ-CLI-0005
def test_regression_gate_ignores_parent_only_rollup_regression(
    tmp_path: Path,
    task_app_ir: dict,
) -> None:
    """Parent rollup pass->unlinked (e.g. adding a planned child) must not block CI gate."""
    baseline = copy.deepcopy(task_app_ir)
    for req in baseline["requirements"]:
        if req["req_id"] == "REQ-SYS-0001":
            assert req["is_leaf"] is False
            req["overall_status"] = "pass"

    current = copy.deepcopy(task_app_ir)
    current["summary"]["ci_gate"] = {
        "passed": True,
        "exit_code": 0,
        "allow_unlinked": True,
        "blocking_reasons": [],
    }
    current["diff"] = compute_semantic_diff(baseline, current)

    # Confirm the parent regression exists in vv_transitions, yet leaf filter excludes it.
    assert any(
        item["req_id"] == "REQ-SYS-0001"
        for item in current["diff"]["vv_transitions"]["regressions"]
    )
    assert get_leaf_regressions(current) == []
    apply_baseline_regression_gate(current, allow_regression=False)
    assert current["summary"]["ci_gate"]["passed"] is True
    assert current["summary"]["ci_gate"]["exit_code"] == 0

    # End-to-end CLI check against the mutated baseline with only parent REQ-SYS-0001 regressed.
    baseline_path = tmp_path / "parent_only_baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
    chk_res = runner.invoke(
        app,
        [
            "check",
            "--baseline",
            str(baseline_path),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert chk_res.exit_code == 0, chk_res.output
    assert "Regression: REQ-SYS-0001 (pass -> unlinked)" in chk_res.output
    assert "Leaf requirement V&V regressions detected" not in chk_res.output


# @req REQ-CLI-0005
def test_check_without_baseline_unaffected_by_allow_regression() -> None:
    """Running `spurolabe check` without --baseline behaves identically with --allow-regression."""
    plain_res = runner.invoke(
        app,
        ["check", "--workspace", str(TASK_APP_ROOT)],
    )
    allow_res = runner.invoke(
        app,
        ["check", "--allow-regression", "--workspace", str(TASK_APP_ROOT)],
    )
    assert plain_res.exit_code == 0, plain_res.output
    assert allow_res.exit_code == 0, allow_res.output
    assert "Diff vs baseline" not in plain_res.output
    assert "allowed via --allow-regression" not in plain_res.output
    assert "Diff vs baseline" not in allow_res.output
    assert "allowed via --allow-regression" not in allow_res.output


# @req REQ-CLI-0005
def test_export_with_regressed_baseline_still_succeeds(
    tmp_path: Path,
    task_app_ir: dict,
) -> None:
    """`spurolabe export` must exit 0 even when the diff records a leaf regression."""
    mutated_baseline = copy.deepcopy(task_app_ir)
    for req in mutated_baseline["requirements"]:
        if req["req_id"] == "REQ-UI-0002":
            req["overall_status"] = "pass"
    mutated_path = tmp_path / "regressed_baseline.json"
    mutated_path.write_text(json.dumps(mutated_baseline), encoding="utf-8")

    out_path = tmp_path / "exported_ir.json"
    exp_res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(out_path),
            "--baseline",
            str(mutated_path),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert exp_res.exit_code == 0, exp_res.output
    exported_ir = json.loads(out_path.read_text(encoding="utf-8"))
    assert validate_ir(exported_ir) == []
    assert exported_ir["summary"]["ci_gate"]["passed"] is False
    assert exported_ir["summary"]["ci_gate"]["exit_code"] == 1
    assert any(
        "Leaf requirement V&V regressions detected (1): REQ-UI-0002 (pass -> unlinked)" in reason
        for reason in exported_ir["summary"]["ci_gate"]["blocking_reasons"]
    )
