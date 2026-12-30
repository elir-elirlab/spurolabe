"""Spike 1 verification tests: opensysml SDK -> Common IR v0.2.0 conversion."""

from __future__ import annotations

import warnings
from pathlib import Path
from types import SimpleNamespace

from opensysml import ExperimentalFeatureWarning

from spurolabe.model import (
    OpenSysMLAdapter,
    build_ir,
    normalize_model_check_status,
    normalize_verdict_status,
    validate_ir,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"
TASK_APP_MODEL = TASK_APP_ROOT / ".spurolabe" / "model" / "system.sysml"


def test_spike1_fixture_validates_against_ir_schema() -> None:
    """Ensure the generated IR for the TaskApp fixture conforms strictly to ir.schema.json."""
    adapter = OpenSysMLAdapter()
    extracted = adapter.extract([TASK_APP_MODEL], TASK_APP_ROOT)
    ir = build_ir(extracted, TASK_APP_ROOT, allow_unlinked=False)

    errors = validate_ir(ir)
    assert errors == [], f"Schema validation failed: {errors}"
    assert ir["schema_version"] == "0.2.0"
    assert ir["summary"]["model_valid"] is True
    assert ir["summary"]["counts"]["structural_errors"] == 0


# @req REQ-MOD-0007
def test_spike1_architecture_functions_requirements_and_behaviors() -> None:
    """Verify components, connections, functions, requirement tree, and behaviors."""
    adapter = OpenSysMLAdapter()
    extracted = adapter.extract([TASK_APP_MODEL], TASK_APP_ROOT)
    ir = build_ir(extracted, TASK_APP_ROOT, allow_unlinked=True)

    # Check component hierarchy and normalized instance IDs.
    nodes_by_id = {n["id"]: n for n in ir["architecture"]["nodes"]}
    assert {
        "TaskApp::taskApp",
        "TaskApp::taskApp::webClient",
        "TaskApp::taskApp::taskApi",
        "TaskApp::taskApp::taskStore",
    }.issubset(nodes_by_id.keys())

    # Check every connection edge points to existing architecture nodes and ports.
    all_port_ids = {p["id"] for n in ir["architecture"]["nodes"] for p in n["ports"]}
    assert len(ir["architecture"]["connections"]) == 2
    for conn in ir["architecture"]["connections"]:
        assert conn["from_node_id"] in nodes_by_id
        assert conn["to_node_id"] in nodes_by_id
        assert conn["from_port_id"] in all_port_ids
        assert conn["to_port_id"] in all_port_ids

    # Check bidirectional owned_func_ids <-> owner_component_id links.
    funcs_by_id = {f["func_id"]: f for f in ir["functions"]}
    assert "FUNC-UI-0001" in funcs_by_id
    assert funcs_by_id["FUNC-UI-0001"]["owner_component_id"] == "TaskApp::taskApp::webClient"
    assert "FUNC-UI-0001" in nodes_by_id["TaskApp::taskApp::webClient"]["owned_func_ids"]

    # Check requirement hierarchy and model_check_status normalization.
    reqs_by_id = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs_by_id["REQ-SYS-0001"]["is_leaf"] is False
    assert len(reqs_by_id["REQ-SYS-0001"]["children_req_ids"]) == 5

    assert reqs_by_id["REQ-API-0002"]["is_leaf"] is True
    assert reqs_by_id["REQ-API-0002"]["constraints"]
    assert reqs_by_id["REQ-API-0002"]["satisfied_by"]
    assert reqs_by_id["REQ-API-0002"]["model_check_status"] == "holds"
    assert reqs_by_id["REQ-UI-0001"]["model_check_status"] == "not_applicable"

    # Check state machine extraction and owner_component_id resolution.
    assert len(ir["behaviors"]) == 1
    beh = ir["behaviors"][0]
    assert beh["id"] == "TaskApp::TaskLifecycle"
    assert beh["owner_component_id"] == "TaskApp::taskApp"
    assert any(st["name"] == "open" and st["is_initial"] for st in beh["states"])
    assert len(beh["transitions"]) == 1
    assert beh["transitions"][0]["trigger"] == "CompleteTask"


def test_spike1_ci_gate_allow_unlinked_toggle() -> None:
    """Confirm unlinked requirements block CI unless allow_unlinked=True."""
    adapter = OpenSysMLAdapter()
    extracted = adapter.extract([TASK_APP_MODEL], TASK_APP_ROOT)

    ir_strict = build_ir(extracted, TASK_APP_ROOT, allow_unlinked=False)
    assert ir_strict["summary"]["counts"]["leaf_requirements_total"] == 5
    assert ir_strict["summary"]["counts"]["unlinked"] == 5
    assert ir_strict["summary"]["ci_gate"]["passed"] is False
    assert ir_strict["summary"]["ci_gate"]["exit_code"] == 1

    ir_allowed = build_ir(extracted, TASK_APP_ROOT, allow_unlinked=True)
    assert ir_allowed["summary"]["ci_gate"]["passed"] is True
    assert ir_allowed["summary"]["ci_gate"]["exit_code"] == 0


def test_spike1_failing_constraint_sets_fail_and_blocks_ci(tmp_path: Path) -> None:
    """Ensure a violated SysML constraint produces model_check_status='fails' and blocks CI."""
    sysml_file = tmp_path / "failing.sysml"
    sysml_file.write_text(
        """
package FailingApp {
    private import ScalarValues::*;
    part def ApiDef {
        attribute maxTitleLength : Integer = 200;
    }
    part <'FUNC-API-0001'> api : ApiDef;
    requirement def LimitReq {
        subject a : ApiDef;
        require constraint { a.maxTitleLength <= 120 }
    }
    requirement <'REQ-API-0001'> limitReq : LimitReq;
    satisfy limitReq by api;
}
""".strip(),
        encoding="utf-8",
    )

    adapter = OpenSysMLAdapter()
    extracted = adapter.extract([sysml_file], tmp_path)
    ir = build_ir(extracted, tmp_path, allow_unlinked=True)

    assert validate_ir(ir) == []
    req = ir["requirements"][0]
    assert req["model_check_status"] == "fails"
    assert req["overall_status"] == "fail"
    assert ir["summary"]["counts"]["fail"] == 1
    assert ir["summary"]["ci_gate"]["passed"] is False
    assert ir["summary"]["ci_gate"]["exit_code"] == 1


def test_spike1_no_experimental_warning_leaks() -> None:
    """Verify ExperimentalFeatureWarning from to_api_json() is handled inside OpenSysMLAdapter."""
    adapter = OpenSysMLAdapter()
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        adapter.extract([TASK_APP_MODEL], TASK_APP_ROOT)

    leaked = [w for w in recorded if issubclass(w.category, ExperimentalFeatureWarning)]
    assert leaked == []


def test_spike1_normalization_table_unit_cases() -> None:
    """Verify explicit OpenSysML Verdict -> IR status normalization mapping."""
    assert (
        normalize_verdict_status(SimpleNamespace(status="holds", holds=True, error="")) == "holds"
    )
    assert (
        normalize_verdict_status(SimpleNamespace(status="satisfiable", holds=True, error=""))
        == "holds"
    )
    assert (
        normalize_verdict_status(SimpleNamespace(status="violated", holds=False, error=""))
        == "fails"
    )
    assert (
        normalize_verdict_status(SimpleNamespace(status="unsatisfiable", holds=False, error=""))
        == "fails"
    )
    assert (
        normalize_verdict_status(SimpleNamespace(status="undecided", holds=False, error=""))
        == "unresolved"
    )
    assert (
        normalize_verdict_status(SimpleNamespace(status="holds", holds=True, error="unbound"))
        == "unresolved"
    )

    assert normalize_model_check_status([], has_constraints=False) == "not_applicable"
    assert normalize_model_check_status([], has_constraints=True) == "unresolved"
    assert normalize_model_check_status(["holds", "fails"], has_constraints=True) == "fails"
    assert (
        normalize_model_check_status(["holds", "unresolved"], has_constraints=True) == "unresolved"
    )
    assert normalize_model_check_status(["holds"], has_constraints=True) == "holds"


# @req REQ-MOD-0007
def test_japanese_unrestricted_names_with_satisfy_constraint_holds(tmp_path: Path) -> None:
    """Single-quoted Japanese names should parse cleanly and resolve satisfy verdicts to holds."""
    sysml_file = tmp_path / "ja_model.sysml"
    sysml_file.write_text(
        """
package '日本語アプリ' {
    private import ScalarValues::*;

    part def 'API定義' {
        doc /* バックエンドAPI定義。 */
        attribute '最大文字数' : Integer = 100;
        perform action <'FUNC-API-0001'> '登録処理' {
            doc /* タスクを登録する。 */
        }
    }

    part def '全体定義' {
        doc /* 全体構成。 */
        part 'API' : 'API定義';
    }

    part <'FUNC-SYS-0001'> 'アプリ本体' : '全体定義' {
        doc /* ルートシステム。 */
    }

    requirement def 'タイトル長制約' {
        subject '対象API' : 'API定義';
        require constraint { '対象API'.'最大文字数' <= 120 }
    }

    requirement <'REQ-SYS-0001'> '全体要求' {
        doc /* 親要求。 */
        requirement <'REQ-API-0001'> '上限文字数要求' : 'タイトル長制約' {
            doc /* タイトルは 120 文字以内とすること。 */
        }
    }

    satisfy '全体要求'.'上限文字数要求' by 'アプリ本体'.'API';
}
""".strip(),
        encoding="utf-8",
    )

    extracted = OpenSysMLAdapter().extract([sysml_file], tmp_path)
    assert extracted.model_valid is True
    assert extracted.structural_errors == 0
    assert extracted.diagnostics == []

    ir = build_ir(extracted, tmp_path, allow_unlinked=True)
    assert validate_ir(ir) == []

    reqs = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs["REQ-API-0001"]["title"] == "上限文字数要求"
    assert reqs["REQ-API-0001"]["model_check_status"] == "holds"
    assert reqs["REQ-API-0001"]["satisfied_by"][0]["status"] == "holds"

    nodes = {n["id"]: n for n in ir["architecture"]["nodes"]}
    api_node = next(node for node in nodes.values() if node["name"] == "API")
    assert "REQ-API-0001" in api_node["allocated_req_ids"]


# @req REQ-MOD-0007
# @req REQ-MOD-0015
def test_constraint_def_evaluation_and_expression_extraction(tmp_path: Path) -> None:
    """Reusable constraint def evaluates holds/fails and extracts non-truncated constraints."""
    sysml_file = tmp_path / "constraint_def.sysml"
    sysml_file.write_text(
        """
package ConstraintDefApp {
    private import ScalarValues::*;

    part def WorkerDef {
        doc /* Background worker component. */
        attribute okRetries : Integer = 3;
        attribute badRetries : Integer = 8;
        perform action <'FUNC-WRK-0001'> runJob {
            doc /* Execute job. */
        }
    }

    part <'FUNC-SYS-0001'> worker : WorkerDef {
        doc /* Root worker instance. */
    }

    constraint def MaxRetriesBound {
        in count : Integer;
        count <= 5
    }

    requirement def OkRetryReq {
        subject w : WorkerDef;
        require constraint checkOk : MaxRetriesBound {
            in count = w.okRetries;
        }
    }

    requirement def FailRetryReq {
        subject w : WorkerDef;
        require constraint checkFail : MaxRetriesBound {
            in count = w.badRetries;
        }
    }

    requirement <'REQ-PERF-0001'> retryOk : OkRetryReq {
        doc /* Retry count stays within 5. */
    }

    requirement <'REQ-PERF-0002'> retryNg : FailRetryReq {
        doc /* Retry count violation check. */
    }

    satisfy retryOk by worker;
    satisfy retryNg by worker;
    allocate worker.runJob to retryOk;
    allocate worker.runJob to retryNg;
}
""".strip(),
        encoding="utf-8",
    )

    extracted = OpenSysMLAdapter().extract([sysml_file], tmp_path)
    assert extracted.model_valid is True
    assert extracted.structural_errors == 0
    assert extracted.diagnostics == []

    ir = build_ir(extracted, tmp_path, allow_unlinked=True)
    assert validate_ir(ir) == []

    reqs = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs["REQ-PERF-0001"]["model_check_status"] == "holds"
    # Passing constraint without @req tests remains unlinked under Option A (MR-08).
    assert reqs["REQ-PERF-0001"]["overall_status"] == "unlinked"
    assert any(
        "MaxRetriesBound" in c and "w.okRetries" in c and "count <= 5" in c
        for c in reqs["REQ-PERF-0001"]["constraints"]
    )

    assert reqs["REQ-PERF-0002"]["model_check_status"] == "fails"
    assert reqs["REQ-PERF-0002"]["overall_status"] == "fail"
    assert ir["summary"]["ci_gate"]["passed"] is False


# @req REQ-MOD-0007
# @req REQ-MOD-0015
def test_verification_def_usage_extracts_verdicts_without_errors_or_duplicates(
    tmp_path: Path,
) -> None:
    """verification def + usage extracts deduplicated verdicts without MISSING_REQ_ID errors."""
    sysml_file = tmp_path / "verification_def.sysml"
    sysml_file.write_text(
        """
package VerificationDefApp {
    private import ScalarValues::*;
    private import VerificationCases::*;

    part def ApiDef {
        doc /* API subsystem. */
        attribute fastMs : Integer = 100;
        attribute slowMs : Integer = 500;
        perform action <'FUNC-API-0001'> handleApi {
            doc /* Handle request. */
        }
    }

    part def SystemDef {
        doc /* Root system. */
        part api : ApiDef;
        part shadow : ApiDef;
    }

    part <'FUNC-SYS-0001'> sys : SystemDef {
        doc /* Root instance. */
    }

    requirement def FastTimeoutReq {
        subject a : ApiDef;
        require constraint { a.fastMs <= 200 }
    }

    requirement <'REQ-PERF-0001'> passOnlyReq : FastTimeoutReq {
        doc /* Latency stays under 200ms. */
    }

    requirement <'REQ-PERF-0002'> mixedReq : FastTimeoutReq {
        doc /* Latency check with failing verification case. */
    }

    satisfy passOnlyReq by sys.api;
    satisfy mixedReq by sys.api;
    satisfy mixedReq by sys.shadow;
    allocate sys.api.handleApi to passOnlyReq;
    allocate sys.api.handleApi to mixedReq;

    verification def VerifyFast {
        subject a : ApiDef;
        objective {
            verify passOnlyReq;
        }
        return verdict : VerdictKind =
            if a.fastMs <= 200 ? VerdictKind::pass else VerdictKind::fail;
    }

    verification def VerifyMixedPass {
        subject a : ApiDef;
        objective {
            verify mixedReq;
        }
        return verdict : VerdictKind =
            if a.fastMs <= 200 ? VerdictKind::pass else VerdictKind::fail;
    }

    verification def VerifyMixedFail {
        subject a : ApiDef;
        objective {
            verify mixedReq;
        }
        return verdict : VerdictKind =
            if a.slowMs <= 200 ? VerdictKind::pass else VerdictKind::fail;
    }

    verification checkFastOnly : VerifyFast {
        subject a = sys.api;
    }
    verification checkMixedPass : VerifyMixedPass {
        subject a = sys.api;
    }
    verification checkMixedFail : VerifyMixedFail {
        subject a = sys.api;
    }
}
""".strip(),
        encoding="utf-8",
    )

    extracted = OpenSysMLAdapter().extract([sysml_file], tmp_path)
    assert extracted.model_valid is True
    assert extracted.structural_errors == 0
    assert extracted.diagnostics == []

    ir = build_ir(extracted, tmp_path, allow_unlinked=True)
    assert validate_ir(ir) == []

    reqs = {r["req_id"]: r for r in ir["requirements"]}
    pass_verifs = reqs["REQ-PERF-0001"]["model_verifications"]
    assert len(pass_verifs) == 1
    assert pass_verifs[0]["case_qname"] == "VerificationDefApp::checkFastOnly"
    assert pass_verifs[0]["verdict"] == "pass"
    assert pass_verifs[0]["location"] is not None
    # Passing model verification without @req tests stays unlinked (Option A).
    assert reqs["REQ-PERF-0001"]["overall_status"] == "unlinked"

    mixed_verifs = reqs["REQ-PERF-0002"]["model_verifications"]
    # Multiple satisfy statements on REQ-PERF-0002 must not duplicate model_verifications.
    assert [(mv["case_qname"], mv["verdict"]) for mv in mixed_verifs] == [
        ("VerificationDefApp::checkMixedFail", "fail"),
        ("VerificationDefApp::checkMixedPass", "pass"),
    ]
    assert reqs["REQ-PERF-0002"]["overall_status"] == "fail"
    assert ir["summary"]["ci_gate"]["passed"] is False
    assert ir["summary"]["ci_gate"]["exit_code"] == 1
